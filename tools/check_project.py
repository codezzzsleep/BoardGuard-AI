"""Read local originals only. Compare the sheet, exported ENET and PCB net assignments."""

import argparse
import json
from pathlib import Path

from boardguard.netlist import load
from boardguard.project import open_project
from boardguard.review import inspect


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("export", type=Path)
    args = parser.parse_args()
    src = open_project(args.project)
    export = load(args.export)

    def get(board):
        return {
            (ref, p.number): (p.name, p.net) for ref, part in board.parts.items() for p in part.pins
        }

    x, y = get(src.board), get(export)
    diff = sum(x.get(k) != y.get(k) for k in x.keys() | y.keys())
    report = inspect(
        src,
        {
            "uart": {"J3": {"tx": "3", "rx": "4", "gnd": "2"}},
            "access": {"SW2": True, "SW3": True, "J1": True, "J3": True},
        },
    )
    pcb = report["summary"].get("pcb")
    result = {
        "sources": report["sources"],
        "export": export.summary(),
        "project": report["summary"],
        "different_pin_names_or_nets": diff,
        "context_assumptions": report["context"],
        "review": {c["id"]: c["status"] for c in report["checks"]},
        "questions": report["questions"],
        "hardware_verified": False,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return (
        0 if not diff and pcb and not any(pcb[k] for k in ("missing", "different", "extra")) else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
