//! What the machine needs besides Python: the Ollama server and the Visual C++ runtime.
use std::net::TcpStream;
use std::path::Path;
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::Duration;

use crate::runtime;

// The ollama server this app started (0: none, or one that was already running). Killed on exit with the rest.
pub(crate) static OLLAMA_PID: AtomicU32 = AtomicU32::new(0);

fn is_ollama_running() -> bool {
    TcpStream::connect_timeout(
        &"127.0.0.1:11434".parse().unwrap(), 
        Duration::from_millis(500)
    ).is_ok()
}

// PATH first, then the build downloaded into the app's bin folder, then the per-user installer's folder.
fn ollama_candidates() -> Vec<std::path::PathBuf> {
    let mut found = vec![std::path::PathBuf::from("ollama")];
    found.push(runtime::get().bundled_ollama());
    if let Ok(local) = std::env::var("LOCALAPPDATA") {
        found.push(Path::new(&local).join("Programs").join("Ollama").join("ollama.exe"));
    }
    found
}

#[tauri::command(async)]
pub fn wake_up_ollama() -> Result<String, String> {
    if is_ollama_running() {
        return Ok("Ollama OK".to_string());
    }

    let mut last_error = String::new();
    for exe in ollama_candidates() {
        if exe.components().count() > 1 && !exe.exists() {
            continue;
        }
        let mut serve = Command::new(&exe);
        runtime::hide_window(&mut serve);
        let spawned = serve
            // Only this app's own origins: "*" would let any web page the user visits call the local model server.
            .env("OLLAMA_ORIGINS", "http://tauri.localhost,https://tauri.localhost,tauri://localhost,http://localhost:1420,http://127.0.0.1:1420")
            .arg("serve")
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn();
        match spawned {
            // Only a server this app started is tracked (one already running returned above), so quitting
            // never ends the user's own ollama.
            Ok(child) => {
                OLLAMA_PID.store(child.id(), Ordering::SeqCst);
                return Ok("Ollama server started.".to_string());
            }
            Err(e) => last_error = e.to_string(),
        }
    }
    Err(format!("Ollama is not installed or could not be started ({})", last_error))
}


/// Downloads Microsoft's Visual C++ redistributable and runs it; Windows shows its own permission prompt (UAC).
/// Done here, not in Python: a clean PC may need it before the Python tools exist.
#[tauri::command]
pub async fn install_vc_runtime() -> Result<(), String> {
    if runtime::vc_runtime_present() {
        return Ok(());
    }
    // The code that gets elevated: a fresh random folder per run (not a fixed %TEMP% name another process could swap) and a valid
    // Microsoft Authenticode signature before it starts. The setup program has the same script (setup/src/system.rs).
    let script = r#"$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$dir = Join-Path ([IO.Path]::GetTempPath()) ('navivi-vc-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir | Out-Null
try {
  $f = Join-Path $dir 'vc_redist.x64.exe'
  Invoke-WebRequest 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile $f -UseBasicParsing
  $sig = Get-AuthenticodeSignature -LiteralPath $f
  if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') { throw 'The downloaded file is not signed by Microsoft, so it was not run.' }
  $p = Start-Process -FilePath $f -ArgumentList '/install','/quiet','/norestart' -Verb RunAs -Wait -PassThru
  $code = $p.ExitCode
} finally { Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue }
exit $code"#;
    let output = tauri::async_runtime::spawn_blocking(move || {
        let mut cmd = Command::new("powershell");
        runtime::hide_window(&mut cmd);
        cmd.args(["-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script]).output()
    })
    .await
    .map_err(|e| e.to_string())?
    .map_err(|e| e.to_string())?;
    // 1638: a newer one is already there; 3010: installed, restart pending.
    let code = output.status.code().unwrap_or(-1);
    if matches!(code, 0 | 1638 | 3010) || runtime::vc_runtime_present() {
        Ok(())
    } else {
        Err(format!("The Visual C++ runtime was not installed (exit {code}). {}", String::from_utf8_lossy(&output.stderr).trim()))
    }
}
