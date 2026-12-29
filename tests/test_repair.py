"""Exercise the copy/confirm/recheck/restore workflow against real sheet records."""
import json
from pathlib import Path
import shutil
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from boardguard.netlist import InputError
from boardguard.project import open_project
from boardguard.repair import (
    apply_copy, canonical, digest, propose, restore_copy, snapshot, verify_bundle,
)
from boardguard.review import inspect
from tools.build_example import example, render
from tests.test_cli import run

ROOT = Path(__file__).resolve().parents[1]
CONTEXT = json.loads((ROOT / 'examples/s3/service.json').read_text())


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source'
        shutil.copytree(ROOT / 'examples/usb-repair', self.source)
        self.project = self.source / 'S3-Service.eprj3'
        self.bundle = self.root / 'repair'

    def proposal(self, context=None):
        return propose(self.project, 'J1', CONTEXT if context is None else context)

    def apply(self, native=False):
        p = self.proposal()
        result = apply_copy(self.project, 'J1', CONTEXT, p.approval, self.bundle, native)
        return p, result

    def mutate(self, folder, ident, **values):
        file = folder / 'sch/Main/P1.esch2'
        lines = file.read_text().splitlines(keepends=True)
        for i, line in enumerate(lines):
            head, body = line.split('||', 1)
            if json.loads(head).get('id') == ident:
                obj = json.loads(body.rstrip().removesuffix('|'))
                obj.update(values)
                lines[i] = head + '||' + json.dumps(obj) + '|\n'
                file.write_text(''.join(lines))
                return
        self.fail('fixture object is missing')

    def test_preview_and_roundtrip_preserve_source_and_other_pins(self):
        original = snapshot(self.project)
        p = self.proposal()
        self.assertFalse(p.preview()['written'])
        self.assertEqual({e['pin'] for e in p.plan['edits']}, {'B6', 'B7'})
        self.assertEqual(p.plan['unchanged_pins'], 24)
        self.assertEqual(snapshot(self.project), original)
        self.assertFalse(self.bundle.exists())
        p, result = self.apply()
        self.assertTrue(result['target_resolved'])
        self.assertTrue(result['review_clean'])
        self.assertFalse(result['editor_reopened'])
        self.assertFalse(result['hardware_verified'])
        self.assertIsNone(result['format_validation'])
        self.assertEqual(result, verify_bundle(self.bundle, p.approval))
        restored = self.root / 'restored'
        status = restore_copy(self.bundle, p.approval, restored)
        self.assertTrue(status['byte_identical'])
        self.assertEqual(snapshot(restored / original.name), original)
        self.assertEqual(snapshot(self.project), original)
        self.assertEqual(snapshot(self.bundle / 'backup' / original.name), original)
        candidate = open_project(self.bundle / 'candidate' / original.name)
        before = open_project(self.project)
        pins = lambda project: {(r, pin.number): pin.net for r, part in project.board.parts.items() for pin in part.pins}
        old, new = pins(before), pins(candidate)
        self.assertEqual({k for k in old if old[k] != new[k]}, {('J1', 'B6'), ('J1', 'B7')})

    def test_other_face_is_supported_but_correct_board_is_rejected(self):
        board = example()
        for n, net in [('A6', 'USB_N'), ('A7', 'USB_P')]:
            board['components']['J1']['pinInfoMap'][n]['net'] = net
        render(board, self.source)
        self.assertEqual({e['pin'] for e in self.proposal().plan['edits']}, {'A6', 'A7'})
        render(example(), self.source)
        with self.assertRaises(InputError):
            self.proposal()

    def test_fixed_usb_does_not_claim_blocked_field_maintenance_is_fixed(self):
        field = json.loads((ROOT / 'examples/s3/field.json').read_text())
        p = self.proposal(field)
        result = apply_copy(self.project, 'J1', field, p.approval, self.bundle)
        self.assertTrue(result['target_resolved'])
        self.assertEqual(result['maintenance'], 'risk')
        self.assertEqual(result['review_status'], 'risk')
        self.assertFalse(result['review_clean'])

    def test_stale_source_and_context_approval_are_rejected_before_output(self):
        p = self.proposal()
        changed = {**CONTEXT, 'io46_low': False}
        with self.assertRaises(InputError):
            apply_copy(self.project, 'J1', changed, p.approval, self.bundle)
        self.assertFalse(self.bundle.exists())
        sheet = self.source / 'sch/Main/P1.esch2'
        sheet.write_bytes(sheet.read_bytes() + b'\n')
        with self.assertRaises(InputError):
            apply_copy(self.project, 'J1', CONTEXT, p.approval, self.bundle)
        self.assertFalse(self.bundle.exists())

    def test_output_cannot_replace_or_be_inside_existing_source(self):
        p = self.proposal()
        self.bundle.mkdir()
        marker = self.bundle / 'keep'
        marker.write_text('original')
        for dest in (self.bundle, self.source / 'nested'):
            with self.assertRaises(InputError):
                apply_copy(self.project, 'J1', CONTEXT, p.approval, dest)
        self.assertEqual(marker.read_text(), 'original')
        self.assertFalse((self.source / 'nested').exists())

    def test_candidate_changes_are_rejected_and_backup_can_still_be_restored(self):
        p, _ = self.apply()
        self.mutate(self.bundle / 'candidate', p.plan['edits'][0]['attr'], value='GND')
        with self.assertRaises(InputError):
            verify_bundle(self.bundle, p.approval)
        restored = self.root / 'restored'
        self.assertTrue(restore_copy(self.bundle, p.approval, restored)['byte_identical'])
        self.assertEqual(snapshot(restored / self.project.name), p.original)

    def test_corrupt_backup_cannot_be_checked_or_restored(self):
        p, _ = self.apply()
        self.mutate(self.bundle / 'backup', p.plan['edits'][0]['attr'], value='GND')
        for action in (lambda: verify_bundle(self.bundle, p.approval),
                       lambda: restore_copy(self.bundle, p.approval, self.root / 'restored')):
            with self.assertRaises(InputError):
                action()
        self.assertFalse((self.root / 'restored').exists())

    def test_saved_reports_are_recomputed_and_forged_plan_is_rejected(self):
        p, result = self.apply()
        (self.bundle / 'verification.json').write_text('{"review_status":"made-up"}')
        self.assertEqual(verify_bundle(self.bundle, p.approval), result)
        receipt = json.loads((self.bundle / 'receipt.json').read_text())
        receipt['plan']['edits'][0]['to'] = 'GND'
        receipt['approval'] = digest(canonical(receipt['plan']).encode())
        (self.bundle / 'receipt.json').write_text(canonical(receipt))
        with self.assertRaises(InputError):
            verify_bundle(self.bundle, receipt['approval'])

    def test_extra_files_pcbs_and_links_are_rejected(self):
        extra = self.source / 'private.txt'
        extra.write_text('not copied')
        with self.assertRaises(InputError):
            self.proposal()
        extra.unlink()
        raw = self.project.read_bytes()
        data = json.loads(raw)
        data['profile']['pcbs']['unexpected'] = {}
        self.project.write_text(json.dumps(data))
        with self.assertRaises(InputError):
            self.proposal()
        self.project.write_bytes(raw)
        sheet = self.source / 'sch/Main/P1.esch2'
        external = self.root / 'external.esch2'
        sheet.rename(external)
        sheet.symlink_to(external)
        with self.assertRaises(InputError):
            self.proposal()

    def test_locked_label_and_additional_data_load_are_rejected(self):
        p = self.proposal()
        self.mutate(self.source, p.plan['edits'][0]['attr'], locked=True)
        with self.assertRaises(InputError):
            self.proposal()
        board = example()
        board['components']['J1']['pinInfoMap']['B6']['net'] = 'USB_N'
        board['components']['J1']['pinInfoMap']['B7']['net'] = 'USB_P'
        board['components']['TP1']['pinInfoMap']['1']['net'] = 'USB_P'
        render(board, self.source)
        with self.assertRaises(InputError):
            self.proposal()

    def test_native_validation_failure_leaves_no_published_bundle(self):
        p = self.proposal()
        with patch('boardguard.repair.validate_sheet', side_effect=InputError('format failed')):
            with self.assertRaisesRegex(InputError, 'format failed'):
                apply_copy(self.project, 'J1', CONTEXT, p.approval, self.bundle, native=True)
        self.assertFalse(self.bundle.exists())
        self.assertEqual(snapshot(self.project), p.original)
        self.assertFalse(list(self.root.glob('.boardguard-*')))

    def test_cli_preview_apply_recheck_restore_and_errors(self):
        ctx = ROOT / 'examples/s3/service.json'
        before = snapshot(self.project)
        plan = json.loads(run('plan-usb', self.project, '--connector', 'J1', '--context', ctx).stdout)
        args = ['--approve', plan['approval']]
        result = json.loads(run('apply-usb', self.project, '--connector', 'J1', '--context', ctx, *args, '--out', self.bundle).stdout)
        self.assertTrue(result['target_resolved'])
        check = json.loads(run('check-repair', self.bundle, *args).stdout)
        self.assertEqual(check, result)
        restored = self.root / 'restored'
        run('restore', self.bundle, *args, '--out', restored)
        self.assertEqual(snapshot(restored / self.project.name), before)
        failure = run('restore', self.bundle, '--approve', 'wrong', '--out', self.root / 'bad', code=2)
        self.assertFalse(failure.stdout)
        self.assertFalse((self.root / 'bad').exists())
