"""Build BoardGuard's original teaching sheet and ENET controls. No production PCB."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "examples" / "s3"


def component(ref, model, *pins):
    return {
        "props": {"Designator": ref, "Manufacturer Part": model, "Unique ID": ref},
        "pinInfoMap": {
            i: {"number": i, "name": label, "net": net, "props": {"Pin Number": i}}
            for i, label, net in pins
        },
    }


def example():
    c = {}

    def add(ref, *args):
        c[ref] = component(ref, *args)

    add(
        "U1",
        "ESP32-S3-WROOM-1-N16R8",
        ("1", "GND", "GND"),
        ("2", "3V3", "3V3"),
        ("3", "EN", "ENABLE"),
        ("13", "IO19", "USB_N"),
        ("14", "IO20", "USB_P"),
        ("16", "IO46", "GND"),
        ("27", "IO0", "BOOT"),
        ("36", "RXD0", "U_RX"),
        ("37", "TXD0", "U_TX"),
    )
    add("SW1", "NO pushbutton", ("1", "A", "BOOT"), ("2", "B", "GND"))
    add("SW2", "NO pushbutton", ("1", "A", "ENABLE"), ("2", "B", "GND"))
    add("TP1", "service pad", ("1", "TP", "BOOT"))
    add(
        "J1",
        "USB-C data example",
        ("A1", "GND", "GND"),
        ("A6", "D+", "USB_P"),
        ("B6", "D+", "USB_P"),
        ("A7", "D-", "USB_N"),
        ("B7", "D-", "USB_N"),
    )
    add(
        "J2",
        "UART header",
        ("1", "GND", "GND"),
        ("2", "BOARD_TX", "U_TX"),
        ("3", "BOARD_RX", "U_RX"),
    )
    for ref, signal in (("R1", "BOOT"), ("R2", "ENABLE")):
        add(ref, "10k", ("1", "1", signal), ("2", "2", "3V3"))
        c[ref]["props"]["Value"] = "10kΩ"
    return {
        "version": "2.0.0",
        "components": c,
        "designRule": {"trackPhysics": {}},
        "differentialPair": {},
        "netClass": {},
        "equalLengthNetGroup": {},
    }


def save(file, obj):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def render(project, root=ROOT):
    board, schematic, sheet = [f"a0d00000000000{i:02x}" for i in (1, 2, 3)]
    version = "1798512000000"
    description = {
        "name": "S3-Service",
        "format": "folder",
        "profile": {
            "boards": {board: {"uuid": board, "title": "Board1", "zIndex": 1}},
            "schematics": {
                schematic: {
                    "uuid": schematic,
                    "name": "Main",
                    "board": board,
                    "source": "",
                    "version": version,
                    "updateTime": int(version),
                }
            },
            "sheets": {
                sheet: {
                    "uuid": sheet,
                    "title": "P1",
                    "schematic_uuid": schematic,
                    "zIndex": 1,
                    "source": "",
                    "version": version,
                    "updateTime": int(version),
                }
            },
            "pcbs": {},
            "panels": {},
        },
    }
    save(root / "S3-Service.eprj3", description)
    out = []

    def record(kind, uid, **data):
        if kind in ("RECT", "LINE"):
            data.update(
                strokeColor=None, strokeStyle=None, fillColor=None, fillStyle=None, strokeWidth=None
            )
        elif kind == "ATTR":
            data.update(
                fontFamily=None,
                italic=None,
                fillColor=None,
                underline=None,
                fontWeight=None,
                color=None,
            )
        elif kind == "PIN":
            data.update(color=None)
        header = {"type": kind, "ticket": len(out) + 1}
        if uid:
            header["id"] = uid
        out.append(
            "||".join(
                json.dumps(v, ensure_ascii=False, separators=(",", ":")) for v in (header, data)
            )
            + "|"
        )

    def doc(kind, uid):
        record(
            "DOCHEAD",
            None,
            docType=kind,
            uuid=uid,
            version=version,
            client="b000000000000001",
            updateTime=int(version),
            editVersion="4.1.140",
        )

    def attr(parent, key, value, part="", x=None, y=None):
        record(
            "ATTR",
            f"e{len(out)}",
            parentId=parent,
            key=key,
            value=value,
            partId=part,
            x=x,
            y=y,
            rotation=0,
            groupId="",
            keyVisible=False,
            valueVisible=x is not None,
            align="LEFT_BOTTOM",
            yAxisDirection="up",
            zIndex=len(out),
            locked=False,
            fontSize=10,
        )

    elements = []
    grid = [
        (140, 620),
        (470, 620),
        (750, 620),
        (750, 445),
        (140, 300),
        (470, 300),
        (470, 445),
        (750, 300),
    ]
    for n, ((ref, c), (cx, cy)) in enumerate(zip(project["components"].items(), grid), 1):
        sym = f"aa{n:014x}"
        device = f"bb{n:014x}"
        part = ref + ".1"
        doc("SYMBOL", sym)
        record(
            "META",
            "META",
            title=ref,
            docType=2,
            tags=[],
            source="",
            description="BoardGuard teaching symbol",
        )
        record("CANVAS", "CANVAS", originX=0, originY=0, yAxisDirection="up")
        height = 20 * len(c["pinInfoMap"])
        record("PART", part, BBOX=[-50, -height, 50, 0], title=part)
        record(
            "RECT",
            f"box{n}",
            partId=part,
            dotX1=-50,
            dotY1=0,
            dotX2=50,
            dotY2=-height,
            radiusX=0,
            radiusY=0,
            rotation=0,
            groupId="",
            zIndex=1,
            yAxisDirection="up",
            locked=False,
        )
        for i, (num, pin) in enumerate(c["pinInfoMap"].items()):
            y = -10 - 20 * i
            ident = f"p{n}n{i}"
            record(
                "PIN",
                ident,
                partId=part,
                groupId="",
                locked=False,
                zIndex=i + 2,
                display=True,
                x=60,
                y=y,
                length=10,
                rotation=180,
                pinShape="NONE",
                yAxisDirection="up",
            )
            attr(ident, "Pin Name", pin["name"], part, 0, y)
            attr(ident, "Pin Number", num, part, 48, y)
            attr(ident, "Pin Type", "Undefined", part)
        doc("DEVICE", device)
        record(
            "META",
            "META",
            title=c["props"]["Manufacturer Part"],
            tags=[],
            source="",
            images=[],
            attributes={**c["props"], "Symbol": sym, "Add into BOM": "yes"},
        )
        elements.append((n, cx, cy, part, sym, device, c))
    doc("SCH_PAGE", sheet)
    record("META", "META", title="P1", schematic=schematic, source="", zIndex=1)
    record("CANVAS", "CANVAS", originX=0, originY=0, yAxisDirection="up")
    for n, cx, cy, part, sym, device, c in elements:
        comp = f"cc{n:014x}"
        record(
            "COMPONENT",
            comp,
            partId=part,
            x=cx,
            y=cy,
            rotation=0,
            isMirror=False,
            zIndex=len(out),
            attrs={"Devices": "[]", "Footprints": "[]"},
            yAxisDirection="up",
        )
        attr(comp, "Symbol", sym)
        attr(comp, "Device", device)
        for k, v in c["props"].items():
            shown = k == "Designator"
            attr(comp, k, v, x=cx - 50 if shown else None, y=cy + 5 if shown else None)
        for i, pin in enumerate(c["pinInfoMap"].values()):
            wire = f"wire{n}n{i}"
            y = cy - 10 - 20 * i
            record("WIRE", wire, groupId="", locked=False, zIndex=len(out))
            record(
                "LINE",
                "line" + wire,
                lineGroup=wire,
                startX=cx + 60,
                startY=y,
                endX=cx + 95,
                endY=y,
                zIndex=len(out),
                yAxisDirection="up",
            )
            attr(wire, "NET", pin["net"], x=cx + 95, y=y)
    file = root / "sch" / "Main" / "P1.esch2"
    file.parent.mkdir(exist_ok=True, parents=True)
    file.write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    good = example()
    render(good)
    save(ROOT / "repaired.enet", good)
    for case, net in [("fault", "3V3"), ("unknown", "AUX46")]:
        changed = example()
        changed["components"]["U1"]["pinInfoMap"]["16"]["net"] = net
        save(ROOT / (case + ".enet"), changed)
    swapped = example()
    for num, pin in swapped["components"]["J1"]["pinInfoMap"].items():
        if num in ("B6", "B7"):
            pin["net"] = "USB_P" if num == "B7" else "USB_N"
    save(ROOT / "regression.enet", swapped)
    render(swapped, ROOT.parent / "usb-repair")
    (ROOT / "bom.csv").write_text(
        "Designator,Manufacturer Part\n"
        + "".join(
            f"{ref},{c['props']['Manufacturer Part']}\n" for ref, c in good["components"].items()
        ),
        encoding="utf-8",
    )
    for name, button, fixture in [
        ("factory", False, True),
        ("field", False, False),
        ("missing", None, False),
        ("service", True, True),
    ]:
        save(
            ROOT / (name + ".json"),
            {"access": {"SW1": button, "TP1": fixture, "SW2": True, "J1": True, "J2": True}},
        )
