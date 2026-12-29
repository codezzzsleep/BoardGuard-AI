"""ESP32-S3 WROOM-1 static review. Never infer mechanical access from a netlist."""

from __future__ import annotations

import itertools
import json
import re
from hashlib import sha256

from .netlist import Bom, InputError
from .project import Project

OK, RISK, UNKNOWN = "candidate", "risk", "unknown"
RULESET = "esp32s3-manual/1"
REFERENCES = {
    "design": ["本次导入的工程与清单", ""],
    "straps": [
        "乐鑫 WROOM-1 / 1U · 引脚与启动表 4-3",
        "https://documentation.espressif.com/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf#page=14",
    ],
    "reset": [
        "乐鑫硬件指南 · 上电、复位与绑带采样",
        "https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html",
    ],
    "usb": [
        "ESP-IDF · USB 引脚重配置后的手动下载",
        "https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/usb-serial-jtag-console.html#usb-pin-reconfiguration",
    ],
    "uart": [
        "乐鑫硬件指南 · 下载接口",
        "https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/download-guidelines.html",
    ],
}
QUESTIONS = {
    "access": "在这次操作中，能否按到 {name}，或接入对应的工具？",
    "io46_low": "释放 EN 时，GPIO46 是否可靠保持低电平？请核实外接驱动或提供采样记录。",
}
MODEL = re.compile(r"ESP32-S3-WROOM-1U?-(?:H4|N(?:4|8|16)(?:R2|R8)?|N16R16VA)$", re.IGNORECASE)
PIN_NAMES = {
    "1": {"GND"},
    "2": {"3V3", "VCC"},
    "3": {"EN", "CHIP_PU"},
    "13": {"IO19", "GPIO19"},
    "14": {"IO20", "GPIO20"},
    "16": {"IO46", "GPIO46"},
    "27": {"IO0", "GPIO0"},
    "36": {"RXD0", "U0RXD", "GPIO44", "IO44"},
    "37": {"TXD0", "U0TXD", "GPIO43", "IO43"},
}


def combine(states):
    states = list(states)
    return RISK if RISK in states else (UNKNOWN if not states or UNKNOWN in states else OK)


def any_route(states):
    states = list(states)
    return OK if OK in states else (UNKNOWN if not states or UNKNOWN in states else RISK)


def context_for(context):
    if not isinstance(context, dict) or set(context) - {"access", "io46_low", "uart", "module"}:
        raise InputError("工况仅接受 access、io46_low、uart 和 module")
    access = context.get("access", {})
    if not isinstance(access, dict) or not all(isinstance(k, str) and k for k in access):
        raise InputError("access 需按位号填写")
    for v in [*access.values(), context.get("io46_low")]:
        if v is not None and type(v) is not bool:
            raise InputError("可达性和采样声明仅接受 true / false / null")
    if not isinstance(context.get("module", ""), str):
        raise InputError("module 需填写目标模组位号")
    uart = context.get("uart", {})
    if not isinstance(uart, dict):
        raise InputError("uart 应为位号到 TX/RX/GND 脚号的映射")
    for ref, m in uart.items():
        if (
            not isinstance(ref, str)
            or not isinstance(m, dict)
            or set(m) != {"tx", "rx", "gnd"}
            or not all(isinstance(v, str) and v for v in m.values())
            or len(set(m.values())) != 3
        ):
            raise InputError("uart 每个接口须指定板端 tx、rx、gnd 的三个不同脚号字符串")
    return {
        "access": dict(access),
        "io46_low": context.get("io46_low"),
        "uart": uart,
        "module": context.get("module", ""),
    }


def access_state(value):
    return UNKNOWN if value is None else (OK if value else RISK)


