//! The full render and the video export: long runs that report to the window with events.
use std::io::{BufRead, BufReader};
use std::process::Stdio;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::thread;
use std::time::Duration;
use tauri::{AppHandle, Emitter, Manager, State};

use super::python::{kill_tree, lock_slot, python_command, vc_runtime_guard, BlueprintState};
use crate::runtime;

#[tauri::command(async)]
pub fn cancel_render(app: AppHandle, state: State<'_, BlueprintState>) -> Result<String, String> {
    state.render_cancelled.store(true, Ordering::SeqCst);
    let mut lock = lock_slot(&state.render_process);
    if let Some(mut child) = lock.take() {
        kill_tree(&mut child);
        let _ = child.wait();
        let _ = app.emit("render-finish", "Cancelled");
        Ok("Cancelled".to_string())
    } else {
        Ok("No active process to cancel".to_string())
    }
}

#[tauri::command]
pub fn start_render(
    app: AppHandle,
    config_path: String,
    force: Option<bool>,
    state: State<'_, BlueprintState>,
) -> Result<String, String> {
    vc_runtime_guard()?;
    let mut command = python_command(true)?;
    command.arg("full_pipeline").arg(&config_path);
    if force.unwrap_or(false) {
        // Bypasses the checkpoint/resume logic so every stage regenerates
        // from scratch, instead of skipping steps whose output already exists.
        command.arg("--force");
    }
    state.render_cancelled.store(false, Ordering::SeqCst);
    let mut child = command
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Failed to call Python: {}", e))?;

    let stdout = child.stdout.take().ok_or("Failed to capture stdout")?;
    let stderr = child.stderr.take().ok_or("Failed to capture stderr")?;
    let my_pid = child.id();

    // Track this child the same way run_python_blueprint's is tracked, so
    // an app exit (or a future cancel-render command) can find and kill it.
    // Kill off any previous render that's still stuck first.
    {
        let mut lock = lock_slot(&state.render_process);
        if let Some(mut old_child) = lock.take() {
            kill_tree(&mut old_child);
            let _ = old_child.wait();
        }
        // A Cancel (or quit) that came while this was spawning found no child to kill.
        if state.render_cancelled.load(Ordering::SeqCst) {
            kill_tree(&mut child);
            let _ = child.wait();
            let _ = app.emit("render-finish", "Cancelled");
            return Ok("Cancelled".to_string());
        }
        *lock = Some(child);
    }

    let app_stdout = app.clone();
    let stdout_reader = thread::spawn(move || {
        let reader = BufReader::new(stdout);
        // Skips a bad line and keeps reading: stopping would fill the pipe and stall Python.
        #[allow(clippy::manual_flatten)]
        for line in reader.lines() {
            if let Ok(line) = line {
                let _ = app_stdout.emit("render-log", line);
            }
        }
    });

    let app_stderr = app.clone();
    let stderr_reader = thread::spawn(move || {
        let reader = BufReader::new(stderr);
        // Skips a bad line and keeps reading: stopping would fill the pipe and stall Python.
        #[allow(clippy::manual_flatten)]
        for line in reader.lines() {
            if let Ok(line) = line {
                let _ = app_stderr.emit("render-error", line);
            }
        }
    });

    thread::spawn(move || loop {
        let child_state = app.state::<BlueprintState>();
        let mut finished = None;

        {
            let mut lock = lock_slot(&child_state.render_process);
            // A cancel or a newer render replaced this one: that render's own watcher reports it.
            if let Some(child) = lock.as_mut().filter(|c| c.id() == my_pid) {
                match child.try_wait() {
                    Ok(Some(status)) => {
                        lock.take();
                        finished = Some(status.success());
                    }
                    Ok(None) => {}
                    Err(_) => {
                        lock.take();
                        finished = Some(false);
                    }
                }
            } else {
                return;
            }
        }

        if let Some(success) = finished {
            // The last log lines (often the error) must reach the window before the finish event.
            let _ = stdout_reader.join();
            let _ = stderr_reader.join();
            let payload = if child_state.render_cancelled.load(Ordering::SeqCst) {
                "Cancelled"
            } else if success {
                "Success"
            } else {
                "Failed"
            };
            let _ = app.emit("render-finish", payload);
            return;
        }

        thread::sleep(Duration::from_millis(100));
    });

    Ok("Rendering".to_string())
}

// The export's Python process: u32::MAX while it is being started, 0 when none runs. Tracked so Cancel and quitting the app end it
// (it used to be invisible to both, so python, ffmpeg and Chromium kept running after the window closed).
static EXPORT_PID: AtomicU32 = AtomicU32::new(0);
static EXPORT_CANCELLED: AtomicBool = AtomicBool::new(false);

