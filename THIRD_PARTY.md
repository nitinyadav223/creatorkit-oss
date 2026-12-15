# Third-party software

CreatorKit's MIT license covers the project source. Dependencies are installed separately. Check the notices in each build before redistributing binaries.

| Component | Purpose | Upstream license information |
| --- | --- | --- |
| Python | Runtime | [PSF License](https://docs.python.org/3/license.html) |
| PySide6, Shiboken6 and Qt | Widgets, playback, bindings | [Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html), LGPLv3/GPLv3 or commercial terms depending on component. See the installed Qt notices for bundled multimedia libraries. |
| FFmpeg and ffprobe | Decoding, probing, filters and encoding | [LGPL 2.1+ or GPL depending on build](https://ffmpeg.org/legal.html). Check ffmpeg -L and ffmpeg -buildconf. |
| x264 | H.264 encoding through FFmpeg | [GPL or commercial](https://www.videolan.org/developers/x264.html). A GPL-enabled FFmpeg build is required for the usual open-source libx264 configuration. |
| whisper.cpp and ggml | Optional local inference | [MIT](https://github.com/ggml-org/whisper.cpp/blob/master/LICENSE) |
| Whisper multilingual weights | Optional speech recognition | [MIT](https://github.com/openai/whisper#license). Check the source of alternative models. |
| Ruff | Development linting and formatting | [MIT](https://github.com/astral-sh/ruff/blob/main/LICENSE) |
| actions/checkout and actions/setup-python | CI checkout and Python runtime setup | [Checkout MIT](https://github.com/actions/checkout/blob/main/LICENSE), [Setup Python MIT](https://github.com/actions/setup-python/blob/main/LICENSE) |
