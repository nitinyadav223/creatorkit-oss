import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import QApplication, Studio, Batch, QFileDialog, STYLE
from engine import Edit, probe
from tests.test_engine import sample


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.first = sample(self.folder / "first.mp4")
        self.second = sample(self.folder / "second.mp4", False)

    def test_import_and_selection(self):
        window = Studio()
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()
        self.assertTrue(window.isVisible())
        window.load([self.first.path, self.second.path, self.first.path])
        self.assertEqual(window.list.count(), 2)
        self.assertTrue(window.render.isEnabled())
        window.seek("start", 0.4)
        window.seek("end", 1.8)
        window.list.setCurrentRow(1)
        self.assertEqual(window.start.value(), 0)
        window.list.setCurrentRow(0)
        self.assertEqual(window.start.value(), 0.4)
        self.assertEqual(window.end.value(), 1.8)
        with patch.object(QFileDialog, "getExistingDirectory", return_value=""):
            window.begin()
        self.assertIsNone(window.job)
        window.discard()
        window.discard()
        self.assertFalse(window.render.isEnabled())

    def test_batch(self):
        batch = Batch([Edit(c, 0, 1) for c in (self.first, self.second)], self.folder)
        batch.start()
        self.assertTrue(batch.wait(30000))
        self.assertEqual(batch.errors, [])
        self.assertEqual(batch.done, 2)
        self.assertFalse(probe(self.folder / "second-edited.mp4").audio)