def route_summary(boot, reset, ports, fixed, access):
    """Alternatives inside each group, simultaneous requirements between groups."""
    groups = [boot, reset, ports]

    def assess(known):
        def usable(group):
            return any_route(
                combine([state, access_state(known.get(ref))]) for ref, state in group.items()
            )

        return combine([fixed, *map(usable, groups)])

    verdict = assess(access)
    critical, restore, questions = [], [], []

    cuts = []
    if verdict == OK:
        # Losing all usable alternatives in just one group is sufficient.
        for group in groups:
            lost = sorted(r for r in group if access.get(r) and group[r] != RISK)
            if lost and assess({**access, **dict.fromkeys(lost, False)}) == RISK:
                cuts.append(lost)
                if len(lost) == 1:
                    critical.extend(lost)
    elif verdict == RISK and fixed == OK:
        # At most one contact is needed per group. Bound the suggestion list.
        choices = []
        for group in groups:
            viable = [r for r, s in group.items() if s == OK]
            if any(access.get(r) for r in viable):
                continue
            choices.append(sorted(r for r in viable if access.get(r) is False))
        for option in itertools.islice(itertools.product(*choices), 6):
            if assess({**access, **dict.fromkeys(option, True)}) == OK:
                restore.append(list(option))
    if verdict == UNKNOWN:
        for group in groups:
            if any(access.get(r) and s == OK for r, s in group.items()):
                continue
            questions.extend(
                ref for ref, state in group.items() if access.get(ref) is None and state == OK
            )
    experiments = []
    trials = [(lost, False) for lost in cuts] + [(group, True) for group in restore]
    trials.extend(([r], v) for r in questions[:6] for v in (True, False))
    if verdict == OK:
        trials.extend(
            ([r], False)
            for group in groups
            for r in group
            if access.get(r) and r not in critical and group[r] == OK
        )
    for refs, value in trials[:24]:
        changed = {**access, **dict.fromkeys(refs, value)}
        experiments.append({"refs": refs, "access": value, "status": assess(changed)})
    return {
        "status": verdict,
        "critical": critical,
        "cuts": cuts,
        "restore": restore,
        "fixed": fixed,
        "ask": questions,
        "experiments": experiments,
        "groups": [
            {
                "role": role,
                "contacts": [
                    {"ref": r, "connection": s, "access": access.get(r)}
                    for r, s in sorted(group.items())
                ],
            }
            for role, group in zip(("BOOT", "EN", "DATA"), groups)
        ],
    }


