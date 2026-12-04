#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::{
    net::{TcpListener, TcpStream, SocketAddr},
    path::PathBuf,
    sync::Mutex,
    thread,
    time::Duration,
};

use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_shell::{
    process::{CommandChild, CommandEvent},
    ShellExt,
};

struct BackendProcess(Mutex<Option<CommandChild>>);

fn wait_for_backend(address: SocketAddr) -> bool {
    for _ in 0..80 {
        if TcpStream::connect_timeout(&address, Duration::from_millis(250)).is_ok() {
            return true;
        }
        thread::sleep(Duration::from_millis(250));
    }
    false
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .setup(|app| {
            let data_dir: PathBuf = app.path().app_data_dir()?;
            std::fs::create_dir_all(&data_dir)?;

            let listener = TcpListener::bind("127.0.0.1:0")?;
            let port = listener.local_addr()?.port();
            drop(listener);

            let database_path = data_dir.join("dz_media.sqlite3");
            let port_arg = port.to_string();
            let command = app
                .shell()
                .sidecar("dz-news-radar-server")?
                .set_process_group(true)
                .kill_on_drop(true)
                .args(["--host", "127.0.0.1", "--port", port_arg.as_str()])
                .env(
                    "DZ_NEWS_RADAR_DB_PATH",
                    database_path.to_string_lossy().to_string(),
                )
                .current_dir(data_dir.clone());

            let (mut receiver, child) = command.spawn()?;
            tauri::async_runtime::spawn(async move {
                while let Some(event) = receiver.recv().await {
                    match event {
                        CommandEvent::Stdout(line) => {
                            println!("[DZ MEDIA] {}", String::from_utf8_lossy(&line));
                        }
                        CommandEvent::Stderr(line) => {
                            eprintln!("[DZ MEDIA] {}", String::from_utf8_lossy(&line));
                        }
                        CommandEvent::Error(error) => {
                            eprintln!("[DZ MEDIA] sidecar error: {error}");
                        }
                        _ => {}
                    }
                }
            });

            let address: SocketAddr = format!("127.0.0.1:{port}").parse()?;
            if !wait_for_backend(address) {
                let _ = child.kill();
                return Err(std::io::Error::new(std::io::ErrorKind::TimedOut, "The local DZ MEDIA service did not start within 20 seconds.").into());
            }

            app.manage(BackendProcess(Mutex::new(Some(child))));
            let url = format!("http://127.0.0.1:{port}/dashboard").parse::<url::Url>()?;
            WebviewWindowBuilder::new(app, "main", WebviewUrl::External(url))
                .title("DZ MEDIA")
                .inner_size(1380.0, 900.0)
                .min_inner_size(1024.0, 700.0)
                .build()?;

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build DZ MEDIA desktop application");

    app.run(|handle, event| {
        if matches!(event, RunEvent::Exit) {
            if let Some(state) = handle.try_state::<BackendProcess>() {
                if let Ok(mut process) = state.0.lock() {
                    if let Some(child) = process.take() {
                        let _ = child.kill();
                    }
                }
            }
        }
    });
}
