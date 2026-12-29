import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1] / "examples" / "s3"


def run(*args, answer="", code=0):
    proc = subprocess.run(
        [sys.executable, "-m", "boardguard", *args],
        input=answer,
        text=True,
        capture_output=True,
        check=False,
        timeout=10,
    )
    if proc.returncode != code:
        raise AssertionError(proc.stdout[:200] + proc.stderr)
    return proc


class Commands(unittest.TestCase):
    def test_json_and_recheck(self):
        project = ROOT / "S3-Service.eprj3"
        ctx = ROOT / "factory.json"
        env = ["--context", ctx, "--bom", ROOT / "bom.csv"]
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "old.json"
            dest.write_text(run("review", project, *env, "--json").stdout)
            self.assertTrue(json.loads(run("verify", project, dest, *env).stdout)["consistent"])
            new = run("verify", project, dest, "--context", ROOT / "field.json", code=3)
            self.assertFalse(json.loads(new.stdout)["consistent"])

    def test_interactive_recomputes_without_overwriting(self):
        file = ROOT / "missing.json"
        original = file.read_bytes()
        for value, expected in (("n", "risk"), ("y", "candidate"), ("", "unknown")):
            proc = run(
                "review",
                ROOT / "repaired.enet",
                "--context",
                file,
                "--json",
                "--interactive",
                answer=value + "\n",
            )
            self.assertIn("SW1", proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["status"], expected)
            self.assertEqual(file.read_bytes(), original)

    def test_report_multiple_profiles_and_no_overwrite(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "view.html"
            args = [
                "compare",
                ROOT / "fault.enet",
                ROOT / "regression.enet",
                "--html",
                dest,
                "--context",
                ROOT / "factory.json",
                "--scenario",
                ROOT / "field.json",
            ]
            self.assertIn("新增", run(*args).stdout)
            view = dest.read_text()
            self.assertIn('id="data"', view)
            self.assertNotIn("<!--BOARDGUARD_DATA-->", view)
            self.assertIn('"label":"field"', view)
            run(*args, code=2)
            self.assertEqual(view, dest.read_text())

    def test_no_fake_model_fallback(self):
        r = run("ask", ROOT / "repaired.enet", "能刷机吗", "--model", ROOT / "absent.gguf", code=2)
        self.assertIn("GGUF", r.stderr)
        self.assertFalse(r.stdout)

    def test_missing_input_is_not_a_pass(self):
        run("review", ROOT / "missing.enet", code=2)