def inspect(project: Project, context=None, scope="both", bom: Bom | None = None):
    if scope not in {"boot", "service", "both", "usb", "uart"}:
        raise InputError("未知专项")
    ctx = context_for(context if context is not None else {})
    access = ctx["access"]
    parts = project.board.parts
    target = [
        p
        for p in parts.values()
        if MODEL.fullmatch(p.model) and (not ctx["module"] or p.ref == ctx["module"])
    ]
    if len(target) != 1:
        raise InputError("须有唯一受支持的 ESP32-S3-WROOM-1/1U 模组，多个模组请指定 module")
    chip = target[0]
    if chip.ref in ctx["uart"]:
        raise InputError("模组自身不能作为外部 UART 接口")
    pins = {r: {p.number: p for p in item.pins} for r, item in parts.items()}
    notes = list(project.notes)
    checks = []
    questions = []

    def evidence(ref, number):
        p = pins.get(ref, {}).get(number)
        node = {
            "ref": ref,
            "pin": number,
            "name": p.name if p else None,
            "net": p.net if p else None,
        }
        if project.pcb_hash:
            node["pcb"] = sorted(project.pads.get((ref, number), ()))
        return node

    def popup(code, title, state, detail, advice, items, source="straps"):
        ev = [evidence(*p) for p in dict.fromkeys(items)]
        checks.append(
            {
                "id": code,
                "title": title,
                "status": state,
                "detail": detail,
                "advice": advice,
                "evidence": ev,
                "source": source,
            }
        )

    def module(n):
        return chip.ref, n

    def net(n):
        p = pins[chip.ref].get(n)
        if p and p.name.upper() in PIN_NAMES[n]:
            return p.net
        return None

    def join(ref, n, target):
        p = pins.get(ref, {}).get(n)
        if p is None or net(target) is None:
            return UNKNOWN
        if not p.net or not net(target):
            return RISK
        return OK if p.net == net(target) else RISK

    ground, supply = net("1"), net("2")
    rails = OK if ground and supply and ground != supply else UNKNOWN
    if ground and ground == supply:
        rails = RISK
    popup(
        "s3.power",
        "模组电源与地",
        rails,
        {
            OK: "电源与地分属不同网络。未测实际电压。",
            RISK: "电源脚与地脚同网。",
            UNKNOWN: "缺少电源或地脚的有效分网证据。",
        }[rails],
        "确认 3.3 V 供电范围、地回路和上电波形。",
        [module("1"), module("2")],
        "reset",
    )

    def pull(signal, rail):
        if not signal or not rail or signal == rail:
            return []
        return [
            ref
            for ref, p in pins.items()
            if re.fullmatch(r"R\d+[A-Z]?", ref, re.IGNORECASE)
            and len(p) == 2
            and {i.net for i in p.values()} == {signal, rail}
        ]

    def pull_info(n):
        signal = net(n)
        up, down = pull(signal, supply), pull(signal, ground)
        ev = [module(n)] + [(r, i) for r in up + down for i in pins[r]]
        if not signal or rails != OK:
            return UNKNOWN, "缺少网络、引脚名或电源依据", ev
        if signal == ground:
            return RISK, "直接接地", ev
        if signal == supply:
            return OK, "直接接电源", ev
        if down and up:
            return UNKNOWN, "上下拉同时存在，需核实分压和贴装", ev
        if down:
            return RISK, "存在下拉 " + ", ".join(down), ev
        if up:
            values = [parts[r].props.get("Value") or parts[r].model for r in up]
            known = all(
                re.fullmatch(r"10(?:\.0+)?[kK](?:Ω|ohm)?|10000(?:Ω|ohm)?", v, re.IGNORECASE)
                for v in values
            )
            return (
                (OK if known else UNKNOWN),
                "上拉 " + ", ".join(f"{r} ({v or '阻值未知'})" for r, v in zip(up, values)),
                ev,
            )
        return UNKNOWN, "未找到明确的外部偏置", ev

    en, en_detail, en_ev = pull_info("3")
    bias, bias_detail, boot_ev = pull_info("27")
    if net("3") and net("3") == net("27"):
        en = RISK
        en_detail = "EN 与 GPIO0 同网，无法按本流程独立操作"
    popup(
        "s3.en",
        "EN 上电条件",
        en,
        en_detail,
        "确认 EN 不悬空，并核对电源稳定与复位释放顺序。",
        en_ev,
        "reset",
    )
    if scope in ("boot", "both"):
        start = combine([rails, en, bias])
        popup(
            "s3.spi",
            "正常启动 · SPI",
            start,
            "GPIO0 " + bias_detail + "。SPI 要求复位采样为高，GPIO46 不限。",
            "检查 BOOT 松开时 GPIO0 电平与启动日志。此项不保证应用可正常运行。",
            boot_ev + [module("3")],
        )
    route = None
    if scope != "boot":
        s46 = net("16")
        high = pull(s46, supply)
        if s46 and s46 == net("3"):
            notes.append("GPIO46 与 EN 同网，需单独核实复位释放瞬间的采样。")
        low = ctx["io46_low"]
        if s46 and rails == OK and s46 in (ground, supply):
            if low is not None and low != (s46 == ground):
                raise InputError("GPIO46 采样声明与直连网络冲突，请先核对工程和测量条件")
            low = s46 == ground
        if s46 is None:
            low = None
            notes.append("模组 16 脚缺失或名称不匹配，采样声明不能替代引脚定义。")
        strap = RISK if low is False or (high and low is None) else (OK if low else UNKNOWN)
        if strap == UNKNOWN and s46 is not None:
            questions.append({"field": "io46_low", "text": QUESTIONS["io46_low"]})
        detail = (
            (
                "采样声明为非低电平，可能阻断联合下载"
                if ctx["io46_low"] is False
                else "接高或上拉，可能阻断联合下载"
            )
            if strap == RISK
            else ("直连地" if s46 and s46 == ground else "按输入条件在采样时为低")
            if strap == OK
            else "没有充分的低电平依据。未接或未命名不等于实测为低。"
        )
        correction = (
            f"先核对 {chip.ref}.16 在复位期间的功能，解除固定接高的约束，保留正常使用所需的驱动。"
            if strap == RISK and s46 and s46 == supply
            else ""
        )
        popup(
            "s3.strap46",
            "联合下载 · GPIO46",
            strap,
            detail,
            correction
            + "联合下载要求 GPIO0 和 GPIO46 同为低。核实外部驱动、贴装及复位采样，勿直接短接信号。",
            [module("16"), module("27")] + [(r, i) for r in high for i in pins[r]],
        )
        groups = []
        for name, num in (("BOOT", "27"), ("EN", "3")):
            contacts = {}
            ev = [module(num)]
            signal = net(num)
            if signal and signal not in (ground, supply):
                for ref, pmap in pins.items():
                    nets = {p.net for p in pmap.values()}
                    if signal not in nets:
                        continue
                    if (
                        re.fullmatch(r"(?:SW|KEY|S)\d+[A-Z]?", ref, re.IGNORECASE)
                        and nets == {signal, ground}
                        or re.fullmatch(r"TP\d+[A-Z]?", ref, re.IGNORECASE)
                        and len(pmap) == 1
                    ):
                        contacts[ref] = OK
                        ev.extend((ref, n) for n in pmap)
            groups.append(contacts)
            state = any_route(access_state(access.get(r)) for r in contacts)
            if signal and (signal == supply or (num == "3" and signal == ground)):
                state = RISK
            popup(
                f"s3.{name.lower()}_access",
                f"{name} 操作入口",
                state,
                "、".join(
                    r + " " + {True: "可达", False: "不可达", None: "待确认"}[access.get(r)]
                    for r in contacts
                )
                or "未识别到本流程支持的独立按键或工装接点。",
                f"核对 {name} 按键是否能操作，测试点是否有合适的夹具。",
                ev,
                "usb",
            )
        boot, reset = groups
        ports = {}
        if set(ctx["uart"]) & (set(boot) | set(reset)):
            raise InputError("BOOT 或 EN 操作入口不能同时声明为 UART 接口")
        for ref, pmap in sorted(pins.items()):
            if not re.match(r"^(?:J|CN|USB|P)\d", ref, re.IGNORECASE) and ref not in ctx["uart"]:
                continue
            labels = {v.name.upper(): k for k, v in pmap.items() if v.name}
            usbkeys = {"A6": "14", "B6": "14", "A7": "13", "B7": "13"}
            if set(usbkeys).intersection(pmap) and (
                "USB" in parts[ref].model.upper()
                or "TYPE-C" in parts[ref].model.upper()
                or set(usbkeys) <= set(pmap)
            ):
                mapping = usbkeys
                label = "USB D+ / D−"
                source = "usb"
            elif ref in ctx["uart"] or {"BOARD_TX", "BOARD_RX"} <= set(labels):
                uart = ctx["uart"].get(ref)
                mapping = (
                    {uart["tx"]: "37", uart["rx"]: "36", uart["gnd"]: "1"}
                    if uart
                    else {labels["BOARD_TX"]: "37", labels["BOARD_RX"]: "36"}
                )
                label = "UART0"
                source = "uart"
            else:
                continue
            if scope in ("usb", "uart") and source != scope:
                continue
            gnd_pins = [k for k, p in pmap.items() if p.name.upper() in ("GND", "GROUND")]
            if "1" not in mapping.values():
                mapping.update(dict.fromkeys(gnd_pins, "1"))
            values = [join(ref, k, n) for k, n in mapping.items()]
            signals = [net(n) for n in set(mapping.values()) if n != "1"]
            if any(v and v in (supply, ground, net("27"), net("3")) for v in signals) or (
                len(signals) == 2 and signals[0] and signals[0] == signals[1]
            ):
                values.append(RISK)
            if "1" not in mapping.values():
                values.append(UNKNOWN)
            # Series components may legitimately separate connector and module net names.
            for i, (k, n) in enumerate(mapping.items()):
                if (
                    values[i] == RISK
                    and k in pmap
                    and pmap[k].net
                    and n != "1"
                    and pmap[k].net not in signals + [supply, ground, net("3"), net("27")]
                ):
                    values[i] = UNKNOWN
            ports[ref] = combine(values)
            swaps = [
                (pin, num)
                for idx, (pin, num) in enumerate(mapping.items())
                if values[idx] == RISK
                and num != "1"
                and pin in pmap
                and pmap[pin].net
                and pmap[pin].net in signals
                and net(num)
            ]
            if swaps:
                advice = (
                    "请核对方向后修正数据线。"
                    + "。".join(
                        f"{ref}.{pin} 目前接 {pmap[pin].net}，应对应 {chip.ref}.{num} 的 {net(num)}"
                        for pin, num in swaps
                    )
                    + "。重新导出两版网表，复查所有数据脚。"
                )
            else:
                advice = (
                    "对照连接器视向、串联元件和实际走线，确认后复查。未检验电源、CC 与信号质量。"
                )
            popup(
                "s3.port." + ref,
                f"{ref} · {label}",
                ports[ref],
                {
                    OK: "直接连接的脚号与数据线一致。",
                    RISK: "数据对错接、空网或信号与电源/控制线冲突。",
                    UNKNOWN: "缺少脚号、参考地或直接连接证据，可能存在串联元件。",
                }[ports[ref]],
                advice,
                [(ref, k) for k in mapping] + [module(n) for n in mapping.values()],
                source,
            )
        if not ports:
            notes.append("未识别直连数据接口。非标准排针需提供板端 UART 脚号。")
        fixed = combine([strap, en, rails, bias])
        if supply and supply in (net("27"), net("3")):
            fixed = RISK
        route = route_summary(boot, reset, ports, fixed, access)
        for r in route["ask"]:
            questions.append({"field": "access." + r, "text": QUESTIONS["access"].format(name=r)})
        proposals = [" + ".join(c) for c in route["restore"]]
        if proposals:
            suggestion = "恢复 " + " 或 ".join(proposals) + " 的可达性，再测复位和通信。"
        elif strap == RISK:
            suggestion = "优先查 GPIO46 的上拉、驱动和采样。只更换下载口不能解决此条件。"
        elif route["critical"]:
            suggestion = (
                "分别失去 "
                + " 或 ".join(route["critical"])
                + " 都会切断全部候选。考虑保留独立维护入口。"
            )
        else:
            suggestion = "补齐未核实的条件或修复接线，重测 EN、GPIO0、GPIO46 和下载日志。"
        popup(
            "s3.manual",
            "手动维护 · 完整路径",
            route["status"],
            {
                OK: "至少有一条路径满足本次静态检查的必要条件。",
                RISK: "已发现会阻断约定手动流程的条件。",
                UNKNOWN: "现有证据无法确认手动维护路径。",
            }[route["status"]],
            suggestion,
            [module(n) for n in ("3", "27", "16", "13", "14", "36", "37")],
            "usb",
        )
        unused = (
            set(access) - set(boot) - set(reset) - set(ports)
            if scope not in ("usb", "uart")
            else set(access) - set(parts)
        )
        if unused:
            notes.append("工况含未匹配的入口：" + "、".join(sorted(unused)))

    summary = project.board.summary()
    if project.pcb_hash:
        expected = {(r, p.number): p.net for r, item in parts.items() for p in item.pins}
        missing = sorted(set(expected) - set(project.pads))
        extra = sorted(set(project.pads) - set(expected))
        mismatches = sorted(
            k for k, v in expected.items() if k in project.pads and project.pads[k] != {v}
        )
        summary["pcb"] = {
            "matched": len(expected) - len(missing) - len(mismatches),
            "missing": len(missing),
            "extra": len(extra),
            "different": len(mismatches),
        }
        popup(
            "input.pcb",
            "原理图与 PCB 焊盘分网",
            RISK if mismatches else UNKNOWN if missing or extra else OK,
            f"{len(expected)} 个原理图引脚中，{len(mismatches)} 处分网不一致，{len(missing)} 处缺焊盘记录。另有 {len(extra)} 个额外焊盘。",
            "检查原理图与 PCB 的同步状态、网名和封装。分网相同也不能证明铜箔已导通。",
            mismatches + missing + extra,
            "design",
        )
    if bom:
        summary["bom_rows"] = len(bom.rows)
        for ref, part in sorted(parts.items()):
            row = bom.rows.get(ref, {})
            model = row.get("Manufacturer Part", "")
            required = part.props.get("Manufacturer Part", "")
            fields = [("料号", required, model)]
            for key, label in (("Footprint", "封装"), ("Value", "值")):
                if key in row:
                    fields.append((label, part.props.get(key, ""), row[key]))
            status = combine(
                UNKNOWN if not a or not b else OK if a == b else RISK for _, a, b in fields
            )
            detail = "。".join(
                f"{key} · 工程 {a or '未给出'} / 清单 {b or '未给出'}" for key, a, b in fields
            )
            popup(
                "input.bom." + ref,
                ref + " · BOM 核对",
                status,
                detail if row else "清单中未找到该位号。",
                "检查料号、属性值和封装原文及替代关系。文本差异需要人工确认。",
                [(ref, k) for k in pins[ref]],
                "design",
            )
        for ref in sorted(set(bom.rows) - set(parts)):
            popup(
                "input.bom." + ref,
                ref + " · BOM 核对",
                UNKNOWN,
                "清单有此位号，工程中未找到。",
                "检查是否存在不同装配版本。",
                [],
                "design",
            )
    # An unused contact must not invalidate a redundant route. Individual port
    # faults remain visible even if a different path is electrically possible.
    main_checks = [
        c
        for c in checks
        if c["id"] in ("s3.spi", "s3.manual") or c["id"].startswith(("input.", "s3.port."))
    ]
    status = combine(c["status"] for c in main_checks)
    sources = {
        "board": project.board.digest,
        "pcb": project.pcb_hash or None,
        "bom": bom.digest if bom else None,
    }
    identity = {
        "ruleset": RULESET,
        "sources": sources,
        "context": ctx,
        "scope": scope,
        "target": chip.ref,
    }
    input_id = sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return dict(
        schema="boardguard.review/1",
        **identity,
        input_id=input_id,
        source=project.source,
        sheet=project.sheet,
        summary=summary,
        model=chip.model,
        checks=checks,
        route=route,
        questions=questions,
        notes=notes,
        status=status,
        references=REFERENCES,
        hardware_verified=False,
    )


def compare(before, after):
    """Compare two fresh reviews. Dropped evidence cannot clear an issue."""
    if any(before[k] != after[k] for k in ("target", "model", "ruleset", "scope", "context")):
        raise InputError("复查须使用同一目标位号、模组型号、规则版本、专项与工况")
    old, new = [{c["id"]: c for c in report["checks"]} for report in (before, after)]
    changes = []
    for code in sorted(set(old) | set(new)):
        a, b = old.get(code), new.get(code)
        s, t = (item and item["status"] for item in (a, b))
        if s == t == OK:
            continue
        if t == RISK:
            kind = "retained" if s == RISK else "added"
        elif s == RISK and t == OK:
            kind = "resolved"
        elif s == UNKNOWN and t == OK:
            kind = "confirmed"
        elif s is None and t == OK:
            continue
        else:
            kind = "unverified"
        changes.append(
            {"id": code, "title": (b or a)["title"], "kind": kind, "before": s, "after": t}
        )
    return {
        "before": before["input_id"],
        "after": after["input_id"],
        "changes": changes,
        "clean": after["status"] == OK
        and all(c["kind"] in ("resolved", "confirmed") for c in changes),
    }
