# Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Non-commercial use only. See LICENSE and NOTICE.md for terms.
"""Residential scope is fixed before modelling and checked again before publication."""
from collections import Counter
from knowledge_access import require, unique
from review_basis import candidates, filled, key
from housing_measures import stair_branches

# Stable topic names used by the independent checklist and the coverage report.
TOPICS = ("project", "site", "dwelling", "wet", "opening", "core", "escape",
          "access", "envelope", "systems", "coordination")


def profile(roster):
    h = roster.get("housing")
    require(isinstance(h, dict) and h.get("use") in ("residential", "mixed"),
            "confirmed residential use required")
    require(h.get("works") in ("new", "retrofit", "extension", "combined", "existing")
            and filled(h, "source", "locator", "proof"), "housing use / works evidence")
    frames = unique(roster["frames"], "id")
    require(h["source"] in {x["source"] for x in frames.values()}, "untraced housing source")
    items = unique(roster["objects"], "id")
    require(items and all(o["frame"] in frames for o in items.values()), "unlocated housing object")
    require(h.get("mode") in ("full", "special"), "review mode required")
    if h["mode"] == "special":
        topics = h.get("topics")
        require(filled(h, "request") and isinstance(topics, list) and topics
                and set(topics) <= set(TOPICS) and len(set(topics)) == len(topics),
                "a targeted review needs an explicit request and named topics")
    else:
        require("topics" not in h, "cannot narrow a full review")
        topics = TOPICS
    zones = unique(h["zones"], "id")
    homes = {z for z, a in zones.items() if a["role"] == "home"}
    require(homes or (h["mode"] == "special" and filled(h, "served_homes")),
            "no identified dwellings")
    if h["use"] == "mixed":
        require(filled(h, "boundary"), "missing mixed use boundary")
        require(any(z["role"] == "interface" for z in zones.values()) or filled(h, "separation"),
                "mixed-use service or physical separation not established")
    owners = {}
    for name, zone in zones.items():
        role = zone["role"]
        require(role in ("home", "common", "interface", "outside", "pending") and filled(zone, "proof"),
                "unknown role or unsupported zone " + name)
        if h["works"] == "combined" and role not in ("outside", "pending"):
            require(zone.get("works") in ("new", "retrofit", "extension", "existing"),
                    "identify construction scope for " + name)
        require(isinstance(zone["objects"], list) and zone["objects"], "empty zone " + name)
        if role == "interface":
            targets = zone.get("serves")
            targets = targets if isinstance(targets, list) else [targets]
            require(targets and all(t in homes for t in targets), "interface without served dwelling " + name)
        for ident in zone["objects"]:
            require(ident in items and ident not in owners, "missing or duplicate membership " + str(ident))
            if role in ("outside", "pending"):
                require(items[ident].get("kind") == "zone", "boundary records cannot be counted as rooms")
            owners[ident] = name
    require(items.keys() == owners.keys(), "unassigned housing objects " + str(sorted(items.keys()-owners.keys())))
    require(any(z["role"] != "outside" for z in zones.values()), "no residential checks")
    return h, frames, items, owners, topics


def requires_routes(roster):
    h = roster.get("housing") or {}
    local = (h.get("mode") == "special" and filled(h, "request") and h.get("topics")
             and not {"escape", "access"}.intersection(h["topics"]))
    return not local or bool(roster["routes"] or roster.get("tests"))


def check_templates(d, row, h, zone, templates, bank, stairs):
    if d["state"] not in ("P", "R", "Y"):
        return
    branch = zone.get("works") if h["works"] == "combined" else h["works"]
    for rid in d.get("refs", []):
        template = templates.get(rid)
        if not template:
            continue
        rule = bank[template]
        if "works" in rule:
            require(rule["works"] == branch, "wrong construction branch for " + template)
        if template in ("home_escape_low", "home_escape_standard", "home_stair_low", "home_stair_standard"):
            conditions = row["stair"]
            require(filled(conditions, "proof", "locator"), "no stair height or sides evidence")
            options = stair_branches(conditions["entry_rise_mm"], conditions["fire_height_mm"], conditions["sides"])
            chosen = options["fire" if rule["source"] == "fire" else "housing"]
            require(template == chosen, "unsupported residential stair branch " + template)
            duty = conditions.get("duty", "both")
            require(duty == "both" or (duty in ("housing","fire") and filled(conditions, "reason")),
                    "single stair duty must be evidenced")
            signature = (duty, conditions["entry_rise_mm"], conditions["fire_height_mm"], conditions["sides"])
            prior, seen = stairs.setdefault(row["id"], (signature, set()))
            require(signature == prior, "incompatible conditions for " + row["id"])
            seen.add(rule["source"])


def audit(roster, scope, decisions, network=None, basis=None):
    try:
        h, frames, items, owners, topics = profile(roster)
        zones = unique(h["zones"], "id")
        index = {key(d): d for d in decisions}
        rows = {key(s): s for s in scope}
        require(len(rows) == len(scope) and len(index) == len(decisions) and index.keys() == rows.keys(),
                "duplicate or unmatched decisions")
        expected = {(name, check) for name, o in items.items() for check in o["checks"]}
        observed = {k for k, row in rows.items() if row["family"] != "company"}
        require(observed == expected, "unregistered or missing residential checks " + str(sorted(observed ^ expected)))
        outside = {name for name, z in owners.items() if zones[z]["role"] == "outside"}
        pending = {name for name, z in owners.items() if zones[z]["role"] == "pending"}
        if (outside or pending) and network is not None:
            used = set(network["terminals"]) | {t["origin"] for t in network["routes"]}
            for edge in network["edges"]:
                used.update((edge["src"], edge["dst"], edge.get("door")))
            require(not used & (outside | pending), "unverified or excluded space used for circulation")
        stats = {name: Counter() for name in topics}
        templates = {r["id"]:r.get("template") for r in basis["refs"]} if basis else {}
        bank = candidates() if templates else {}
        stairs = {}
        for k in sorted(observed):
            row, d = rows[k], index[k]
            name = k[0]
            require(frames[items[name]["frame"]]["source"] in row["sources"] and filled(d, "evidence"),
                    "missing residential source or evidence " + str(k))
            topic = row.get("housing_topic")
            check_templates(d, row, h, zones[owners[name]], templates, bank, stairs)
            if name in outside:
                require(d["state"] == "X" and filled(d, "exclusion") and topic is None,
                        "outside scope used in housing assessment " + str(k))
            elif name in pending:
                require(d["state"] in ("B","U") and topic is None,
                        "unresolved use assigned a conclusion " + str(k))
            elif topic is not None:
                require(topic in stats, "topic outside declared scope " + str(k))
                stats[topic][d["state"]] += 1
        gaps = [["unaccounted housing topic", t] for t, counts in stats.items() if not counts]
        for name, (signature, seen) in stairs.items():
            expected = {"fire","housing"} if signature[0]=="both" else {signature[0]}
            if seen != expected:
                gaps.append([name, "incomplete or inconsistent residential stair duties", sorted(expected ^ seen)])
        return dict(gaps=gaps, use=h["use"], mode=h["mode"], works=h["works"],
                    zones=dict(Counter(z["role"] for z in zones.values())),
                    topics={k: dict(v) for k, v in stats.items()}, outside=len(outside))
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        return {"gaps": [["housing scope", str(exc)]]}
