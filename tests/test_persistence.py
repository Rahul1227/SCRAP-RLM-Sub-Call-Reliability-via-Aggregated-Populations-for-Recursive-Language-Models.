import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.persistence import atomic_write_json


class PersistenceTests(unittest.TestCase):
    def test_checkpoint_survives_serialization_flush_and_replace_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.json"
            atomic_write_json(path, {"completed": 1})
            original = path.read_bytes()
            for target in ("src.persistence.os.fsync", "src.persistence.os.replace"):
                with self.subTest(target=target), patch(target, side_effect=OSError("disk failure")):
                    with self.assertRaises(OSError):
                        atomic_write_json(path, {"completed": 2})
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(list(Path(directory).iterdir()), [path])
            for bad in (object(), float("nan"), float("inf")):
                with self.assertRaises((ValueError, TypeError)):
                    atomic_write_json(path, {"invalid": bad})
                self.assertEqual(path.read_bytes(), original)
            atomic_write_json(path, {"completed": 2, "text": "é"})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["completed"], 2)

    def test_runner_and_suite_use_atomic_writer(self):
        from experiments import run_combined
        from src.multibench import write_json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(run_combined.config, "RESULTS_METRICS_DIR", str(root)):
                run_combined.write_metrics("combined", {"completed": 1}, timestamp="test")
                with patch("src.persistence.os.replace", side_effect=OSError("disk failure")):
                    with self.assertRaises(OSError):
                        run_combined.write_metrics("combined", {"completed": 2}, timestamp="test")
                self.assertEqual(json.loads((root / "combined_test.json").read_text())["completed"], 1)
            write_json(root / "manifest.json", {"status": "running"})
            with patch("src.persistence.os.replace", side_effect=OSError("disk failure")):
                with self.assertRaises(OSError):
                    write_json(root / "manifest.json", {"status": "complete"})
            self.assertEqual(json.loads((root / "manifest.json").read_text())["status"], "running")
