# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from independent_scan import freeze,check
from section_survey import Survey


class Independent(unittest.TestCase):
    def setUp(self):
        self.obj=dict(id='door/A',checks=['扇端断面'])
        tips=[[1,2]]
        cuts=Survey([('wall',(0,6),(8,6))],.001).door([(0,0),(3,0)],tips,9,.05)
        self.obs=dict(id='door/A',check='扇端断面',details=dict(cuts=cuts,tips=tips))
        self.rows=freeze([self.obj],[self.obs],{'common':3,'special':5})
        self.issue=dict(id='door/A',check='扇端断面',ref='Q',state='Y')
        self.final=dict(self.issue,basis='wall A; verify use',value=4,exclusion=None)

    def test_special(self):
        self.assertEqual(self.rows[0]['flags'],['below-special'])
        self.assertTrue(check(self.rows,[self.final],[self.issue])['ok'])

    def test_both_omitted(self):
        self.assertFalse(check(self.rows,[],[])['ok'])
        self.assertFalse(check(self.rows,[dict(self.final,ref=None)],[])['ok'])
        with self.assertRaises(ValueError):
            freeze([self.obj],[],{'common':3})

    def test_forged(self):
        for patch in [dict(state='N',ref=None,exclusion='不适用'),dict(value=8),dict(state='U')]:
            self.assertFalse(check(self.rows,[dict(self.final,**patch)],[])['ok'])
        self.assertFalse(check(self.rows,[self.final],[dict(self.issue,id='door/B')])['ok'])
        with self.assertRaises(ValueError):
            freeze([self.obj],[self.obs,self.obs],{'common':3})

    def test_no_hit(self):
        self.obs['details']['cuts']=[]
        self.assertIn('no-hit',freeze([self.obj],[self.obs],{'common':3})[0]['flags'])
