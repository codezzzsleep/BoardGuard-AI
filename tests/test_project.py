import json
import unittest
from collections import defaultdict
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from boardguard.netlist import InputError
from boardguard.project import _connections, _documents, _pin_location, open_project

ROOT = Path(__file__).resolve().parents[1] / "examples" / "s3"


class ProjectTests(unittest.TestCase):
    def test_export_and_schematic_equivalence(self):
        index = open_project(ROOT / "S3-Service.eprj3")
        export = open_project(ROOT / "repaired.enet")

        def matrix(board):
            return {
                (ref, p.number): (p.name, p.net, part.model)
                for ref, part in board.parts.items()
                for p in part.pins
            }

        self.assertEqual(matrix(index.board), matrix(export.board))
        self.assertEqual(len(matrix(index.board)), 26)
        self.assertEqual(index.board.summary()["format"], "eprj3/folder")
        self.assertEqual(index.sheet, "Main/P1")

    def test_bad_schematic_link_and_missing_symbol(self):
        for old, new in (
            ('"schematic":"a0d0000000000002"', '"schematic":"wrong"'),
            ('"type":"PIN"', '"type":"UNSUPPORTED"'),
            ('"type":"WIRE"', '"type":"BUS"'),
        ):
            with self.subTest(old=old), TemporaryDirectory() as work:
                project = copytree(ROOT, Path(work) / "s3")
                sheet = project / "sch/Main/P1.esch2"
                text = sheet.read_text()
                self.assertIn(old, text)
                sheet.write_text(text.replace(old, new))
                with self.assertRaises(InputError):
                    open_project(project / "S3-Service.eprj3")

    def test_path_escape_and_multi_sheet(self):
        with TemporaryDirectory() as work:
            project = copytree(ROOT, Path(work) / "s3")
            index = project / "S3-Service.eprj3"
            raw = json.loads(index.read_text())
            page = project / "sch/Main/P1.esch2"
            external = page.rename(Path(work) / "external.esch2")
            try:
                page.symlink_to(external)
            except OSError:
                self.skipTest("symlinks unavailable")
            with self.assertRaisesRegex(InputError, "路径无效"):
                open_project(index)
            raw["profile"]["sheets"]["extra"] = {}
            index.write_text(json.dumps(raw))
            with self.assertRaisesRegex(InputError, "单图页"):
                open_project(index)

    def test_last_value_and_deletion(self):
        data = b'{"type":"DOCHEAD"}||{"docType":"PCB","uuid":"p"}|\n{"type":"X","id":"a"}||{"x":1}|\n{"type":"X","id":"a"}||{"x":2}|\n'
        self.assertEqual(_documents(data, {"PCB"})["PCB", "p"]["a"][1]["x"], 2)
        data += b'{"type":"X","id":"a"}|||\n'
        self.assertNotIn("a", _documents(data, {"PCB"})["PCB", "p"])

    def test_orthogonal_pin_rotation(self):
        for angle, expected in [(0, (4, 6)), (90, (-1, 5)), (180, (0, 0)), (270, (5, 1))]:
            self.assertEqual(
                _pin_location({"x": 2, "y": 3, "rotation": angle}, {"x": 2, "y": 3}), expected
            )
        with self.assertRaises(InputError):
            _pin_location({"isMirror": True}, {})

    def test_t_junction_and_unmarked_crossing(self):
        page = {}
        attrs = defaultdict(dict)

        def wire(name, x, y, x2, y2):
            page[name] = ("WIRE", {})
            page[name + "l"] = (
                "LINE",
                {"lineGroup": name, "startX": x, "startY": y, "endX": x2, "endY": y2},
            )

        wire("a", 0, 0, 10, 0)
        wire("b", 3, -3, 3, 3)
        wire("c", 7, -3, 7, 0)
        terms = {(0, 0): [("A", "1")], (3, 3): [("B", "1")], (7, -3): [("C", "1")]}
        attrs["a"]["NET"] = "top"
        attrs["b"]["NET"] = "other"
        result = _connections(page, attrs, terms, [])
        self.assertEqual(result, {("A", "1"): "top", ("B", "1"): "other", ("C", "1"): "top"})
        attrs["c"]["NET"] = "third"
        with self.assertRaisesRegex(InputError, "冲突网名"):
            _connections(page, attrs, terms, [])
        wire("d", 0, 0, 2, 2)
        with self.assertRaisesRegex(InputError, "斜线"):
            _connections(page, attrs, terms, [])
