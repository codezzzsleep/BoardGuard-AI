"""Read a single JLCEDA Pro folder sheet. No editor, no writes, no guessed pin order."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

from .netlist import Board, InputError, Part, Pin, load, unique_fields


@dataclass
class Project:
    board: Board
    source: str
    sheet: str = ""
    pads: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    pcb_hash: str = ""
    notes: list[str] = field(default_factory=list)


def _safe_file(root, path):
    if not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
        raise InputError(f"工程文件路径无效：{path.name}")
    if path.stat().st_size > 64 * 1024 * 1024:
        raise InputError(f"{path.name} 超出单文件 64 MiB 上限")
    return path.read_bytes()


def _documents(raw, wanted):
    """Keep the last record per object within a document, including tombstones."""
    result = {}
    active = None
    for line_no, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            header, body = line.split("||", 1)
            meta = json.loads(header, object_pairs_hook=unique_fields)
            kind = meta["type"]
            if kind == "DOCHEAD":
                record = json.loads(body.removesuffix("|"), object_pairs_hook=unique_fields)
                doc = record["docType"]
                active = None
                if doc in wanted:
                    key = (doc, record["uuid"])
                    if record.get("deleted"):
                        result.pop(key, None)
                    else:
                        active = result.setdefault(key, {})
            elif active is not None:
                obj = meta["id"]
                record = body.removesuffix("|")
                if record:
                    payload = json.loads(record, object_pairs_hook=unique_fields)
                    if not isinstance(payload, dict):
                        raise InputError("工程对象内容无效")
                    active[obj] = (kind, payload)
                else:
                    active.pop(obj, None)
        except (TypeError, KeyError, ValueError) as e:
            raise InputError(f"工程记录第 {line_no} 行解析失败：{e}") from e
    return result


def _attributes(objects):
    attrs = defaultdict(dict)
    for kind, data in objects.values():
        if kind == "ATTR":
            attrs[data["parentId"]][data["key"]] = data.get("value")
    return attrs


def _coordinate(x, y):
    if not all(type(v) in (float, int) and math.isfinite(v) for v in (x, y)):
        raise InputError("不支持的图元坐标")
    return (x, y)


def _pin_location(part, pin):
    if (
        part.get("yAxisDirection", "up") != "up"
        or pin.get("yAxisDirection", "up") != "up"
        or part.get("isMirror")
        or part.get("rotation", 0) not in (0, 90, 180, 270)
    ):
        raise InputError("请用 ENET 导出镜像、非正交或非向上坐标系的符号")
    x, y = _coordinate(pin["x"], pin["y"])
    for _ in range(int(part.get("rotation", 0) // 90)):
        x, y = -y, x
    return _coordinate(part["x"] + x, part["y"] + y)


def _connections(page, attrs, terminals, flags, *, editable=None):
    """Join endpoints and T's, not unmarked crossings. A net label names the wire."""
    links = {}
    labels = defaultdict(set)
    spans = []
    wires = []

    def root(p):
        links.setdefault(p, p)
        while p != links[p]:
            links[p] = links[links[p]]
            p = links[p]
        return p

    def join(a, b):
        links[root(b)] = root(a)

    for point in terminals:
        root(point)
    for p, label in flags:
        root(p)
        labels[p].add(label)
    for typ, d in page.values():
        if typ != "LINE" or not d.get("lineGroup"):
            continue
        group = d["lineGroup"]
        if group not in page or page[group][0] != "WIRE":
            raise InputError("导线缺少有效的 WIRE 记录")
        a = _coordinate(d["startX"], d["startY"])
        b = _coordinate(d["endX"], d["endY"])
        if a[0] != b[0] and a[1] != b[1]:
            raise InputError("请为含斜线的图页导出 ENET")
        join(a, b)
        spans.append((a, b))
        wires.append((group,d))
        label = attrs[group].get("NET")
        if label:
            if not isinstance(label, str):
                raise InputError("网名需为文本")
            labels[a].add(label)
    if len(spans) * len(links) > 12_000_000:
        raise InputError("图页过大，请改用 ENET")
    for a, b in spans:
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        for p in links:
            if x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                join(a, p)
    names = defaultdict(set)
    for p, values in labels.items():
        names[root(p)].update(values)
    groups = defaultdict(list)
    for p, endpoints in terminals.items():
        groups[root(p)].extend(endpoints)
    if editable is not None:
        # Only a single pin with one isolated, unlocked wire and one explicit
        # label can be edited. Do not detach power flags, T junctions or buses.
        segments = defaultdict(list)
        labels_by_wire = defaultdict(list)
        group_uses = defaultdict(int)
        for (a,b),(wire,line) in zip(spans,wires):
            segments[root(a)].append((a,b,wire,line))
            group_uses[wire]+=1
        for ident,(kind,d) in page.items():
            if kind=="ATTR" and d.get("key")=="NET":
                labels_by_wire[d["parentId"]].append((ident,d))
        power={root(p) for p,_ in flags}
        for key,nodes in groups.items():
            if len(nodes)!=1 or key in power or len(segments[key])!=1:
                continue
            a,b,wire,line=segments[key][0]
            if (group_uses[wire]!=1 or len(labels_by_wire[wire])!=1 or a==b
                    or not (a in terminals or b in terminals)):
                continue
            ident,label=labels_by_wire[wire][0]
            if not label.get("value") or any(obj.get("locked") or obj.get("groupId")
                                  for obj in (page[wire][1],line,label)):
                continue
            editable[nodes[0]]=ident
    result = {}
    for key, nodes in groups.items():
        labels_here = names[key]
        if len(labels_here) > 1:
            raise InputError("同一导线有冲突网名：" + " / ".join(sorted(labels_here)))
        name = next(iter(labels_here), "")
        if not name and len(nodes) > 1:
            name = "@" + ",".join(sorted(f"{r}.{i}" for r, i in nodes))
        for node in nodes:
            result[node] = name
    return result


