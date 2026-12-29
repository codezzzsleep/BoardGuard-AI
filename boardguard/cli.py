"""Local review commands. All reports are created exclusively, never overwritten."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

from . import repair
from .agent import LocalPlanner, plan, prioritize
from .capture import capture
from .netlist import InputError, content, load_bom, unique_fields
from .project import open_project
from .report import ordered_questions, render, summary_text
from .review import compare, inspect


def read_json(path):
    return json.loads(content(path, ".json").decode("utf-8-sig"), object_pairs_hook=unique_fields)


def arguments():
    parser = argparse.ArgumentParser(
        prog="boardguard", description="嘉立创 EDA · ESP32-S3 静态审查"
    )
    commands = parser.add_subparsers(dest="action", required=True)
    repair.add_commands(commands)
    cap = commands.add_parser("capture", help="从指定、已打开的原理图会话只读导出 ENET")
    cap.add_argument("--session", required=True)
    cap.add_argument("--executable", default="lceda-pro")
    cap.add_argument("destination", type=Path)
    for command, title in (
        ("review", "单次审查"),
        ("compare", "按相同工况读取两个版本"),
        ("ask", "让本地模型选择专项"),
        ("verify", "重算并检查旧 JSON 记录"),
    ):
        p = commands.add_parser(command, help=title)
        if command == "compare":
            p.add_argument("before", type=Path)
            p.add_argument("--before-bom", type=Path, help="未指定则沿用 --bom")
        p.add_argument("project", type=Path, help=".enet 或 .eprj3")
        p.add_argument("--bom", type=Path)
        p.add_argument("--context", type=Path, help="工况 JSON")
        if command == "ask":
            p.add_argument("question")
            p.add_argument("--model", type=Path, required=True, help="本地 ChatML GGUF 文件")
        else:
            p.add_argument(
                "--scope", choices=["boot", "service", "usb", "uart", "both"], default="both"
            )
        if command == "verify":
            p.add_argument("record", type=Path)
        else:
            p.add_argument("--html", type=Path, help="新建离线交互报告")
            p.add_argument(
                "--scenario",
                type=Path,
                action="append",
                default=[],
                help="HTML 内附加工况，可多次指定",
            )
            p.add_argument("--json", action="store_true", help="将主工况的 JSON 发到标准输出")
            p.add_argument(
                "--interactive", action="store_true", help="逐项声明未知条件，并重新计算"
            )
    return parser


def resolve_questions(project, report, bom):
    """Answers are explicit assumptions for this review only. Never edit source files."""
    ctx = report["context"]
    access = dict(ctx["access"])
    ctx = {**ctx, "access": access}
    for q in ordered_questions(report):
        print(q["text"] + " [y/n/回车保留未知] ", file=sys.stderr, end="", flush=True)
        reply = sys.stdin.readline().strip().lower()
        if not reply:
            continue
        if reply not in ("y", "n", "是", "否"):
            raise InputError("只接受 y、n、是、否或回车")
        value = reply in ("y", "是")
        if q["field"] == "io46_low":
            ctx["io46_low"] = value
        else:
            access[q["field"].removeprefix("access.")] = value
    return inspect(project, ctx, report["scope"], bom)


def verify(old, current):
    if not isinstance(old, dict):
        raise InputError("请提供单次审查导出的 JSON")
    different = [
        key
        for key, value in current.items()
        if key not in old
        or json.dumps(old[key], sort_keys=True) != json.dumps(value, sort_keys=True)
    ]
    extra = sorted(set(old) - set(current) - {"agent"})
    different.extend(extra)
    return {
        "consistent": not different,
        "different": different,
        "verified_scope": "review_only",
        "input_id": current["input_id"],
        "status": current["status"],
        "hardware_verified": False,
    }


def run(args):
    if getattr(args, "repair",False):
        print(json.dumps(repair.run_command(args,read_json),ensure_ascii=False,indent=2))
        return 0
    if args.action == "capture":
        print(
            json.dumps(capture(args.session, args.destination, args.executable), ensure_ascii=False)
        )
        return 0
    if getattr(args, "scenario", None) and not args.html:
        raise InputError("--scenario 需与 --html 一起使用")
    ctx = read_json(args.context) if args.context else {}
    project = open_project(args.project)
    bom = load_bom(args.bom) if args.bom else None
    task = None
    if args.action == "ask":
        planner = LocalPlanner(args.model)
        task = plan(planner, args.question)
        scope = task["scope"]
        if scope == "unsupported":
            raise InputError("模型判为超出 S3 启动与维护范围，未执行审查。可用 review 指定专项。")
    else:
        scope = args.scope
    report = inspect(project, ctx, scope, bom)
    if args.action == "verify":
        result = verify(read_json(args.record), report)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["consistent"] else 3
    if task:
        prioritize(planner, task, report)
        report["agent"] = task
    if args.interactive and report["questions"]:
        report = resolve_questions(project, report, bom)
        if task:
            report["agent"] = task
    if args.action == "compare":
        prior = open_project(args.before)
        prior_bom = load_bom(args.before_bom) if args.before_bom else bom

        def attach(item):
            previous = inspect(prior, item["context"], scope, prior_bom)
            item["diff"] = compare(previous, item)
            item["previous"] = previous

        attach(report)
    if args.html:
        cases = [{"label": args.context.stem if args.context else "当前工况", "report": report}]
        for file in args.scenario:
            item = inspect(project, read_json(file), scope, bom)
            if args.action == "compare":
                attach(item)
            cases.append({"label": file.stem, "report": item})
        page = render(cases)
        with args.html.open("x", encoding="utf-8") as fp:
            fp.write(page)
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else summary_text(report))
    return 0


def main():
    try:
        return run(arguments().parse_args())
    except (
        OSError,
        ValueError,
        csv.Error,
        subprocess.TimeoutExpired,
        RuntimeError,
        OverflowError,
    ) as exc:
        print(f"BoardGuard · {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
