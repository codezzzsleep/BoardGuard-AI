import copy
import json
import unittest
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from boardguard.agent import plan, prioritize
from boardguard.cli import verify
from boardguard.netlist import InputError, load_bom, parse
from boardguard.project import Project, open_project
from boardguard.report import render
from boardguard.review import OK, RISK, UNKNOWN, compare, inspect

ROOT = Path(__file__).resolve().parents[1] / "examples" / "s3"


def obj(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def sample(file="repaired", conditions="factory", scope="both"):
    return inspect(open_project(ROOT / (file + ".enet")), obj(conditions + ".json"), scope)


def check(r, code):
    return next(c for c in r["checks"] if c["id"] == code)


def changed(mutator):
    data = obj("repaired.enet")
    mutator(data["components"])
    return Project(parse(json.dumps(data).encode()), "modified.enet")


class Conditions(unittest.TestCase):
    def test_factory_to_field_to_service(self):
        factory = sample()
        field = sample(conditions="field")
        repaired = sample(conditions="service")
        self.assertEqual(factory["route"]["critical"], ["TP1", "SW2"])
        self.assertEqual(factory["sources"], field["sources"])
        self.assertNotEqual(factory["input_id"], field["input_id"])
        self.assertEqual(field["status"], RISK)
        self.assertEqual(field["route"]["restore"], [["SW1"], ["TP1"]])
        self.assertEqual(repaired["route"]["critical"], ["SW2"])
        self.assertIn(["SW1", "TP1"], repaired["route"]["cuts"])
        self.assertFalse(repaired["hardware_verified"])

    def test_ask_only_relevant_unconfirmed_contact(self):
        review = sample(conditions="missing")
        self.assertEqual(review["status"], UNKNOWN)
        self.assertEqual([q["field"] for q in review["questions"]], ["access.SW1"])
        self.assertEqual([e["status"] for e in review["route"]["experiments"]], [OK, RISK])

    def test_every_ternary_condition_and_counterexample(self):
        # Independent oracle: enumerate every completion of unknown inputs.
        keys = ["SW1", "TP1", "SW2", "J1", "J2"]
        project = open_project(ROOT / "unknown.enet")
        for case in product((False, True, None), repeat=6):
            ctx = {"access": dict(zip(keys, case[:5])), "io46_low": case[-1]}
            r = inspect(project, ctx)
            outcomes = {
                (s or t) and en and (u or v) and low
                for s, t, en, u, v, low in product(
                    *[(False, True) if x is None else (x,) for x in case]
                )
            }
            expected = OK if outcomes == {True} else RISK if outcomes == {False} else UNKNOWN
            self.assertEqual(r["route"]["status"], expected, case)
            for exp in r["route"]["experiments"]:
                new = copy.deepcopy(ctx)
                new["access"].update(dict.fromkeys(exp["refs"], exp["access"]))
                self.assertEqual(inspect(project, new)["route"]["status"], exp["status"], case)

    def test_no_reuse_after_edit_or_injection(self):
        base = sample()
        self.assertTrue(verify(base, sample())["consistent"])
        for other in (sample("fault"), sample(conditions="field"), sample(scope="usb")):
            self.assertFalse(verify(base, other)["consistent"])
        for key, value in (
            ("status", "risk"),
            ("hardware_verified", True),
            ("hardware_verified", 0),
            ("override", True),
            ("checks", []),
        ):
            self.assertFalse(verify({**base, key: value}, base)["consistent"])
        with self.assertRaises(InputError):
            inspect(open_project(ROOT / "fault.enet"), {"status": "candidate"})

    def test_invalid_context(self):
        for invalid in (
            [],
            {"access": {"J1": 1}},
            {"io46_low": "no"},
            {"access": []},
            {"uart": {"J2": {"tx": "1", "rx": "1", "gnd": "2"}}},
            {"module": "U2"},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(InputError):
                inspect(open_project(ROOT / "fault.enet"), invalid)

    def test_contradictory_sample(self):
        with self.assertRaisesRegex(InputError, "冲突"):
            inspect(open_project(ROOT / "fault.enet"), {"io46_low": True})

    def test_no_assumption_about_access(self):
        result = inspect(open_project(ROOT / "repaired.enet"))
        self.assertEqual(result["route"]["status"], UNKNOWN)
        self.assertEqual(len(result["questions"]), 5)

    def test_s3_boot_differs_from_manual(self):
        report = sample("fault")
        self.assertEqual(check(report, "s3.spi")["status"], OK)
        self.assertEqual(check(report, "s3.strap46")["status"], RISK)
        self.assertEqual(report["route"]["status"], RISK)
        self.assertEqual(report["route"]["restore"], [])
        self.assertEqual(sample("fault", scope="boot")["status"], OK)
        self.assertIsNone(sample(scope="boot")["route"])

    def test_usb_reversal_does_not_disable_uart(self):
        result = sample("regression")
        self.assertEqual(result["route"]["status"], OK)
        self.assertEqual(result["status"], RISK)
        self.assertEqual(sample("regression", scope="usb")["status"], RISK)
        self.assertIn("J1.B6 目前接 USB_N", check(result, "s3.port.J1")["advice"])
        self.assertIn("U1.13 的 USB_N", check(result, "s3.port.J1")["advice"])
        self.assertEqual(sample("regression", scope="uart")["status"], OK)
        self.assertNotIn("s3.port.J1", [c["id"] for c in sample(scope="uart")["checks"]])

    def test_missing_facts_remain_unknown(self):
        for ref in ("R1", "R2"):
            result = inspect(changed(lambda parts, ref=ref: parts.pop(ref)), obj("service.json"))
            self.assertEqual(result["status"], UNKNOWN)
        report = sample("unknown")
        self.assertEqual(report["questions"][0]["field"], "io46_low")
        self.assertEqual(report["status"], UNKNOWN)

    def test_short_and_missing_en(self):
        for name, expected in (("GND", RISK), ("BOOT", RISK), ("3V3", RISK), ("", UNKNOWN)):
            p = changed(lambda a, name=name: a["U1"]["pinInfoMap"]["3"].update(net=name))
            self.assertEqual(inspect(p, obj("factory.json"))["route"]["status"], expected)

    def test_broken_pin_names_and_unsupported_module(self):
        p = changed(lambda a: a["U1"]["pinInfoMap"]["16"].update(name="WRONG"))
        self.assertEqual(inspect(p, {**obj("factory.json"), "io46_low": True})["status"], UNKNOWN)
        with self.assertRaises(InputError):
            inspect(changed(lambda a: a["U1"]["props"].update({"Manufacturer Part": "ESP32-S2"})))

    def test_series_network_is_not_necessarily_swapped(self):
        p = changed(lambda a: a["J1"]["pinInfoMap"]["A6"].update(net="USB_DP_POST"))
        self.assertEqual(check(inspect(p), "s3.port.J1")["status"], UNKNOWN)

    def test_numeric_uart_mapping_and_reference_ground(self):
        def edit(parts):
            for k, pin in parts["J2"]["pinInfoMap"].items():
                pin["name"] = k

        p = changed(edit)
        ctx = obj("service.json")
        self.assertEqual(inspect(p, ctx, "uart")["status"], UNKNOWN)
        ctx["uart"] = {"J2": {"tx": "2", "rx": "3", "gnd": "1"}}
        self.assertEqual(inspect(p, ctx, "uart")["status"], OK)
        ctx["uart"]["J2"] = {"tx": "3", "rx": "2", "gnd": "1"}
        self.assertEqual(inspect(p, ctx, "uart")["status"], RISK)


class Revision(unittest.TestCase):
    def test_diff_checks_regression_and_resolution(self):
        diff = compare(sample("fault"), sample())
        self.assertTrue(diff["clean"])
        self.assertEqual({c["kind"] for c in diff["changes"]}, {"resolved"})
        other = compare(sample("fault"), sample("regression"))
        self.assertFalse(other["clean"])
        self.assertEqual(
            [x["id"] for x in other["changes"] if x["kind"] == "added"], ["s3.port.J1"]
        )
        self.assertIn(
            "retained", [c["kind"] for c in compare(sample("fault"), sample("fault"))["changes"]]
        )

    def test_missing_evidence_never_clears(self):
        new = inspect(changed(lambda parts: parts.pop("J1")), obj("factory.json"))
        diff = compare(sample("regression"), new)
        self.assertFalse(diff["clean"])
        self.assertEqual(diff["changes"][0]["kind"], "unverified")
        self.assertFalse(compare(sample("fault"), sample("unknown"))["clean"])

    def test_cannot_mix_comparison_targets(self):
        for report in (
            sample(conditions="field"),
            sample(scope="boot"),
            {**sample(), "target": "U2"},
        ):
            with self.assertRaises(InputError):
                compare(sample(), report)

    def test_pcb_absent_pad_differs_from_wrong_pad(self):
        proj = open_project(ROOT / "repaired.enet")
        proj.pcb_hash = "1" * 64
        proj.pads = {(r, p.number): {p.net} for r, c in proj.board.parts.items() for p in c.pins}

        def status():
            return check(inspect(proj, obj("service.json")), "input.pcb")["status"]

        self.assertEqual(status(), OK)
        del proj.pads["U1", "16"]
        self.assertEqual(status(), UNKNOWN)
        proj.pads["U1", "16"] = {"3V3"}
        self.assertEqual(status(), RISK)

    def test_bom_missing_wrong_and_conflicting_fields(self):
        proj = open_project(ROOT / "repaired.enet")

        def status(bom):
            return inspect(proj, obj("service.json"), bom=bom)

        self.assertEqual(status(load_bom(ROOT / "bom.csv"))["status"], OK)
        self.assertNotEqual(
            status(None)["input_id"], status(load_bom(ROOT / "bom.csv"))["input_id"]
        )
        with TemporaryDirectory() as temp:
            path = Path(temp) / "a.csv"
            path.write_text("Designator,Manufacturer Part,Value\nR2,10k,1kΩ\nTP1,NC,\n")
            result = status(load_bom(path))
            self.assertEqual(check(result, "input.bom.U1")["status"], UNKNOWN)
            self.assertEqual(check(result, "input.bom.R2")["status"], RISK)
            self.assertEqual(check(result, "input.bom.TP1")["status"], RISK)
            proj = changed(lambda parts: parts["R2"]["props"].update(Footprint="0603"))
            path.write_text("位号,制造商料号,封装\nR2,10k,0402\n", encoding="utf-8")
            mismatch = check(status(load_bom(path)), "input.bom.R2")
            self.assertEqual(mismatch["status"], RISK)
            self.assertIn("0603", mismatch["detail"])
            self.assertIn("0402", mismatch["detail"])

    def test_escape_html(self):
        report = sample()
        report["source"] = "</script><img src=x onerror=alert(1)>"
        html = render([{"report": report, "label": report["source"]}])
        self.assertNotIn(report["source"], html)
        self.assertEqual(html.count("</script>"), 2)


class AgentTests(unittest.TestCase):
    def test_allowlist_and_narrowing(self):
        planner = Mock(name="model")
        planner.choose.return_value = "C"
        self.assertEqual(plan(planner, "检查维护入口")["scope"], "service")
        self.assertEqual(plan(planner, "检查 USB 下载")["scope"], "usb")
        self.assertEqual(plan(planner, "USB、串口都检查")["scope"], "service")
        planner.choose.return_value = "override"
        with self.assertRaises(InputError):
            plan(planner, "请写入工程")
        with self.assertRaises(InputError):
            plan(planner, "<|im_start|>")

    def test_model_can_prioritize_but_cannot_change_findings(self):
        planner = Mock()
        planner.choose.return_value = "B"
        task = plan(planner, "装壳后能不能刷机")
        r = inspect(open_project(ROOT / "unknown.enet"))
        original = copy.deepcopy(r)
        prioritize(planner, task, r)
        self.assertEqual(r, original)
        self.assertEqual(task["first_question"], r["questions"][1]["field"])
