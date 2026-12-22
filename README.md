# Altero

A single Windows desktop app for a live face swap and live voice conversion:

- **Face**: Deep-Live-Cam's swap engine on your NVIDIA GPU (CUDA). The output
  goes straight to **OBS Virtual Camera**, which call and streaming apps can
  select as a webcam.
- **Voice**: VCClient's real-time RVC voice conversion. It runs on a second
  GPU through DirectML (by default, the one that isn't NVIDIA), so the face
  swap keeps the NVIDIA card to itself.
- **Dashboard**: a live preview, a face picker, voice models with pitch
  control, level meters and one **GO LIVE** button.

## Pages

| Page | What it does |
|---|---|
| **Studio** | Live preview, face and voice quick controls, GO LIVE, system status |
| **Face** | Source face, camera, opacity, sharpness, mouth and forehead masking, enhancer, virtual camera |
| **Voice** | Voice models (add a `.pth` with an optional `.index`), sample voices, audio routing, pitch, index ratio, protect, chunk size, gains, voice GPU, latency |
| **Files** | Swap the face in a saved photo or video |
| **System** | Health checks, routing help, folders, credits |

## Setup (Windows 10/11)

Prerequisites:

- Python 3.12. Versions 3.11 to 3.14 also work.
- The Microsoft C++ Build Tools, because insightface is compiled during install:
  `winget install Microsoft.VisualStudio.2022.BuildTools --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"`
- ffmpeg, for video files: `winget install Gyan.FFmpeg`
- OBS Studio, for the virtual camera: `winget install OBSProject.OBSStudio`
- A virtual audio cable, to send the voice to other apps:
  [VB-Audio Virtual Cable](https://vb-audio.com/Cable/)

Then run this from the repository folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

`setup.ps1` does the following:

- creates `venv`
- installs the CUDA 13.2 builds of PyTorch and ONNX Runtime (if an NVIDIA GPU is found) and the other requirements
- downloads the face models
- downloads VCClient 3.0.2 and checks its SHA-256
- creates an **Altero** shortcut on the desktop

Re-running it is safe. Use `-Cpu` to skip the CUDA packages.

Start Altero with the desktop shortcut or `Altero.bat`. `Altero-debug.bat` also
shows a console with engine logs.

## Using it in a call or stream

1. **Video**: turn on *Send to virtual camera*. In the other app, choose
   **OBS Virtual Camera** as the camera. Don't start OBS's own virtual camera at
   the same time.
2. **Voice**: on the Voice page, set *Output* to **CABLE Input**. In the other
   app, choose **CABLE Output** as the microphone.
3. Press **GO LIVE**.

## Layout

```
altero/          the Altero app (PySide6)
  face_engine.py   drives face/modules (Deep-Live-Cam) without its UI
  voice_engine.py  launches voice/vcclient/vcclient-server.exe hidden, REST client
  dxgi.py          lists GPUs in the order VCClient's DirectML backend uses
  ui/              pages, widgets, purple cyber theme
face/            Deep-Live-Cam 2.2 engine (AGPL-3.0)
voice/vcclient/  VCClient 3.0.2 Windows build (MIT), downloaded by setup.ps1
main.py          entry point
```

Settings are stored in `%APPDATA%\Altero\settings.json`. Voice models and
voice settings are in `%APPDATA%\Altero\voice\`. Logs are in
`%APPDATA%\Altero\logs\`.

## Licence and responsible use

Altero is AGPL-3.0, because it includes Deep-Live-Cam. See `LICENSE` and
`NOTICE.md` for the licences of VCClient (MIT) and the models. The InsightFace
models are licensed for non-commercial use only.

Only use a face or voice you own or have explicit permission to use. Tell
people when they're seeing or hearing a deepfake.
