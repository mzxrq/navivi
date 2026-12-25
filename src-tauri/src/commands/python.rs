//! The tracked `python main.py` processes: one slot per kind, so a new call only replaces its own kind.
use std::io::{Read, Write};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::AtomicBool;
use std::sync::Mutex;
use std::thread;
use std::io::BufRead;
use tauri::{AppHandle, Emitter, Manager, State};

use crate::{runtime, secrets};

// Killing python.exe alone leaves what the pipeline started (ffmpeg, headless Chromium, the TTS and ComfyUI servers) running
// and holding the GPU and open files, so the whole process tree goes.
pub(crate) fn kill_tree(child: &mut Child) {
    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        let _ = Command::new("taskkill")
            .args(["/PID", &child.id().to_string(), "/T", "/F"])
            .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
    }
    let _ = child.kill();
}

pub struct BlueprintState {
    pub process: Mutex<Option<Child>>,
    // Engine installs have a slot of their own: a long download must not be killed by the next voice-list or preview call, and must not kill a render's stage.
    pub install_process: Mutex<Option<Child>>,
    // The video editor's background parts: a script written meanwhile must not kill one, nor the next part kill the script.
    pub background_process: Mutex<Option<Child>>,
    /// Its second lane: a map picture is made beside a voice or a photo clip (src/services/background.ts, LANES).
    pub picture_process: Mutex<Option<Child>>,
    pub render_process: Mutex<Option<Child>>,
    pub render_cancelled: AtomicBool,
}

/// A slot's child, whether or not a panic elsewhere poisoned the lock: a poisoned lock still holds the data, and one panicking thread
/// must not make every later call panic too.
pub(crate) fn lock_slot(slot: &Mutex<Option<Child>>) -> std::sync::MutexGuard<'_, Option<Child>> {
    slot.lock().unwrap_or_else(|poisoned| poisoned.into_inner())
}


/// `python main.py` for this build (the repo's, or the installed app's own), with the saved AI keys and the app-wide
/// Mapbox token (`NAVIVI_MAPBOX_TOKEN`) in its environment.
/// Fails with a `SETUP_REQUIRED` message the frontend turns into the setup screen when an installed app has no Python yet.
pub(crate) fn vc_runtime_guard() -> Result<(), String> {
    if runtime::vc_runtime_present() {
        Ok(())
    } else {
        Err("VC_RUNTIME_MISSING: the Microsoft Visual C++ runtime is not installed.".into())
    }
}

/// `with_keys`: hand over the AI keys and map tokens, only for the modes that call an online model or fetch tiles
/// and street photos (the pipeline and the script modes); utilities, exports and installs never see them.
pub(crate) fn python_command(with_keys: bool) -> Result<Command, String> {
    let rt = runtime::get();
    if !rt.python_ready() {
        return Err("SETUP_REQUIRED: the media tools are not installed yet.".into());
    }
    let mut cmd = rt.command();
    if !with_keys {
        return Ok(cmd);
    }
    secrets::export_keys(&mut cmd);
    for (name, var) in [("mapbox", "NAVIVI_MAPBOX_TOKEN"), ("mapillary", "NAVIVI_MAPILLARY_TOKEN")] {
        if let Some(token) = secrets::map_key(name) {
            cmd.env(var, token);
        }
    }
    Ok(cmd)
}

// Windows caps a command line at 32,767 chars; a longer payload (a whole script) goes on stdin (main.py reads it back).
const ARG_PAYLOAD_MAX: usize = 8000;

fn add_payload(cmd: &mut Command, payload: &str) {
    if payload.len() <= ARG_PAYLOAD_MAX {
        cmd.arg(payload);
    } else {
        cmd.arg("").env("NAVIVI_PAYLOAD_STDIN", "1").stdin(Stdio::piped());
    }
}

fn send_payload(child: &mut Child, payload: &str) -> Result<(), String> {
    match child.stdin.take() {
        Some(mut stdin) => stdin.write_all(payload.as_bytes()).map_err(|e| e.to_string()),
        None => Ok(()),
    }
}

