# CreatorKit OSS

A free desktop editor for turning recordings into short clips on Apple Silicon. Trim a take, remove long pauses, fit a social frame and write a new MP4 with optional subtitle files. All editing and recognition run locally. No account, API key or subscription is required.

**Status** • Development MVP. Test a short clip before processing a large collection. Keep your source files backed up.

## Install on macOS

Use an arm64 Terminal, Git, Homebrew, Python 3.12 and FFmpeg 7 or newer with ffprobe, libx264 and AAC. If you already have a suitable Python and FFmpeg, skip the Homebrew step and substitute your Python executable.

```sh
brew install python@3.12 ffmpeg
git clone https://github.com/nitinyadav223/creatorkit-oss.git
cd creatorkit-oss
# While the editor is under review
git switch feat/local-editor
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./CreatorKit.command
```

On subsequent launches, double-click **CreatorKit.command** in Finder or run it from this directory. To load files on startup, run `./CreatorKit.command "/path/to/clip.mp4"`. The launcher uses the virtual environment in this checkout.

## Edit and export

1. Drop local MP4, MOV, M4V, AVI, MKV or WebM files into the window or choose **Import videos**. Select a clip in Media. Removing a list entry leaves the file on disk.
2. Play or pause the source. Click the timeline to seek. Drag its mint handles, type seconds, or press **In** and **Out** at the playhead. **Keep selection** exports the marked range. **Cut selection** removes that range and joins the remaining ends. Each clip remembers one selection until removed or the app closes.
3. Choose the original frame or fit the full picture into 9:16 (1080×1920), 4:5 (1080×1350), 1:1 (1080×1080) or 16:9 (1920×1080). Black bars preserve framing. Smaller sources can be enlarged.
4. Choose H.264 quality. CRF 18 preserves more detail, 23 balances quality and size, 29 prioritizes smaller files. Output size depends on content and resolution. A re-encode can be larger than the original.
5. Enable **Remove silence** if needed. Start at −35 dB and 0.5 seconds. Lower the threshold to retain quiet speech. Increase the pause duration to keep shorter breaths. The detector keeps about 80 ms at each edge. Background music may prevent detection. Video without an audio track skips this step.
6. Optionally choose a caption language. Check **Process entire list** to apply the same frame, quality, audio and caption settings to every clip, with independent In/Out marks. Otherwise only the selected file is exported.
7. Choose **Export…** and a writable local folder on APFS. Settings are captured when the job starts. The progress bar combines files, with an estimate during encoding. Analysis and recognition can take time without moving the bar. **Cancel export** stops pending work and retains completed files. **Show exports** opens the destination.

The player displays the source. Cuts, silence removal, frame changes and captions are applied during export. Reimport the result to review it. Exports use the first video and optional first audio stream, H.264 8-bit 4:2:0 and AAC. HDR, anamorphic video, multiple audio tracks and very long recordings with thousands of edits need additional testing.

## Optional offline subtitles

Install [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and a multilingual model once. Downloads require internet access. Media never goes to a recognition service.

```sh
brew install whisper-cpp
whisper-cli --help
curl -fL https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.bin -o .venv/ggml-tiny.bin
echo "be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21  .venv/ggml-tiny.bin" | shasum -a 256 -c -
```

Restart after installation. The editor detects that model or accepts another local multilingual GGML file via **Select model…**. Avoid English-only `.en` models for Hindi. English and Hindi set the transcription language directly. Hinglish uses automatic language detection with a bilingual prompt. Code switching, spelling and script choice vary. Review every transcript. Larger multilingual models can improve accuracy at a cost in RAM and time.

Recognition uses the edited audio, so both UTF-8 SRT and WebVTT sidecars follow the exported timeline. Captions are separate files. If transcription fails, retry with captions off to produce just the MP4.

## Troubleshooting

- **Missing encoder** — Check `ffmpeg -encoders | grep libx264`, `ffprobe -version` and your PATH. A current full FFmpeg build is recommended.
- **Preview unavailable** — Qt and the installed FFmpeg may support different codecs. Try an SDR H.264 MP4 with AAC.
- **Cannot publish output** — Use a local folder with hard-link support and enough space for the render, subtitles and temporary mono WAV. Exports get an `-edited` suffix and a number on collisions. Existing paths are never overwritten.
- **Qt startup error** — Use a regular logged-in macOS desktop session. Restricted runners may block processor detection. Check `uname -m` and recreate the virtual environment with an arm64 Python if needed.

## Development

`app.py` owns the Qt window, timeline and batch thread. `engine.py` probes media, calculates kept ranges, encodes, runs recognition and publishes files. Tests create temporary videos with FFmpeg.

```sh
.venv/bin/python -m unittest tests.test_engine -v
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -v
```

See [contributing](CONTRIBUTING.md), [security](SECURITY.md), [roadmap](ROADMAP.md) and [third-party licenses](THIRD_PARTY.md). CreatorKit source is under the [MIT license](LICENSE).
