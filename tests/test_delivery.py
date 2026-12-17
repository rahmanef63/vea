"""Regression checks for the raw delivery contract and portable CLI."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from vea_validate import check_bytes
from vea_adapt import instruction, PROFILES

ROOT = Path(__file__).resolve().parents[1]


class Delivery(unittest.TestCase):
    def call(self, *args, data=None, fail=False):
        proc = subprocess.run([sys.executable, self.script, *args], input=data, capture_output=True)
        self.assertEqual(proc.returncode, 2 if fail else 0, proc.stderr)
        return proc.stderr if fail else json.loads(proc.stdout)

    def setUp(self):
        self.script = ROOT/'vea.py'

    def test_negative_controls(self):
        for fmt, bad in {
            'html':['<html><title></html>', '<html><title> </title></html>',
                    '<html><title>A</title><form></html>', '<html><title>A</title><h2>x</h3></html>'],
            'json':['{"rate":1e9999}', '{"a":[{"x":0,"x":2}]}','[NaN]'],
            'srt':['1\n00:00:00,000 --> 00:00:01,000\n\x00']
        }.items():
            for value in bad:
                with self.assertRaises(ValueError):
                    check_bytes(value.encode(),fmt)
        with self.assertRaises(ValueError):
            check_bytes(b'a'*(8*1024**2+1),'json')

    def test_valid_and_wrapped(self):
        for fmt, raw in [('html', b'<html><title>x</title><input required><br></html>'),
                         ('json', b'{"a":0,"b":false}'),
                         ('srt', b'1\r\n00:00:00,000 --> 00:00:01,000\r\nSatu\r\n\r\n2\r\n00:00:01,000 --> 00:00:02,000\r\nDua')]:
            cmd=['validate','-','--format',fmt]
            self.assertTrue(self.call(*cmd,data=raw)['passed'])
            for fence in (b'~~~',b'\x60'*3):
                error=self.call(*cmd,data=fence+b'\n'+raw+b'\n'+fence,fail=True)
                self.assertFalse(json.loads(error)['passed'])
                self.assertNotIn(raw,error)

    def test_minimal(self):
        self.assertFalse(self.call('adapt','salin angka','--format','json')['selected'])
        cmd=['adapt','buat formulir tanpa markdown','--format','html']
        result=self.call(*cmd)
        self.assertEqual(result['plan']['stages'],[['vea-design-ui'],['vea-code-frontend']])
        self.assertEqual(result,self.call(*cmd))
        self.call(*cmd,'--budget',str(result['estimated_tokens']-1),fail=True)
        self.call(*cmd,'--exclude','design-ui',fail=True)
        self.call(*cmd,'--skill','memory',fail=True)
        self.call('adapt','jangan formulir','--format','html',fail=True)
        self.assertEqual(self.call('adapt','geser subtitle','--format','srt')['selected'],['vea-video-caption'])
        self.assertEqual(self.call('adapt','--format','json','--skill','data-funnel')['selected'],['vea-data-funnel'])

    def test_profile_keys(self):
        for model, prompt in PROFILES.items():
            self.assertTrue(instruction('html',model).startswith(prompt))
            self.assertEqual(instruction('html',model+'x'), instruction('html',''))

    def test_checkpoint_and_bundle(self):
        for portable in (False, True):
            with tempfile.TemporaryDirectory() as tmp:
                if portable:
                    with zipfile.ZipFile(ROOT/'vea.skill') as z:
                        z.extractall(tmp)
                    self.script=Path(tmp)/'vea/scripts/vea_cli.py'
                state=Path(tmp)/'checkpoint.json'
                file=Path(tmp)/'raw.txt'
                model='ollama-cloud/deepseek-v4.1-flash:1017'
                args=['--state',state]
                result=self.call('adapt','conversion funnel','--format','json','--model',model,*args)
                self.call('next','--load',*args,fail=True)
                packet=self.call('next','--load','--model',model,*args)
                self.assertEqual(packet['skills'][-1]['loaded_references'][-1]['content'],result['final_instruction'])
                original=state.read_bytes()
                file.write_bytes(b'~~~json\n{}\n~~~')
                verify=['verify','data-funnel','--artifact',file,*args]
                self.call(*verify,fail=True)
                self.assertEqual(original,state.read_bytes())
                self.call('finish',*args,fail=True)
                file.write_bytes(b'{"converted":0}')
                receipt=self.call(*verify)['validation']
                self.assertEqual(receipt['sha256'],hashlib.sha256(file.read_bytes()).hexdigest())
                self.assertEqual(self.call('finish',*args)['status'],'finished')
