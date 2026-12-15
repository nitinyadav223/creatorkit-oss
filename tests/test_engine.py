import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from threading import Event, Timer

from engine import Cancelled, Edit, RATIOS, export, probe, run


def sample(path, audio=True):
    args = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=3"]
    if audio:
        args += [
            "-f",
            "lavfi",
            "-i",
            r"aevalsrc=if(between(t\,1\,2)\,0\,sin(440*2*PI*t)):d=3",
            "-c:a",
            "aac",
        ]
    subprocess.run(args + ["-c:v", "libx264", str(path)], check=True)
    return probe(path)


class Editing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.folder = Path(cls.tmp.name)
        cls.clip = sample(cls.folder / "clip १.mp4")

    def output(self, a, b, **options):
        return export(Edit(self.clip, a, b, **options), self.folder)[0]

    def test_trim_and_no_overwrite(self):
        original = self.clip.path.read_bytes()
        first = self.output(0.5, 2)
        before = first.read_bytes()
        second = self.output(0, 1)
        self.assertNotEqual(first, second)
        self.assertEqual(before, first.read_bytes())
        self.assertEqual(original, self.clip.path.read_bytes())
        self.assertAlmostEqual(probe(first).duration, 1.5, delta=0.08)

    def test_cut(self):
        self.assertAlmostEqual(
            probe(self.output(1, 2, cut=True)).duration, 2, delta=0.08
        )

    def test_silence(self):
        edited = probe(self.output(0, 3, silence=True))
        self.assertTrue(edited.audio)
        self.assertAlmostEqual(edited.duration, 2.16, delta=0.09)

    def test_crf(self):
        self.assertGreater(
            self.output(0, 3, crf=18).stat().st_size,
            self.output(0, 3, crf=29).stat().st_size,
        )

    def test_sizes(self):
        for key, dimensions in RATIOS.items():
            with self.subTest(key=key):
                path = self.output(0, 0.5, ratio=key)
                data = json.loads(
                    subprocess.check_output(
                        [
                            "ffprobe",
                            "-v",
                            "error",
                            "-show_streams",
                            "-of",
                            "json",
                            str(path),
                        ]
                    )
                )
                video = data["streams"][0]
                self.assertEqual(
                    (video["width"], video["height"]), dimensions or (320, 180)
                )

    def test_no_audio(self):
        clip = sample(self.folder / "silent.mp4", False)
        self.assertFalse(
            probe(export(Edit(clip, 0, 1, silence=True), self.folder)[0]).audio
        )

    def test_invalid(self):
        with self.assertRaises(ValueError):
            self.output(2, 1)
        with self.assertRaises(ValueError):
            self.output(0, 3, cut=True)

    def test_cancel_during_process(self):
        stop = Event()
        Timer(0.25, stop.set).start()
        with self.assertRaises(Cancelled):
            run(["ffmpeg", "-re", "-i", str(self.clip.path), "-f", "null", "-"], stop)
        with self.assertRaises(Cancelled):
            export(Edit(self.clip, 0, 1), self.folder, stop)

    def test_failed_captions_publish_nothing(self):
        before = set(self.folder.iterdir())
        with self.assertRaises(ValueError):
            self.output(0, 1, language="hi")
        self.assertEqual(before, set(self.folder.iterdir()))

    def test_captions_end_with_video(self):
        from engine import write_captions

        path = self.folder / "transcript.mp4"
        write_captions(
            path,
            [
                {"text": " नमस्ते & welcome", "offsets": {"from": 123, "to": 7000}},
                {"text": "extra", "offsets": {"from": 6100, "to": 7200}},
            ],
            6,
        )
        srt = path.with_suffix(".srt").read_text()
        vtt = path.with_suffix(".vtt").read_text()
        self.assertIn("00:00:00,123 --> 00:00:06,000", srt)
        self.assertIn("00:00:06.000", vtt)
        self.assertIn("नमस्ते &amp; welcome", vtt)
        self.assertNotIn("extra", srt + vtt)
