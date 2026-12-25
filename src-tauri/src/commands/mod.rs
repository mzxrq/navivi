//! The commands the window calls, split by what they touch.
pub mod archive;
pub mod files;
pub mod python;
pub mod render;
pub mod system;
pub mod updater;

use std::sync::atomic::Ordering;

use python::{kill_tree, lock_slot, BlueprintState};
use crate::runtime;

pub(crate) fn kill_tracked_children(state: &BlueprintState) {
    state.render_cancelled.store(true, Ordering::SeqCst);
    for slot in [&state.process, &state.install_process, &state.background_process, &state.picture_process, &state.render_process] {
        if let Some(mut child) = lock_slot(slot).take() {
            kill_tree(&mut child);
        }
    }
    render::kill_export();
    python::kill_utilities();
    let ollama = system::OLLAMA_PID.swap(0, Ordering::SeqCst);
    if ollama != 0 {
        runtime::kill_pid_tree(ollama);
    }
    let _ = runtime::runtime_cancel(); // the first-run setup's uv / pip / browser download
}

#[cfg(all(test, target_os = "windows"))]
mod tests {
    use std::collections::HashSet;
    use std::process::{Child, Command, Stdio};
    use std::sync::Mutex;
    use std::thread;
    use std::time::Duration;

    use super::python::{kill_tree, lock_slot};

    fn ping_pids() -> HashSet<String> {
        let out = Command::new("tasklist")
            .args(["/FI", "IMAGENAME eq PING.EXE", "/FO", "CSV", "/NH"])
            .output()
            .expect("tasklist");
        String::from_utf8_lossy(&out.stdout)
            .lines()
            .filter_map(|l| l.split(',').nth(1).map(|p| p.trim_matches('"').to_string()))
            .filter(|p| p.chars().all(|c| c.is_ascii_digit()) && !p.is_empty())
            .collect()
    }

    #[test]
    fn a_poisoned_process_slot_is_still_usable() {
        let slot = std::sync::Arc::new(Mutex::new(None::<Child>));
        let other = slot.clone();
        let _ = thread::spawn(move || {
            let _guard = other.lock().unwrap();
            panic!("a thread dies while holding the slot");
        })
        .join();
        assert!(slot.is_poisoned());
        assert!(lock_slot(&slot).is_none(), "one panic must not make every later call panic");
    }

    #[test]
    fn kill_tree_also_ends_the_grandchildren() {
        let before = ping_pids();
        let mut child = Command::new("cmd")
            .args(["/C", "ping -n 60 127.0.0.1 >nul"])
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .expect("spawn");
        thread::sleep(Duration::from_millis(1500));
        let started: Vec<String> = ping_pids().difference(&before).cloned().collect();
        assert_eq!(started.len(), 1, "the ping grandchild should be running");

        kill_tree(&mut child);
        let _ = child.wait();
        thread::sleep(Duration::from_millis(1000));
        assert!(!ping_pids().contains(&started[0]), "the grandchild survived");
    }
}
