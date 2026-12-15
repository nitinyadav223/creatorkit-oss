"""Local media operations. All times are seconds on the source timeline."""

import json
import os
import re
import subprocess as sp
import tempfile
from dataclasses import dataclass
from pathlib import Path
from threading import Event

RATIOS = {
    "Original": None,
    "9:16": (1080, 1920),
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}
FF = [
    "ffmpeg",
    "-nostdin",
    "-hide_banner",
    "-nostats",
    "-protocol_whitelist",
    "file,pipe",
]


@dataclass(frozen=True)
class Clip:
    path: Path
    duration: float
    audio: bool


@dataclass(frozen=True)
class Edit:
    clip: Clip
    start: float
    end: float
    ratio: str = "Original"
    crf: int = 23
    cut: bool = False
    silence: bool = False
    db: int = -35
    gap: float = 0.5
    language: str = ""
    model: str = ""


class Cancelled(Exception):
    pass


def probe(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in {
        ".mov",
        ".mp4",
        ".mkv",
        ".webm",
        ".m4v",
        ".avi",
    }:
        raise ValueError("Choose a local MP4, MOV, MKV, WebM, M4V or AVI file")
    result = sp.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-f",
            {
                ".mov": "mov",
                ".mp4": "mov",
                ".m4v": "mov",
                ".mkv": "matroska",
                ".webm": "matroska",
                ".avi": "avi",
            }[path.suffix.lower()],
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        timeout=15,
    )
    if result.returncode:
        raise ValueError("Unreadable video")
    data = json.loads(result.stdout)
    types = [
        s["codec_type"]
        for s in data["streams"]
        if not s.get("disposition", {}).get("attached_pic")
    ]
    duration = float(data["format"].get("duration", 0))
    if "video" not in types or not 0 < duration < float("inf"):
        raise ValueError("No timed video stream")
    return Clip(path, duration, "audio" in types)


def run(args, stop, progress=lambda t: None):
    if stop.is_set():
        raise Cancelled()
    with (
        tempfile.TemporaryFile() as log,
        sp.Popen(args, stdout=log, stderr=sp.STDOUT) as proc,
    ):
        offset = 0
        try:
            while proc.poll() is None:
                if stop.wait(0.15):
                    raise Cancelled()
                chunk = os.pread(log.fileno(), 65536, offset)
                offset += len(chunk)
                for match in re.findall(rb"out_time_us=(\d+)", chunk):
                    progress(int(match) / 1e6)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        log.seek(0)
        output = log.read().decode(errors="replace")
        if proc.returncode:
            raise RuntimeError(output[-700:])
        return output


def ranges(edit, stop):
    a, b = edit.start, edit.end
    duration = edit.clip.duration
    if not 0 <= a < b <= duration:
        raise ValueError("Set In before Out")
    spans = [(0, a), (b, duration)] if edit.cut else [(a, b)]
    if edit.silence and edit.clip.audio:
        log = run(
            FF
            + [
                "-i",
                str(edit.clip.path),
                "-map",
                "0:a:0",
                "-af",
                f"silencedetect=n={edit.db}dB:d={edit.gap}",
                "-f",
                "null",
                "-",
            ],
            stop,
        )
        starts = re.findall(r"silence_start: ([0-9.e+-]+)", log)
        ends = re.findall(r"silence_end: ([0-9.e+-]+)", log)
        for left, right in zip(starts, ends):
            x, y = float(left) + 0.08, float(right) - 0.08
            if x < y:
                spans = [
                    part
                    for begin, h in spans
                    for part in [(begin, min(h, x)), (max(begin, y), h)]
                    if part[1] - part[0] > 0.01
                ]
    spans = [(begin, h) for begin, h in spans if h - begin > 0.01]
    if not spans:
        raise ValueError("No content left after cuts")
    return spans


