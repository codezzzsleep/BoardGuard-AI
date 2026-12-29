"""Read a user-selected active schematic session without opening or closing windows."""

import json
import subprocess
from pathlib import Path

from .netlist import InputError, parse


def capture(session: str, destination: Path, executable: str):
    if destination.suffix.lower() != '.enet' or destination.exists():
        raise InputError('输出必须是尚不存在的 .enet 文件')
    call = [executable, 'invoke', '--session', session, '--code-file',
            str(Path(__file__).with_suffix('.js').resolve()), '--timeout', '60000']
    proc = subprocess.run(call, timeout=75, capture_output=True, check=False)
    if proc.returncode:
        raise InputError(f'EDA CLI 退出码 {proc.returncode}，请检查 doctor 和原理图会话')
    reply = json.loads(proc.stdout.decode('utf-8-sig'))
    if not isinstance(reply, dict) or reply.get('ok') is not True:
        raise InputError('EDA 调用未成功，请核对会话及版本')
    value = reply.get('value')
    if not isinstance(value, dict) or not isinstance(value.get('enet'), str):
        raise InputError('EDA 未返回预期的网表内容')
    raw = value['enet'].encode('utf-8')
    board = parse(raw)
    with destination.open('xb') as out:
        out.write(raw)
    return board.summary()