def _sheet(raw, uid, schematic, *, editable=None):
    docs = _documents(raw, {"SCH_PAGE", "DEVICE", "SYMBOL"})
    if ("SCH_PAGE", uid) not in docs:
        raise InputError("图页与工程索引 UUID 不匹配")
    page = docs["SCH_PAGE", uid]
    if page.get("META", (None, {}))[1].get("schematic") != schematic:
        raise InputError("图页上层原理图引用与工程索引不一致")
    unknown = {typ for typ, _ in page.values()} - {
        "META",
        "CANVAS",
        "ATTR",
        "COMPONENT",
        "LINE",
        "WIRE",
        "RECT",
        "TEXT",
    }
    if unknown:
        raise InputError("此图页含未支持的图元，请导出 ENET：" + ", ".join(sorted(unknown)))
    attrs = _attributes(page)
    parts, pins = {}, {}
    terminals, flags = defaultdict(list), []
    for item, (kind, c) in page.items():
        if kind != "COMPONENT":
            continue
        local = attrs[item]
        symbol = docs.get(("SYMBOL", local.get("Symbol")))
        if not symbol:
            raise InputError(f"缺少内嵌符号 {item}，请导出 ENET")
        symtype = symbol["META"][1].get("docType")
        if symtype == 20:
            continue  # drawing frame
        pinattrs = _attributes(symbol)
        device = docs.get(("DEVICE", local.get("Device")), {})
        details = device.get("META", (None, {}))[1]
        properties = dict(details.get("attributes", {}))
        properties.update({k: v for k, v in local.items() if v is not None})
        for key in ("Value", "Manufacturer Part", "DeviceName", "Footprint"):
            if not isinstance(properties.get(key, ""), str):
                raise InputError(f"{item} 器件属性 {key} 无效")
        ref = (local.get("Designator") or "").strip()
        if symtype == 18:
            if not properties.get("Name") or not isinstance(properties["Name"], str):
                raise InputError("电源端口未命名")
        else:
            if not ref or ref in parts:
                raise InputError(f"位号缺失或重复：{ref or item}，多单元件请导出 ENET")
            parts[ref] = (item, properties)
            pins[ref] = {}
        for pin_id, (typ, pin) in symbol.items():
            if typ != "PIN" or pin.get("partId") != c.get("partId"):
                continue
            point = _pin_location(c, pin)
            if symtype == 18:
                flags.append((point, properties["Name"]))
                continue
            info = pinattrs[pin_id]
            number = info.get("Pin Number")
            if (
                not isinstance(number, str)
                or not number
                or number in pins[ref]
                or not isinstance(info.get("Pin Name") or "", str)
            ):
                raise InputError(f"{ref} 符号脚号缺失或重复")
            pins[ref][number] = info.get("Pin Name") or ""
            terminals[point].append((ref, number))
    if not parts or not all(pins.values()):
        raise InputError("存在无法解析的器件或空符号，请导出 ENET")
    nets = _connections(page, attrs, terminals, flags, editable=editable)
    if editable is not None:
        for node in list(editable):
            symbol=page[parts[node[0]][0]][1]
            if symbol.get("locked") or symbol.get("groupId"):
                del editable[node]
    return {
        ref: Part(
            item, ref, props, tuple(Pin(n, name, nets[ref, n]) for n, name in pins[ref].items())
        )
        for ref, (item, props) in parts.items()
    }