def encode(edit, spans, target, stop, progress):
    graph = []
    labels = ""
    for i, (a, b) in enumerate(spans):
        for stream, prefix in (
            [("v", ""), ("a", "a")] if edit.clip.audio else [("v", "")]
        ):
            label = f"[{stream}{i}]"
            source = "V" if stream == "v" else stream
            graph.append(
                f"[0:{source}:0]{prefix}trim=start={a}:end={b},{prefix}setpts=PTS-STARTPTS{label}"
            )
            labels += label
    audio = edit.clip.audio
    graph.append(
        f"{labels}concat=n={len(spans)}:v=1:a={int(audio)}[joined]"
        + ("[sound]" if audio else "")
    )
    scale = "pad=ceil(iw/2)*2:ceil(ih/2)*2"
    if RATIOS[edit.ratio]:
        w, h = RATIOS[edit.ratio]
        scale = f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    graph.append("[joined]" + scale + "[video]")
    script = target.with_suffix(".txt")
    script.write_text(";".join(graph))
    args = FF + [
        "-v",
        "error",
        "-i",
        str(edit.clip.path),
        "-/filter_complex",
        str(script),
        "-map",
        "[video]",
    ]
    if audio:
        args += ["-map", "[sound]", "-c:a", "aac", "-b:a", "160k"]
    total = sum(b - a for a, b in spans)
    run(
        args
        + [
            "-c:v",
            "libx264",
            "-crf",
            str(edit.crf),
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-progress",
            "pipe:1",
            str(target),
        ],
        stop,
        lambda t: progress(min(90, int(90 * t / total))),
    )


def export(edit, folder, stop=None, progress=lambda n: None):
    stop = stop or Event()
    folder = Path(folder).resolve()
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        video = Path(tmp) / "render.mp4"
        encode(edit, ranges(edit, stop), video, stop, progress)
        rendered = probe(video)
        if edit.language:
            progress(92)
            captions(video, edit, stop, rendered.duration)
        files = [video] + (
            [video.with_suffix(s) for s in (".srt", ".vtt")] if edit.language else []
        )
        if stop.is_set():
            raise Cancelled()
        for number in range(1, 10001):
            stem = (
                edit.clip.path.stem + "-edited" + (f"-{number}" if number > 1 else "")
            )
            outputs = [folder / (stem + p.suffix) for p in files]
            if any(os.path.lexists(p) for p in outputs):
                continue
            for src, dst in zip(files, outputs):
                os.link(src, dst)
            return outputs
        raise FileExistsError("Choose another output folder")


def captions(video, edit, stop, duration):
    import shutil
    import sys

    cli = shutil.which("whisper-cli") or str(
        Path(sys.executable).with_name("whisper-cli")
    )
    if not edit.clip.audio:
        raise ValueError("Captions require audio")
    if not Path(edit.model).is_file():
        raise ValueError("Choose a multilingual whisper.cpp model")
    wave = video.with_suffix(".wav")
    run(
        FF
        + [
            "-v",
            "error",
            "-i",
            str(video),
            "-ar",
            "16000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(wave),
        ],
        stop,
    )
    args = [
        cli,
        "-m",
        edit.model,
        "-f",
        str(wave),
        "-l",
        edit.language,
        "-oj",
        "-of",
        str(video.with_suffix("")),
    ]
    if edit.language == "auto":
        args += ["--prompt", "नमस्ते, welcome back. आज हम video editing सीखेंगे।"]
    run(args, stop)
    transcript = json.loads(video.with_suffix(".json").read_text(encoding="utf8"))
    write_captions(video, transcript["transcription"], duration)


def timestamp(ms, separator):
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{ms:03}"


def write_captions(video, segments, duration):
    """Whisper may predict beyond the end of the last audio window."""
    import html

    srt = []
    vtt = ["WEBVTT"]
    for segment in segments:
        offsets = segment["offsets"]
        a = max(0, offsets["from"])
        b = min(int(duration * 1000), offsets["to"])
        text = " ".join(segment["text"].split())
        if b <= a or not text:
            continue
        srt.append(
            f"{len(srt) + 1}\n{timestamp(a, ',')} --> {timestamp(b, ',')}\n{text}"
        )
        vtt.append(
            f"{timestamp(a, '.')} --> {timestamp(b, '.')}\n{html.escape(text, quote=False)}"
        )
    if not srt:
        raise ValueError(
            "No speech detected. Try another language or turn captions off."
        )
    for suffix, lines in [(".srt", srt), (".vtt", vtt)]:
        video.with_suffix(suffix).write_text(
            "\n\n".join(lines) + "\n\n", encoding="utf8"
        )
