# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import housing_scope

DW = "plan.dwg"

def fixture(mixed=False):
    roster = {
        "frames": [{"id": "f", "source": DW}],
        "objects": [{"id": "room1", "frame": "f", "checks": ["size"]},
                    {"id": "core1", "frame": "f", "checks": ["width"]}],
        "housing": {"use": "residential", "works": "new", "source": DW,
                    "locator": "title", "proof": "residential use on plan", "mode": "full",
                    "zones": [{"id": "H", "role": "home", "objects": ["room1"], "proof": "unit plan"},
                              {"id": "C", "role": "common", "objects": ["core1"], "proof": "shared stair"}]},
    }
    scope = [{"id": o["id"], "check": o["checks"][0], "sources": [DW], "family": "space"} for o in roster["objects"]]
    decisions = [{"id": x["id"], "check": x["check"], "state": "P", "evidence": "observed"} for x in scope]
    for topic in housing_scope.TOPICS:
        if isinstance(topic, str):
            roster["objects"][0]["checks"].append(topic)
            scope.append({"id": "room1", "check": topic, "sources": [DW], "family": "space", "housing_topic": topic})
            decisions.append({"id": "room1", "check": topic, "state": "P", "evidence": "observed"})
    if mixed:
        roster["housing"].update(use="mixed", boundary="retail is out of scope")
        roster["housing"]["zones"][1].update(role="interface", serves="H")
    return roster, scope, decisions

class HousingScopeTest(unittest.TestCase):
    def gaps(self, roster, scope, decisions):
        result = housing_scope.audit(roster, scope, decisions)
        self.assertIsInstance(result, dict)
        self.assertIsInstance(result.get("gaps"), list)
        return result["gaps"]
    def assert_broken(self, change, mixed=False):
        roster, scope, decisions = fixture(mixed)
        change(roster, scope, decisions)
        self.assertTrue(self.gaps(roster, scope, decisions))
    def test_valid_residential_and_mixed(self):
        self.assertEqual(self.gaps(*fixture()), [])
        self.assertEqual(self.gaps(*fixture(True)), [])
    def test_non_residential_or_unknown_use(self):
        self.assert_broken(lambda r, s, d: r["housing"].update(use="industrial"))
        self.assert_broken(lambda r, s, d: r["housing"].update(use="unknown"))
    def test_empty_origin(self):
        self.assert_broken(lambda r, s, d: r["housing"].update(source=""))
        self.assert_broken(lambda r, s, d: r["housing"].update(proof=""))
        self.assert_broken(lambda r, s, d: r["housing"]["zones"][0].update(proof=""))
        self.assert_broken(lambda r, s, d: s[0].update(sources=[]))
        self.assert_broken(lambda r, s, d: d[0].update(evidence=""))
    def test_mixed_needs_boundary_and_home_service(self):
        self.assert_broken(lambda r, s, d: r["housing"].pop("boundary"), mixed=True)
        self.assert_broken(lambda r, s, d: r["housing"].update(boundary=""), mixed=True)
        self.assert_broken(lambda r, s, d: r["housing"]["zones"][1].pop("serves"), mixed=True)
        self.assert_broken(lambda r, s, d: r["housing"]["zones"][1].update(serves="C"), mixed=True)
        self.assert_broken(lambda r, s, d: r["housing"]["zones"][1].update(role="common"), mixed=True)
    def test_missing_or_duplicate_objects(self):
        self.assert_broken(lambda r, s, d: r["housing"]["zones"][1]["objects"].remove("core1"))
        self.assert_broken(lambda r, s, d: r["housing"]["zones"][1]["objects"].append("room1"))
        self.assert_broken(lambda r, s, d: r["objects"].pop(1))
        self.assert_broken(lambda r, s, d: s.pop(0))
        self.assert_broken(lambda r, s, d: d.pop(0))
        self.assert_broken(lambda r, s, d: (s.append(dict(s[0])), d.append(dict(d[0]))))
    def test_missing_or_removed_topic(self):
        topics = [t for t in housing_scope.TOPICS if isinstance(t, str)]
        self.assertTrue(topics)
        topic = topics[0]
        pick = lambda xs, key: next(x for x in xs if x.get(key) == topic)
        self.assert_broken(lambda r, s, d: r["objects"][0]["checks"].remove(topic))
        self.assert_broken(lambda r, s, d: s.remove(pick(s, "housing_topic")))
        self.assert_broken(lambda r, s, d: d.remove(pick(d, "check")))
        self.assert_broken(lambda r, s, d: pick(s, "housing_topic").pop("housing_topic"))
    def test_deleted_identity(self):
        self.assert_broken(lambda r, s, d: r["housing"].pop("source"))
        self.assert_broken(lambda r, s, d: r["housing"].pop("locator"))
        self.assert_broken(lambda r, s, d: r["housing"].pop("proof"))
        self.assert_broken(lambda r, s, d: r["frames"][0].pop("source"))
        self.assert_broken(lambda r, s, d: r["objects"][0].pop("frame"))
        self.assert_broken(lambda r, s, d: r["housing"]["zones"][0].pop("proof"))
        self.assert_broken(lambda r, s, d: s[0].pop("sources"))
        self.assert_broken(lambda r, s, d: d[0].pop("evidence"))
    def test_malformed_input(self):
        self.assert_broken(lambda r, s, d: r.pop("housing"))
        self.assert_broken(lambda r, s, d: r["housing"].pop("zones"))
        self.assert_broken(lambda r, s, d: s.clear())
        self.assert_broken(lambda r, s, d: d.clear())

if __name__ == "__main__":
    unittest.main()
