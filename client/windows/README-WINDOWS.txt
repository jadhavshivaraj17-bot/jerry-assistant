JERRY for Windows

jerry.exe starts start-relay.ps1, which listens on http://127.0.0.1:8787 and stops when you quit Jerry.

Put GEMINI_API_KEY and GROQ_API_KEY in a file named .env in this folder if you want those free speech services. Jerry does not ship any keys.

Kokoro downloads its voice model into your user cache the first time a preview plays. The device voice is used when the relay is not running.

If jerry.exe says a Visual C++ DLL is missing, install the Microsoft Visual C++ 2015-2022 redistributable (x64). This folder's check-vcruntime.ps1 looks for MSVCP140.dll, VCRUNTIME140.dll, and VCRUNTIME140_1.dll.

Jerry never sends email. Screen actions such as DisplaySwitch, PowerPoint, Excel, and PDF run only after you confirm.
