# Notices

Altero combines two open-source projects. Their licences and the model
licences below still apply.

## Face engine: Deep-Live-Cam

- Source: https://github.com/hacksider/Deep-Live-Cam
- Copied into `face/` (version 2.2, GitHub Edition) without its git history.
- Licence: GNU Affero General Public License v3.0. See `LICENSE`.

Because Altero includes AGPL-3.0 code, Altero as a whole is distributed under
AGPL-3.0. If you distribute Altero, or let people use a modified version over a
network, you must offer them its complete source code under the same licence.

## Voice engine: VCClient

- Source: https://github.com/w-okada/voice-changer (v3.0.2)
- Licence: MIT, copyright w-okada. `setup.ps1` downloads the official Windows
  build into `voice/vcclient/`, after checking its SHA-256. That folder
  contains `LICENSE.txt` and `THIRD-PARTY-LICENSES.txt`.
- Altero runs the unmodified `vcclient-server.exe` and talks to it over its
  local HTTP API.

## Models

- InsightFace models (`buffalo_l`, `inswapper_128`) are licensed for
  non-commercial research use only. See
  https://github.com/deepinsight/insightface#license.
- GFPGAN / GPEN face enhancers: see their upstream projects.
- HuBERT and RMVPE, downloaded by VCClient: see
  https://huggingface.co/lj1995/VoiceConversionWebUI.
- Each RVC voice model has its own terms. The sample voices show theirs before
  you download them.

## Responsible use

Only use a face or voice that is yours, or that you have explicit permission
to use. Tell people when they are seeing or hearing a deepfake. Using these
tools to impersonate someone, or to deceive or defraud anyone, is illegal in
most places.
