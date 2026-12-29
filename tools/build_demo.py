"""Re-read teaching circuits and all conditions to generate a self-contained demo."""

import json
import sys
from pathlib import Path

from boardguard.netlist import load_bom
from boardguard.project import open_project
from boardguard.report import render
from boardguard.review import compare, inspect

ROOT = Path(__file__).resolve().parents[1] / "examples" / "s3"


def scenarios():
    project = open_project(ROOT / "S3-Service.eprj3")
    bom = load_bom(ROOT / "bom.csv")
    cases = []
    for label, name in [
        ("工厂夹具", "factory"),
        ("装壳现场", "field"),
        ("信息不足", "missing"),
        ("恢复入口", "service"),
    ]:
        ctx = json.loads((ROOT / (name + ".json")).read_text(encoding="utf-8"))
        cases.append({"label": label, "report": inspect(project, ctx, bom=bom)})
    ctx = cases[-1]["report"]["context"]
    before = inspect(open_project(ROOT / "fault.enet"), ctx, bom=bom)
    for label, name in [("改版复验", "repaired"), ("引入新错", "regression")]:
        item = inspect(open_project(ROOT / (name + ".enet")), ctx, bom=bom)
        item.update(diff=compare(before, item), previous=before)
        cases.append({"label": label, "report": item})
    return cases


if __name__ == "__main__":
    with Path(sys.argv[1]).open("x", encoding="utf-8") as f:
        f.write(render(scenarios()))
