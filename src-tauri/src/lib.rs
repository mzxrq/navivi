mod project_files;
mod runtime;
mod oauth;
mod secrets;
mod commands;
mod db;
use std::sync::atomic::AtomicBool;
use std::sync::Mutex;
use std::thread;
use std::time::Duration;
use std::fs;
use tauri::{AppHandle, Manager, State};

use commands::python::BlueprintState;
use commands::{archive, files, kill_tracked_children, python, render, system, updater};

// Startup: a small "splash" window plays the logo while the (hidden) main window loads; app_ready swaps them.
struct StartedAt(std::time::Instant);
const SPLASH_MIN: Duration = Duration::from_millis(3600);
const SPLASH_GIVE_UP: Duration = Duration::from_secs(25);

fn reveal_main(app: &AppHandle) {
    if let Some(splash) = app.get_webview_window("splash") {
        if let Some(main) = app.get_webview_window("main") {
            let _ = main.show();
            let _ = main.set_focus();
        }
        let _ = splash.close();
    }
}

#[tauri::command]
async fn app_ready(app: AppHandle, started: State<'_, StartedAt>) -> Result<(), String> {
    let wait = SPLASH_MIN.saturating_sub(started.0.elapsed());
    if !wait.is_zero() {
        tauri::async_runtime::spawn_blocking(move || thread::sleep(wait)).await.map_err(|e| e.to_string())?;
    }
    reveal_main(&app);
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        // The frontend's Ollama calls (src/services/ollamaApi.ts) go through
        // @tauri-apps/plugin-http; without this they fail with "plugin http not found".
        .plugin(tauri_plugin_http::init())
        // Opens a provider's "get an API key" page in the browser (Settings > AI models).
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            runtime::init(runtime::Layout {
                dev_script_exists: runtime::running_from_repo(),
                resource_dir: app.path().resource_dir().ok().map(runtime::clean_path),
                local_data_dir: app.path().app_local_data_dir().ok().map(runtime::clean_path),
            });
            updater::clean_downloads(app.handle());
            let dir = app.path().app_data_dir()?;
            fs::create_dir_all(&dir)?;
            let conn = db::open(&dir.join("navivi.db"))?;
            secrets::move_map_keys_from_db(&conn);
            app.manage(db::DbState(Mutex::new(conn)));
            app.manage(StartedAt(std::time::Instant::now()));
            // If the page never reports in (a crash while loading), don't leave the user on the splash.
            let handle = app.handle().clone();
            thread::spawn(move || {
                thread::sleep(SPLASH_GIVE_UP);
                reveal_main(&handle);
            });
            Ok(())
        })
        .manage(oauth::OauthListener::default())
        .manage(updater::UpdaterState::default())
        .manage(BlueprintState {
            process: Mutex::new(None),
            install_process: Mutex::new(None),
            background_process: Mutex::new(None),
            picture_process: Mutex::new(None),
            render_process: Mutex::new(None),
            render_cancelled: AtomicBool::new(false),
        })
        .invoke_handler(tauri::generate_handler![
            python::run_python_blueprint,
            python::run_python_utility,
            render::cancel_export,
            runtime::runtime_cancel,
            python::run_python_install,
            python::cancel_python_install,
            python::run_python_background,
            python::cancel_python_background,
            python::cancel_python_blueprint,
            render::cancel_render,
            render::start_render,
            system::wake_up_ollama,
            render::export_video,
            app_ready,
            updater::check_for_update,
            updater::download_update,
            updater::install_update,
            files::copy_asset_file,
            files::photo_origin,
            files::open_in_explorer,
            files::folder_size,
            runtime::runtime_status,
            system::install_vc_runtime,
            runtime::runtime_install,
            oauth::oauth_listen_start,
            oauth::oauth_listen_wait,
            oauth::oauth_listen_cancel,
            secrets::secret_set,
            secrets::secret_get,
            secrets::secret_delete,
            project_files::export_project_archive,
            project_files::tidy_project_folder,
            project_files::duplicate_project_folder,
            archive::unzip_project,
            files::convert_gps_to_gpx,
            db::commands::project_upsert,
            db::commands::project_get,
            db::commands::project_list,
            db::commands::project_update,
            db::commands::project_touch_opened,
            db::commands::project_forget_opened,
            db::commands::project_import_legacy,
            db::commands::settings_get,
            db::commands::settings_put,
            db::commands::settings_patch,
            db::commands::version_create,
            db::commands::version_list,
            db::commands::version_get,
            db::commands::version_rename,
            db::commands::version_delete,
            db::commands::route_cache_get_all,
            db::commands::route_cache_replace,
            db::commands::app_setting_get,
            db::commands::app_setting_set,
        ])
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app_handle, event| {
            // A force-closed window (or OS shutdown) previously left any
            // running Python worker (and whatever bundled server it had
            // itself spawned: TTS, ComfyUI) running with nothing left to
            // supervise it. Kill whatever this app is still tracking on exit.
            if let tauri::RunEvent::ExitRequested { .. } = event {
                if let Some(state) = app_handle.try_state::<BlueprintState>() {
                    kill_tracked_children(&state);
                }
            }
        });
}

