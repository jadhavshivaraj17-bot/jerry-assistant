JERRY for Windows

Unzip this folder and run jerry.exe. It starts the relay on 0.0.0.0:8787 when pair.token exists, and stops that process when you quit Jerry. Copy pair.token into the phone's Pairing token field. Run allow-lan.ps1 and answer yes to open port 8787 on the private firewall profile only. Run allow-local-model.ps1 and answer yes if private mode should download the small local model.

The folder contains an embedded Python (python\python.exe) and the relay source (server\). jerry.exe runs start-relay.ps1, which uses relay.exe when that file is present, then the embedded Python, then python on PATH. Kokoro downloads its voice model into your user cache the first time a preview plays. Without the relay, Jerry uses the Windows system voice.

Copy .env.example to .env and put GEMINI_API_KEY and GROQ_API_KEY there if you want those free speech services. You can also type the keys in Settings. This zip does not contain any keys.

If jerry.exe says a Visual C++ DLL is missing, install the Microsoft Visual C++ 2015-2022 redistributable (x64), or run check-vcruntime.ps1. This folder includes MSVCP140.dll, VCRUNTIME140.dll, and VCRUNTIME140_1.dll when the build machine had them.

Windows 11 Smart App Control can block this unsigned jerry.exe. Signing is not available yet. Turn Smart App Control off if Windows refuses to start Jerry. If the relay does not answer http://127.0.0.1:8787/health, read relay.log next to jerry.exe.

This folder may include ffmpeg.exe and ffprobe.exe from an LGPL FFmpeg build, used to render a vertical video. See THIRD_PARTY_NOTICES.md in this folder.

Jerry never sends email. Screen actions such as DisplaySwitch, PowerPoint, Excel, and PDF run only after you confirm. Meeting notes capture the Windows loopback only after you confirm.