#[tauri::command]
pub async fn run_python_blueprint(app: AppHandle, action: String, payload: String) -> Result<String, String> {
    // Blocking work (it waits for the process): keep it off the async workers.
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<BlueprintState>();
        run_in_slot(&app, &action, &payload, &state.process, None, true)
    })
    .await
    .map_err(|e| e.to_string())?
}

// The modes that set up an engine or a model. They run in their own slot (see BlueprintState::install_process).
const INSTALL_MODES: &[&str] = &["tts_install_kokoro", "tts_install_qwen3", "tts_install_irodori", "comfyui_install", "ollama_install",
    // Any add-on's own install (`setup_<action>` on its class): Python checks the add-on, so a new one needs no entry here.
    "addon_setup"];

#[tauri::command]
pub async fn run_python_install(app: AppHandle, action: String, payload: String) -> Result<String, String> {
    if !INSTALL_MODES.contains(&action.as_str()) {
        return Err(format!("Not an install mode: {action}"));
    }
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<BlueprintState>();
        run_in_slot(&app, &action, &payload, &state.install_process, Some("install-log"), false)
    })
    .await
    .map_err(|e| e.to_string())?
}

/// Whether `make <job>` draws a map picture, the lane beside the voices and photo clips.
fn draws_pictures(payload: &str) -> bool {
    let job = payload.split_whitespace().nth(1).unwrap_or("");
    !matches!(job.split(':').next(), Some("voice" | "clip" | "photos" | "sub_course" | "idle"))
}

