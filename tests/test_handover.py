"""Exercise the handover commands in a project with relative media paths."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "handover.py"


class HandoverTest(unittest.TestCase):
    def test_approval_and_revision_scope(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            def call(*args):
                return subprocess.run([sys.executable, str(TOOL), *args], cwd=folder,
                                      capture_output=True, text=True)
            movie = folder / "approved.mp4"
            movie.write_bytes(b"approved")
            base = {"out": movie.name, "shots": [{"src": "clip.mp4", "dur": 5}],
                    "cards": [{"anim": "words"}]}
            (folder / "project.json").write_text(json.dumps(base))
            save = ("save", "project.json", "record.json", "--approval", "OK",
                    "--brief", "Change the caption style", "--allow", "/cards/0/anim")
            self.assertEqual(call(*save).returncode, 0)
            self.assertNotEqual(call(*save).returncode, 0)
            candidate = folder / "revision.json"
            check = ("check", "record.json", candidate.name)
            base["cards"][0]["anim"] = "cinematic"
            candidate.write_text(json.dumps(base))
            self.assertIn("unused output", call(*check).stderr)
            base["out"] = "review.mp4"
            candidate.write_text(json.dumps(base))
            self.assertEqual(call(*check).returncode, 0)
            base["shots"][0]["dur"] = 4
            candidate.write_text(json.dumps(base))
            self.assertIn("/shots/0/dur", call(*check).stderr)
            movie.write_bytes(b"different")
            self.assertNotEqual(call("show", "record.json").returncode, 0)


if __name__ == "__main__":
    unittest.main()
