# Altero: notes for Claude

Altero is a Windows desktop app (PySide6) for live face swap and live voice
conversion. It's private and owned by Gmax-13; the remote is
https://github.com/Gmax-13/Altero (private).

## Layout

- `altero/`: the app.
  - `face_engine.py` drives Deep-Live-Cam's `modules` package without its UI. Its live loop mirrors `face/modules/ui.py` `_ProcessingWorker`. Output goes to OBS Virtual Camera through `pyvirtualcam`, using the `obs` backend.
  - `voice_engine.py` launches `voice/vcclient/vcclient-server.exe` hidden (`--port <free> --token <random> --data-dir %APPDATA%\Altero\voice`) and drives its REST API at `/api/v1`. A Windows job object kills the server if Altero dies. The server owns the model, pitch and device settings; Altero doesn't duplicate them.
  - `dxgi.py` enumerates GPUs in the DXGI order that VCClient's DirectML `gpu_device` uses. On this PC, 0 is the RTX 5050 and 1 is the Radeon 780M. Voice defaults to the non-NVIDIA GPU.
  - `bootstrap.py` must run before onnxruntime is imported. It puts `face/` on `sys.path`, registers the CUDA DLL folders from the torch wheel, and finds a winget-installed ffmpeg if PATH is stale.
  - `ui/` holds the pages (studio, face, voice, files, system), `widgets.py`, `theme.py` (dark purple cyber theme, as the user asked) and `icon.py` (the icon is drawn in code).
- `face/`: a plain copy of Deep-Live-Cam 2.2, GitHub Edition (AGPL-3.0), without its git history. Keep changes here minimal so upstream fixes can be re-copied. Models go in `face/models/` (gitignored).
- `voice/vcclient/`: the VCClient v3.0.2 Windows build (MIT). It's gitignored; `setup.ps1` fetches it with a pinned SHA-256.
- `setup.ps1` sets up a fresh PC. `Altero.bat` launches with `pythonw`; `Altero-debug.bat` launches with a console. The desktop shortcut points to `venv\Scripts\pythonw.exe main.py`.

## VCClient v3 API facts (from its `docs/api.md`)

- The default route is `ws`/`ws`. Altero sets `PUT /route {"input":"mic","output":"speaker"}` before `POST /start`.
- Upload is the raw body (`application/octet-stream`) to `POST /models/upload?name=...`, not multipart.
- `PATCH /settings`, `PUT /route` and `PATCH /models/{id}` reject unknown keys. Model-level keys (`pitch_shift`, `index_ratio`, `protect`, `chunk_sec`, `context_sec`, `speaker_id`) return 409 when no model is selected. `*_sec` values must be multiples of 0.01.
- There is no shutdown endpoint. Altero calls `POST /stop`, then `GET /storage` (which flushes settings), then terminates the process.
- If the server is killed mid-download, the HuBERT/RMVPE download can stall. Fix: stop every `vcclient-server`, delete `%APPDATA%\Altero\voice\shared\.download.lock`, then restart. The `.part` file resumes.

## Machine facts (this PC)

- Windows 11, Ryzen 7 260, 16 GB RAM, an RTX 5050 Laptop GPU with 8 GB (driver 582.05, which reports CUDA 13.0) and a Radeon 780M.
- Python 3.12 venv. torch 2.13.0+cu132 and onnxruntime-gpu 1.30.0 work on the 13.0 driver through CUDA minor-version compatibility.
- ffmpeg 9.1 (winget Gyan.FFmpeg), OBS Studio 33.0.3 and the VS 2022 C++ Build Tools are installed. VB-Audio Virtual Cable (Pack46) is installed too. In VCClient it shows as "CABLE Input (VB-Audio Virtual Cable)" for output and "CABLE Output (VB-Audio Virtual Cable)" for input. Installing it made CABLE Input the Windows default speaker, so the default was set back to the Realtek speakers through IPolicyConfig. Watch for this after any driver reinstall.
- Measured: detection takes 12.5 ms at det 640, the swap 26 ms, and the full live loop about 39 ms per frame. The webcam drops to 10–15 fps in dim light and is then the bottleneck. These numbers were measured on battery.

## Status (2026-12-23)

- Tested OK: face warm-up on CUDA, live swap from the webcam to OBS Virtual Camera, image file swap with the NSFW filter, the voice server lifecycle and its config (DirectML on adapter 1), base models downloaded, and screenshots of every page.
- Not yet tested: live voice conversion. It needs a voice model; the user chooses a sample, whose terms Altero shows, or their own `.pth`. Video file swaps haven't been tested either.

## Conventions

- Keep NSFW filtering for files on by default, and keep the responsible-use text on the System page and in the README and NOTICE.
- Run long installs and downloads in the background. The network here drops sometimes, so use resumable downloads (`curl -C -`).