pub(crate) fn export_running() -> bool {
    EXPORT_PID.load(Ordering::SeqCst) != 0
}

pub(crate) fn kill_export() {
    EXPORT_CANCELLED.store(true, Ordering::SeqCst);
    let pid = EXPORT_PID.swap(0, Ordering::SeqCst);
    if pid != 0 && pid != u32::MAX {
        runtime::kill_pid_tree(pid);
    }
}

#[tauri::command(async)]
pub fn cancel_export() -> Result<String, String> {
    let running = EXPORT_PID.load(Ordering::SeqCst) != 0;
    if running {
        EXPORT_CANCELLED.store(true, Ordering::SeqCst);
        let pid = EXPORT_PID.load(Ordering::SeqCst);
        if pid != u32::MAX {
            runtime::kill_pid_tree(pid);
        }
        Ok("Cancelled".to_string())
    } else {
        Ok("No export is running".to_string())
    }
}

#[tauri::command]
pub async fn export_video(app: tauri::AppHandle, project_dir: String, output_path: Option<String>) -> Result<String, String> {
    // Blocking work (it waits for the process): off the async workers.
    tauri::async_runtime::spawn_blocking(move || export_blocking(&app, &project_dir, output_path.as_deref()))
        .await
        .map_err(|e| e.to_string())?
}

fn export_blocking(app: &tauri::AppHandle, project_dir: &str, output_path: Option<&str>) -> Result<String, String> {
    if EXPORT_PID.compare_exchange(0, u32::MAX, Ordering::SeqCst, Ordering::SeqCst).is_err() {
        return Err("An export is already running.".into());
    }
    EXPORT_CANCELLED.store(false, Ordering::SeqCst);
    println!("Starting video export for: {}", project_dir);

    let timeline_path = format!("{}/timeline.json", project_dir);

    let spawned = python_command(false).and_then(|mut cmd| {
        cmd.arg("render_timeline").arg(&timeline_path);
        if let Some(path) = output_path {
            cmd.arg(path);
        }
        cmd.stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| e.to_string())
    });
    let mut child = match spawned {
        Ok(child) => child,
        Err(e) => {
            EXPORT_PID.store(0, Ordering::SeqCst);
            return Err(e);
        }
    };
    EXPORT_PID.store(child.id(), Ordering::SeqCst);
    if EXPORT_CANCELLED.load(Ordering::SeqCst) {
        runtime::kill_pid_tree(child.id()); // cancelled while it was starting
    }

    // "EXPORT_PROGRESS <pct>" lines become export-progress events; the rest is kept for errors.
    let stderr = child.stderr.take().ok_or("Failed to capture stderr")?;
    let app_progress = app.clone();
    let stderr_reader = thread::spawn(move || {
        let mut rest = String::new();
        for line in BufReader::new(stderr).lines().map_while(Result::ok) {
            // The export still succeeds without what this names, so it can't travel in the error text.
            if let Some(warning) = line.strip_prefix("NAVIVI_WARNING ") {
                let _ = app_progress.emit("export-warning", warning.to_string());
                continue;
            }
            match line.strip_prefix("EXPORT_PROGRESS ").and_then(|p| p.trim().parse::<f64>().ok()) {
                Some(pct) => {
                    let _ = app_progress.emit("export-progress", pct);
                }
                None => {
                    rest.push_str(&line);
                    rest.push('\n');
                }
            }
        }
        rest
    });

    let waited = child.wait_with_output();
    EXPORT_PID.store(0, Ordering::SeqCst);
    let err = stderr_reader.join().unwrap_or_default();
    if EXPORT_CANCELLED.swap(false, Ordering::SeqCst) {
        return Err("Export cancelled.".into());
    }
    let output = waited.map_err(|e| e.to_string())?;

    let stdout = String::from_utf8_lossy(&output.stdout).into_owned();
    if output.status.success() {
        app.emit("render-complete", ()).map_err(|e| e.to_string())?;
        // main.py's last stdout line is the JSON-encoded path of the exported video.
        let last = stdout.lines().rev().find(|l| !l.trim().is_empty()).unwrap_or("");
        Ok(last.trim().trim_matches('"').replace("\\\\", "\\"))
    } else {
        // main.py prints its failure as JSON on stdout; stderr only carries progress text.
        Err(format!("{}
{}", stdout.trim(), err.trim()).trim().to_string())
    }
}

