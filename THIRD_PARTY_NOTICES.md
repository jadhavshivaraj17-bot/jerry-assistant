# Third-party notices

## Freefall

Windows screen coordinates and per-monitor DPI handling in
`client/windows/runner/screen_control.cpp` follow the approach in Freefall
(virtual-screen origin, 0..65535 absolute mouse input, and per-monitor DPI
awareness). The implementation in this repository is original C++. It is not a
copy of Freefall's Python or Rust sources. Practice mode, window-only
capture, password-field refusal, the capture notice, UI Automation
invoke and toggle, and the local timing log are also original work
inspired by that project. No Freefall source was copied.

Freefall is licensed under the MIT License.

Copyright (c) 2026 Freefall contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

Source: https://github.com/walidboulanouar/freefall

## Kokoro-82M

Jerry's default male voice is Kokoro `am_michael`, labeled Jerry. Adam (`am_adam`),
George (`bm_george`), and Lewis (`bm_lewis`) are the other male English voices
listed in the model's `voices/` directory and `VOICES.md`. The weights are
Apache-2.0. This repository does not include the model files. The laptop relay
can load them with kokoro-onnx when `JERRY_KOKORO_ONNX` points at the model.

Copyright the Kokoro authors. License: Apache License 2.0.
Source: https://huggingface.co/hexgrad/Kokoro-82M

## Edge neural voices

`edge-tts` can speak the male voices `en-GB-RyanNeural`, `en-US-GuyNeural`,
`en-US-AndrewNeural`, `en-IN-PrabhatNeural`, and `en-AU-WilliamNeural`. Those
short names are in the public `edge-tts --list-voices` catalog. The service is
free, unofficial, and online. The picker says so. The `edge-tts` package is
GPL-3.0 and is not vendored here. Jerry does not call ElevenLabs or any paid
speech service.

## Chatterbox

Chatterbox by Resemble AI is MIT licensed. It is optional, laptop-only, and
heavy. A GPU is preferred. Jerry will tune it from a short sample only after
the owner checks that the sample is their own voice or a voice they have
consent to use. It will not clone a celebrity or a third-party voice.
Source: https://github.com/resemble-ai/chatterbox

## Piper

Piper is not linked into Jerry. The current piper engine is GPL-3.0, so it
stays a separate program the owner can install. Jerry does not ship that
binary. The older rhasspy/piper tree is MIT, Copyright (c) 2022 Michael Hansen.
The `en_US-ryan-medium` model card names the RyanSpeech dataset under
CC BY-NC-SA 4.0. XTTS-v2 is not used. Its weights are non-commercial.
Source: https://github.com/rhasspy/piper

## Speech libraries Jerry may call, without copying them

Kokoro on Windows and Android is planned through sherpa-onnx (Apache-2.0).
Local speech recognition may use whisper.cpp or faster-whisper, both MIT.
Groq Whisper and Gemini Live are free-tier network options. Gemini Live is
about 20 requests a day, and the full-duplex model about 5. OpenRouter free
models and Gemini Flash are text fallbacks. Private mode, on by default for
email and meeting notes, keeps that text off Gemini because the free tier may
be reviewed by people.

Ideas for changed frames, a fast checker, line-by-line actions, instant
commands, a kill switch, and a stop button follow public assistant projects
under MIT or Apache-2.0. Jerry does not copy their code. Projects under a
non-commercial or AGPL license were not used.

## RapidFuzz

Near-miss instant commands use RapidFuzz, which is MIT licensed.
Copyright the RapidFuzz contributors.
Source: https://github.com/rapidfuzz/RapidFuzz

## MarkItDown

Local document conversion may use MarkItDown, which is MIT licensed.
Copyright Microsoft Corporation.
Source: https://github.com/microsoft/markitdown

## Short video ideas

The daily 9:16 render follows public ideas from MoneyPrinterTurbo and short-video-maker: an original script, a free local voice, stock clips when a key is present, captions, and an ffmpeg render. Jerry does not copy their code. Both projects are MIT licensed.
MoneyPrinterTurbo: https://github.com/harry0703/MoneyPrinterTurbo
short-video-maker: https://github.com/gyoridavid/short-video-maker

## FFmpeg

The Windows package may include an FFmpeg LGPL build from BtbN, used to render a 9:16 video and to read its duration. Jerry does not ship a GPL FFmpeg build. The render uses the mpeg4 encoder so an LGPL build is enough.
FFmpeg is licensed under the GNU Lesser General Public License.
Source: https://ffmpeg.org
Build: https://github.com/BtbN/FFmpeg-Builds

## Device voice

When Kokoro, Edge, Chatterbox, and Piper are unavailable, Jerry uses the
Android or Windows system voice. That is the last resort.
