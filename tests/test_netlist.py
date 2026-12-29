import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from boardguard.capture import capture
from boardguard.netlist import InputError, load_bom, parse


def tiny():
    return {'version': '2.0.0', 'components': {'p': {'props': {'Designator': 'U1'},
            'pinInfoMap': {'A2': {'name': 'GPIO0', 'net': '', 'number': 'A2'}}}}}


class NetlistTests(unittest.TestCase):
    def test_alphanumeric_and_disconnected(self):
        board = parse(json.dumps(tiny()).encode('utf-8-sig'))
        self.assertEqual(board.parts['U1'].pin('GPIO0').number, 'A2')
        self.assertEqual(board.summary()['unconnected_pins'], 1)
        self.assertEqual(board.summary()['nets'], 0)

    def test_reject_duplicate_and_malformed(self):
        data = tiny()
        data['components']['q'] = data['components']['p']
        for item in [data, {'version': '2.0.0', 'components': {}}, [], {'version': '1'}]:
            with self.assertRaises(InputError):
                parse(json.dumps(item).encode())
        with self.assertRaises(InputError):
            parse(b'{"components": {}, "components": {}}')
        data = tiny()
        data['components']['p']['pinInfoMap']['A2']['number'] = '2'
        with self.assertRaises(InputError):
            parse(json.dumps(data).encode())

    def test_grouped_bom(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bom.csv'
            path.write_text('位号,封装\n"R1, R2",R0603\n', encoding='utf-8-sig')
            self.assertEqual(set(load_bom(path).rows), {'R1', 'R2'})
            path.write_text('位号,封装\nR1,R0603\nR1,R0402\n', encoding='utf-8')
            with self.assertRaises(InputError):
                load_bom(path)

    @patch('boardguard.capture.subprocess.run')
    def test_capture_accepts_only_valid_success_without_overwrite(self, run):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'demo.enet'
            for reply in [{'ok': False}, {'ok': True, 'value': {}},
                          {'ok': True, 'value': {'enet': '{}'}}]:
                run.return_value = subprocess.CompletedProcess([], 0, json.dumps(reply).encode())
                with self.assertRaises(InputError):
                    capture('selected', dest, 'lceda-pro')
                self.assertFalse(dest.exists())
            good = {'ok': True, 'value': {'enet': json.dumps(tiny())}}
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(good).encode())
            self.assertEqual(capture('selected', dest, 'lceda-pro')['components'], 1)
            self.assertEqual(run.call_args.args[0][:4], ['lceda-pro', 'invoke', '--session', 'selected'])
            with self.assertRaises(InputError):
                capture('selected', dest, 'lceda-pro')
