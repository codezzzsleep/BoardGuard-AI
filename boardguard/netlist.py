"""Read the documented EasyEDA Pro .enet 2.0.0 format. Never infer a pin by order."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from hashlib import sha256
from io import StringIO
from pathlib import Path


class InputError(ValueError):
    """The supplied data cannot support a reproducible review."""


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"JSON 重复字段 {key!r}，拒绝覆盖原值")
        result[key] = value
    return result


def content(path: Path, suffix: str) -> bytes:
    if path.suffix.lower() != suffix:
        if path.suffix.lower() == '.eprj3':
            raise InputError('请在专业版打开工程并导出嘉立创 .enet 网表，或使用 capture 读取已打开的原理图会话。')
        raise InputError(f'需要 {suffix} 文件')
    if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
        raise InputError(f'{path.name} 不存在、不是普通文件或超过 32 MiB')
    return path.read_bytes()


@dataclass(frozen=True)
class Pin:
    number: str
    name: str
    net: str


@dataclass(frozen=True)
class Part:
    uid: str
    ref: str
    props: dict[str, str]
    pins: tuple[Pin, ...]

    @property
    def model(self):
        return self.props.get('Manufacturer Part') or self.props.get('DeviceName', '')

    def pin(self, *names):
        found = [p for p in self.pins if p.name.upper() in names]
        return found[0] if len(found) == 1 else None


@dataclass(frozen=True)
class Board:
    parts: dict[str, Part]
    digest: str
    format: str = "enet/2.0.0"

    def summary(self):
        pins = [pin for c in self.parts.values() for pin in c.pins]
        return {'format': self.format, 'sha256': self.digest,
                'components': len(self.parts), 'pins': len(pins),
                'nets': len({p.net for p in pins if p.net}),
                'unconnected_pins': sum(not p.net for p in pins)}


def parse(raw: bytes) -> Board:
    data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or data.get('version') != '2.0.0':
        raise InputError('仅支持嘉立创 / EasyEDA Pro 2.0.0 格式的 .enet 网表')
    source = data.get('components')
    if not isinstance(source, dict) or not source:
        raise InputError('components 必须是非空的器件映射')
    parts = {}
    for uid, component in source.items():
        if not uid or not isinstance(component, dict):
            raise InputError('器件 ID 或内容无效')
        props = component.get('props')
        if not isinstance(props, dict) or not all(isinstance(v, str) for v in props.values()):
            raise InputError(f'{uid} 的 props 应为字符串属性表')
        ref = props.get('Designator', '').strip()
        if not ref or ref in parts:
            raise InputError(f'{uid} 缺少位号或位号重复 {ref!r}，多部件请先核实导出')
        mapping = component.get('pinInfoMap')
        if not isinstance(mapping, dict):
            raise InputError(f'{ref} 缺少 pinInfoMap')
        pins = []
        for key, item in mapping.items():
            if (not key or not isinstance(item, dict) or item.get('number') != key
                    or not all(isinstance(item.get(k), str) for k in ('net', 'name'))):
                raise InputError(f'{ref}.{key} 的引脚编号、名称或网络字段无效')
            pins.append(Pin(key, item['name'].strip(), item['net']))
        parts[ref] = Part(uid, ref, props, tuple(pins))
    return Board(parts, sha256(raw).hexdigest())


def load(path: Path) -> Board:
    return parse(content(path, '.enet'))


@dataclass(frozen=True)
class Bom:
    rows: dict[str, dict[str, str]]
    digest: str


def load_bom(path: Path) -> Bom:
    """Accept grouped designators. Ignore no fields silently when matching refs."""
    raw = content(path, '.csv')
    source = csv.DictReader(StringIO(raw.decode('utf-8-sig')), strict=True)
    aliases = {'位号': 'Designator', '制造商料号': 'Manufacturer Part',
               '器件型号': 'Manufacturer Part', '封装': 'Footprint', '值': 'Value'}
    fields = [aliases.get(k.strip(), k.strip()) for k in source.fieldnames or []]
    if 'Designator' not in fields or len(fields) != len(set(fields)):
        raise InputError('BOM 必须含唯一的 Designator 或位号列，表头不能重复')
    source.fieldnames = fields
    rows = {}
    for entry in source:
        if None in entry or None in entry.values():
            raise InputError(f'BOM 第 {source.line_num} 行列数不一致')
        refs = re.split(r'[,，;；、\s]+', entry['Designator'].strip())
        for ref in refs:
            if not ref or ref in rows:
                raise InputError(f'BOM 位号为空或重复 {ref!r}')
            rows[ref] = {k: v.strip() for k, v in entry.items()}
    if not rows:
        raise InputError('BOM 没有数据行')
    return Bom(rows, sha256(raw).hexdigest())