def _pcb(raw, uid):
    objects = _documents(raw, {"PCB"}).get(("PCB", uid))
    if not objects:
        raise InputError("PCB 与工程索引不匹配")
    attrs = _attributes(objects)
    pads = defaultdict(set)
    for id_, (kind, d) in objects.items():
        if kind != "PAD_NET":
            continue
        _, comp, number, *_ = json.loads(id_)
        ref = attrs[comp].get("Designator")
        if ref and comp in objects:
            net = d.get("padNet") or ""
            if not isinstance(net, str):
                raise InputError("PCB 焊盘网名需为文本")
            pads[ref, str(number)].add(net)
    return dict(pads)


def open_project(path: Path) -> Project:
    if path.suffix.lower() == ".enet":
        return Project(load(path), path.name)
    if path.suffix.lower() != ".eprj3":
        raise InputError("请选择 .eprj3 文件夹工程的索引文件或 .enet 网表")
    directory = path.parent
    try:
        index = _safe_file(directory, path)
        data = json.loads(index.decode("utf-8-sig"), object_pairs_hook=unique_fields)
        profile = data["profile"]
        if len(profile["sheets"]) != 1:
            raise InputError("本版只读单图页工程，多页工程请从专业版导出 ENET")
        uid, page = next(iter(profile["sheets"].items()))
        name = profile["schematics"][page["schematic_uuid"]]["name"]
        sheet = directory / "sch" / name / (page["title"] + ".esch2")
        content = _safe_file(directory, sheet)
        parts = _sheet(content, uid, page["schematic_uuid"])
        board = Board(parts, sha256(index + b"\0" + content).hexdigest(), "eprj3/folder")
        result = Project(board, path.name, name + "/" + page["title"])
        pcbs = profile.get("pcbs", {})
        if len(pcbs) == 1:
            pid, pcb = next(iter(pcbs.items()))
            file = directory / "pcb" / (pcb["title"] + ".epcb2")
            if (
                file.is_file()
                and pcb.get("board")
                and pcb.get("board") == profile["schematics"][page["schematic_uuid"]].get("board")
            ):
                payload = _safe_file(directory, file)
                result.pads = _pcb(payload, pid)
                result.pcb_hash = sha256(payload).hexdigest()
        if not result.pads:
            result.notes.append("未获得同一板的 PCB 焊盘分网，未核实 PCB 一致性")
        return result
    except InputError:
        raise
    except (ValueError, TypeError, IndexError, AttributeError, KeyError) as exc:
        raise InputError(f"工程记录不受支持：{exc}。可从桌面端导出 ENET") from exc
