"""One set of audit results for the terminal and an offline, standalone HTML file."""

import json
from pathlib import Path

LABELS = {"candidate": "静态候选", "unknown": "待核实", "risk": "发现风险"}
CHANGES = {
    "added": "新增",
    "retained": "保留",
    "resolved": "消失",
    "unverified": "无法核实",
    "confirmed": "补证确认",
}


def summary_text(item):
    s = item["summary"]
    lines = [
        f"BoardGuard · {item['source']} · {item['scope']} · {LABELS[item['status']]}",
        f"{item['target']} {item['model']} · {s['components']} 个器件 / {s['pins']} 脚 / {s['nets']} 网",
    ]
    if "agent" in item:
        a = item["agent"]
        lines.append(f"本地模型 {a['model']} · 原选 {a['raw_scope']} · 执行 {a['scope']}")
    for c in item["checks"]:
        evidence = "  ".join(
            f"{e['ref']}.{e['pin']} → " + ("缺脚" if e["net"] is None else e["net"] or "空网")
            for e in c["evidence"][:12]
        )
        lines.append(f"[{LABELS[c['status']]}] {c['title']} · {c['detail']}")
        if evidence:
            lines.append("  " + evidence)
        if c["status"] != "candidate" or c["id"] == "s3.manual":
            lines.append("  建议 · " + c["advice"])
    if item["route"] and item["route"]["cuts"]:
        lines.append(
            "失去下列任一组入口将阻断手动流程 · "
            + " 或 ".join(" + ".join(group) for group in item["route"]["cuts"])
        )
    for q in ordered_questions(item):
        lines.append(f"追问 · {q['text']}  ({q['field']})")
    if "diff" in item:
        lines.append(
            "改版复查 · "
            + ("未见遗留或新增风险" if item["diff"]["clean"] else "仍有风险或未验证项")
        )
        for row in item["diff"]["changes"]:
            lines.append(f"  {CHANGES[row['kind']]} · {row['title']}")
    lines.extend(item["notes"])
    lines.append("仅供静态筛查，未实测电平、固件或烧录。记录 " + item["input_id"])
    return "\n".join(lines)


def ordered_questions(item):
    first = item.get("agent", {}).get("first_question")
    return sorted(item["questions"], key=lambda q: q["field"] != first)


def render(cases):
    if not cases:
        raise ValueError("至少需要一个审查结果")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    data = json.dumps(cases, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return template.replace("<!--BOARDGUARD_DATA-->", data)
