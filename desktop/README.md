# DZ MEDIA Windows Desktop

The desktop shell is a Tauri v2 wrapper around the existing local FastAPI service. It does not duplicate business logic or require a cloud backend.

## Architecture

1. Tauri starts the bundled PyInstaller Python sidecar.
2. The sidecar binds only to `127.0.0.1` on an available local port.
3. Tauri waits for the local server socket, then opens `/dashboard` in the desktop WebView.
4. On application exit, Tauri terminates the sidecar.
5. SQLite data and local backups live in Tauri's per-user application data directory; the installer directory is not used for mutable data.

The app remains local-first. RSS fetching and optional Gemini use the network only when explicitly configured. Admin APIs require the first-run local administrator account.

## Build on Windows

Requirements: Windows 10/11 x64, Python 3.12 through uv, Node.js 22, Rust 1.94+ with MSVC build tools, and WebView2 Runtime.

From the repository root:

```powershell
./desktop/build-sidecar.ps1
cd desktop
npm install
npm run icon
npm run build
```

The NSIS installer is produced under:

`desktop/src-tauri/target/release/bundle/nsis/`

The GitHub Actions workflow `Desktop Windows Build` builds the same installer and uploads it as the `dz-media-windows-installer` artifact when successful.

## Local configuration

The sidecar's working directory is the app data directory. If you need optional features, create a `.env` file there. Do not put secrets in the install folder or Git.

- The local SQLite database is `dz_media.sqlite3`.
- Backups are stored in a sibling `backups` folder.
- The app chooses an available loopback port at startup.
- No public network interface is opened.

## Current status

This is an initial desktop packaging scaffold. Do not call it a verified installer until the Windows workflow succeeds and the resulting installer is installed and smoke-tested on a real Windows machine. The workflow build is not a substitute for that final manual smoke test.
