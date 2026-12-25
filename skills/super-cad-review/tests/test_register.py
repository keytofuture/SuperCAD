# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1]/'scripts'/'check_register.py'
FLAGS = [dict(id=x,object='A',kind='B',case=x) for x in 'CD']
BASE = dict(ref='a',state='Y',flags=['C','D'],basis='b',xy=[1,2],missing='m',next='n')


class TestRegister(unittest.TestCase):
    def check(self, records, ok=False, flags=FLAGS):
        with tempfile.TemporaryDirectory() as d:
            paths = [Path(d)/n for n in 'xy']
            for p, rows in zip(paths,(flags,records)):
                p.write_text(json.dumps(rows),encoding='utf-8-sig')
            run = subprocess.run([sys.executable,'-B',SCRIPT,*paths],capture_output=True)
            result = json.loads(run.stdout)
            self.assertEqual((run.returncode,result['ok'],run.stderr),(int(not ok),ok,b''))
            return result

    def test_rollup(self):
        self.check([BASE],True)
        self.check([dict(BASE,state='R',flags=['C']),dict(BASE,state='N',ref='e',excluded=True,flags=['D'])],True)
        self.check([dict(ref='a',state='R',basis='b',flags=['C','D'],reason='global')],True)

    def test_gaps(self):
        self.assertEqual(self.check([dict(BASE,flags=['C'])])['missing'],['D'])
        self.check([BASE,dict(BASE,ref='e')])
        self.check([BASE,BASE])
        self.check([BASE],False,FLAGS+FLAGS)
        self.check([BASE],False,[])
        self.check([])
        for patch in [dict(flags=['C','D','E']),dict(state='U'),dict(xy=[0,False]),
                      dict(xy=[0,float('inf')]),dict(state='N'),dict(missing=' '),
                      dict(next=''),dict(basis=''),dict(ref='')]:
            self.check([dict(BASE,**patch)])