/// One part of the draft timeline (`make <job>`) on the project's job_config.json, in its lane's slot.
#[tauri::command]
pub async fn run_python_background(app: AppHandle, action: String, payload: String) -> Result<String, String> {
    if !payload.starts_with("make ") {
        return Err(format!("Not a background mode: {payload}"));
    }
    vc_runtime_guard()?;
    tauri::async_runtime::spawn_blocking(move || {
        let state = app.state::<BlueprintState>();
        let slot = if draws_pictures(&payload) { &state.picture_process } else { &state.background_process };
        run_in_slot(&app, &action, &payload, slot, None, true)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command(async)]
pub fn cancel_python_background(state: State<'_, BlueprintState>) -> Result<String, String> {
    for slot in [&state.background_process, &state.picture_process] {
        if let Some(mut child) = lock_slot(slot).take() {
            kill_tree(&mut child);
            let _ = child.wait();
        }
    }
    Ok("Cancelled".to_string())
}

#[tauri::command(async)]
pub fn cancel_python_install(state: State<'_, BlueprintState>) -> Result<String, String> {
    let mut lock = lock_slot(&state.install_process);
    if let Some(mut child) = lock.take() {
        kill_tree(&mut child);
        let _ = child.wait();
        Ok("Cancelled".to_string())
    } else {
        Ok("No active install to cancel".to_string())
    }
}

/// Runs `python main.py <action> <payload>` and keeps it in `slot`; a new call on the same slot kills the previous one.
/// With `log_event`, every stderr line is also sent to the window under that event name (installs show progress from it).
fn run_in_slot(
    app: &AppHandle, action: &str, payload: &str, slot: &Mutex<Option<Child>>, log_event: Option<&'static str>,
    with_keys: bool,
) -> Result<String, String> {
    // Spawn instead of output()
    let mut cmd = python_command(with_keys)?;
    cmd.arg(action);
    add_payload(&mut cmd, payload);
    cmd.stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut child = cmd.spawn().map_err(|e| e.to_string())?;
    if let Err(e) = send_payload(&mut child, payload) {
        kill_tree(&mut child);
        let _ = child.wait();
        return Err(e);
    }

    // Extract the pipes before moving the child to the state
    let mut stdout = child.stdout.take().ok_or("Failed to capture stdout")?;
    let stderr = child.stderr.take().ok_or("Failed to capture stderr")?;

    // 2. Lock the Mutex and store the child process safely
    let my_pid = child.id();
    {
        let mut lock = lock_slot(slot);
        // If there's an existing process stuck, kill it before starting a new one
        if let Some(mut old_child) = lock.take() {
            kill_tree(&mut old_child);
            let _ = old_child.wait();
        }
        *lock = Some(child);
    }

    // 3. Read stderr on a separate thread to prevent OS pipe deadlocks
    // The full text is kept for the error; the lines also go out as events so long installs can show progress.
    let app_for_log = app.clone();
    let stderr_thread = thread::spawn(move || {
        let mut err_str = String::new();
        for line in std::io::BufReader::new(stderr).split(b'\n').map_while(Result::ok) {
            let line = String::from_utf8_lossy(&line).trim_end_matches('\r').to_string();
            if let Some(event) = log_event {
                let _ = app_for_log.emit(event, line.clone());
            }
            err_str.push_str(&line);
            err_str.push('\n');
        }
        err_str
    });

    // 4. Read stdout on the main task thread
    // This will naturally block here until the process finishes OR gets killed.
    let mut out_str = String::new();
    let _ = stdout.read_to_string(&mut out_str);

    let err_str = stderr_thread.join().unwrap_or_default();

    // 5. Streams are closed. Clean up and get the exit status.
    // Only this call's own process is reaped here: if a newer call (or a cancel) replaced it, the slot holds someone else's child.
    let mut lock = lock_slot(slot);
    if lock.as_ref().map(|c| c.id()) == Some(my_pid) {
        if let Some(mut child) = lock.take() {
            match child.wait() {
                Ok(status) => {
                    if status.success() {
                        return Ok(out_str);
                    } else {
                        return Err(failure_text(&out_str, &err_str));
                    }
                }
                Err(e) => return Err(e.to_string()),
            }
        }
    }

    // The slot was taken: a cancel or a newer call already killed and reaped this one.
    Err("Process was cancelled".to_string())
}
// Quick read-only modes that run beside the tracked process instead of replacing it,
// so a background scan can't kill a TTS stage or an assistant call.
const UTILITY_MODES: &[&str] = &[
    "extract_words", "extract_place_words", "get_furigana",
    // What the Voice tab, the setup checklist and the settings ask on every mount; on the shared slot they cancelled each other.
    "tts_voices_list", "tts_engines", "tts_cache_info", "system_info", "list_fonts", "overview_length", "overview_cues",
    // A voice sample (dictionary Listen, Voice tab preview): on the shared slot it killed a running "Make again" job.
    "tts_voice_preview", "scene_list", "scene_list_check", "card_styles", "components_list", "addons_list", "layout_preview",
    // Add-on install / remove / switch write only the add-ons folder, never the project; on the shared slot they cancelled a running job.
    "addon_install", "addon_remove", "addon_enable", "addon_catalog", "addon_install_catalog",
    // Any add-on's own quick call (`action_<action>` on its class): Python checks the add-on, so a new one needs no entry here.
    "addon_action",
    // Stateless: the render estimate and the image converter must not kill a running job.
    "estimate", "convert_images",
    // Ten seconds of drawing and encoding in a temporary folder; writes only the render times file.
    "speed_test",
    // Redraws the leg cards' pictures from their files; no map, so a running render is not touched.
    "redraw_cards",
    // The photo board's spec for the editor preview: draws pictures from files, writes nothing, must not kill a running job.
    "photo_board_spec",
    // Which walks have a live plan or an old color: reads the project's notes, sweeps only the shared cache.
    "live_walks",
    // The whole video as a list before its media exist: reads the project, notes only what each part was made from.
    "draft_timeline",
    // Noise reduction: one short ffmpeg run per recording, writes only the cleaned copies.
    "clean_audio",
    // Magic cut: where a recording is quiet; writes nothing.
    "silences",
];

#[tauri::command]
pub async fn run_python_utility(action: String, payload: String) -> Result<String, String> {
    if !UTILITY_MODES.contains(&action.as_str()) {
        return Err(format!("Not a utility mode: {action}"));
    }
    let mut cmd = python_command(false)?;
    cmd.arg(&action);
    add_payload(&mut cmd, &payload);
    let out = tauri::async_runtime::spawn_blocking(move || run_listed(cmd, &payload))
        .await
        .map_err(|e| e.to_string())??;
    if out.status.success() {
        Ok(String::from_utf8_lossy(&out.stdout).into_owned())
    } else {
        Err(failure_text(&String::from_utf8_lossy(&out.stdout), &String::from_utf8_lossy(&out.stderr)))
    }
}

// The utility runs still going. They run side by side, so they have no slot, but quitting the app must end them too.
static UTILITY_PIDS: Mutex<Vec<u32>> = Mutex::new(Vec::new());

fn utility_pids() -> std::sync::MutexGuard<'static, Vec<u32>> {
    UTILITY_PIDS.lock().unwrap_or_else(|poisoned| poisoned.into_inner())
}

/// Runs a utility to its end, listed for `kill_utilities` while it runs.
fn run_listed(mut cmd: Command, payload: &str) -> Result<std::process::Output, String> {
    let mut child = cmd.stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().map_err(|e| e.to_string())?;
    let pid = child.id();
    utility_pids().push(pid);
    let out = send_payload(&mut child, payload).and_then(|_| child.wait_with_output().map_err(|e| e.to_string()));
    utility_pids().retain(|p| *p != pid);
    out
}

pub(crate) fn kill_utilities() {
    let pids: Vec<u32> = utility_pids().drain(..).collect();
    for pid in pids {
        runtime::kill_pid_tree(pid);
    }
}

/// What a failed run reports: main.py prints its failure as JSON on STDOUT (stderr only carries progress text),
/// so that goes first; returning stderr alone left the app showing "Process terminated" for every error.
fn failure_text(stdout: &str, stderr: &str) -> String {
    let text = if stdout.trim().is_empty() { stderr.trim() } else { stdout.trim() };
    if text.is_empty() { "Process terminated".to_string() } else { text.to_string() }
}

#[tauri::command(async)]
pub fn cancel_python_blueprint(state: State<'_, BlueprintState>) -> Result<String, String>{
    let mut lock = lock_slot(&state.process);

    if let Some(mut child) = lock.take() {
        kill_tree(&mut child);
        let _ = child.wait();
        Ok("Cancelled".to_string())
    } else {
        Ok("No active process to cancel".to_string())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_failed_run_reports_main_pys_json_not_an_empty_stderr() {
        assert_eq!(failure_text("{\"success\": false, \"error\": \"bad\"}\n", ""), "{\"success\": false, \"error\": \"bad\"}");
        assert_eq!(failure_text("", "Traceback ..."), "Traceback ...");
        assert_eq!(failure_text(" ", " "), "Process terminated");
    }

    #[test]
    fn map_pictures_have_a_lane_of_their_own() {
        for job in ["walk:1", "record:2", "overview --force", "intro", "ending", "outro"] {
            assert!(draws_pictures(&format!("make {job}")), "{job}");
        }
        for job in ["voice:leg:1 --keep-server", "voice:script", "clip:0 --force", "photos", "sub_course", "idle"] {
            assert!(!draws_pictures(&format!("make {job}")), "{job}");
        }
    }

    #[cfg(target_os = "windows")]
    #[test]
    fn quitting_ends_a_running_utility_and_what_it_started() {
        // powershell under cmd holds the output pipes, so the run only returns early if the whole tree dies.
        let mut cmd = Command::new("cmd");
        cmd.args(["/C", "powershell -NoProfile -Command Start-Sleep 20"]);
        let started = std::time::Instant::now();
        let run = thread::spawn(move || run_listed(cmd, ""));
        thread::sleep(std::time::Duration::from_millis(2000));

        kill_utilities();

        assert!(!run.join().unwrap().unwrap().status.success());
        assert!(started.elapsed().as_secs() < 12, "the utility was left running");
        assert!(utility_pids().is_empty());
    }
}
