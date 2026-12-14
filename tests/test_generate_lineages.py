"""Run with: uv run --with pytest --with pyyaml pytest tests

Downloads the nextclade tree.json files on first run and keeps them in .cache/trees.
"""

import csv
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import generate_lineages as g  # noqa: E402

CACHE = ROOT / ".cache" / "trees"

# Published timestamped definitions, with the system and dataset tag they are generated from.
PUBLISHED = [
    ("dengue", "2026-10-06--17-37-18Z"),
    ("mpox", "2025-09-09--12-13-13Z"),
    ("mpox", "2026-07-07--14-07-11Z"),
    ("rsv-a", "2024-11-27--02-51-00Z"),
    ("rsv-a", "2025-08-25--09-00-35Z"),
    ("rsv-b", "2025-03-04--17-31-25Z"),
    ("rsv-b", "2025-08-25--09-00-35Z"),
    ("hmpv", "2025-09-09--12-13-13Z"),
    ("cchf-S", "2025-09-24--07-29-03Z"),
    ("marburg", "2025-09-09--12-13-13Z"),
]


@pytest.mark.parametrize("system,tag", PUBLISHED)
def test_generator_reproduces_published_files(system, tag):
    generated = g.generate(system, tag, CACHE)
    compared = 0
    for rel, text in generated.items():
        path = ROOT / rel
        if not path.exists():
            continue
        assert yaml.safe_load(text) == yaml.safe_load(path.read_text()), rel
        compared += 1
    assert compared


# The original dengue 2025-09-09 dirs stay unchanged because pipeline versions use their URL.
# The fixed copies are what the generator produces for that tag.
DENGUE_2025 = "2025-09-09--12-13-13Z"
DENGUE_2025_FIXED = "2025-09-09--12-13-13Z-fixed-on-2026-12-14"
FIXES = ROOT / "tests" / "dengue-2025-09-09--12-13-13Z-parent-fixes.tsv"


def test_dengue_2025_fixed_copy_is_reproduced():
    for rel, text in g.generate("dengue", DENGUE_2025, CACHE).items():
        fixed = ROOT / rel.replace(f"/{DENGUE_2025}/", f"/{DENGUE_2025_FIXED}/")
        assert yaml.safe_load(text) == yaml.safe_load(fixed.read_text()), fixed


def test_dengue_2025_original_differs_only_in_listed_parents():
    with FIXES.open() as f:
        expected = {(r["file"], r["lineage"]): (r["old_parent"], r["new_parent"]) for r in csv.DictReader(f, delimiter="\t")}
    actual = {}
    for rel, text in g.generate("dengue", DENGUE_2025, CACHE).items():
        old = yaml.safe_load((ROOT / rel).read_text())
        new = yaml.safe_load(text)
        assert old.keys() == new.keys(), rel
        for k in new:
            assert old[k]["aliases"] == new[k]["aliases"]
            if old[k]["parents"] != new[k]["parents"]:
                actual[(rel, k)] = (",".join(old[k]["parents"]), ",".join(new[k]["parents"]))
    assert actual == expected


def test_parent_rules():
    assert g.dengue_parent("1I_E.1.1") == "1I_E.1"
    assert g.dengue_parent("1I_E") == "1I"
    assert g.dengue_parent("1I") is None
    assert g.hmpv_parent("A2.2.1") == "A2.2"
    assert g.hmpv_parent("A2") == "A"
    assert g.hmpv_parent("B") is None
    assert g.dotted_parent("MARV.A.1") == "MARV.A"
    assert g.dotted_parent("IV") is None


def test_tree_parents_skip_placeholders():
    tree = {"tree": {"node_attrs": {"clade_membership": {"value": "B"}}, "children": [
        {"node_attrs": {"clade_membership": {"value": "A"}}, "children": [
            {"node_attrs": {"clade_membership": {"value": "A1"}}},
        ]},
        {"node_attrs": {"clade_membership": {"value": "unassigned"}}, "children": [
            {"node_attrs": {"clade_membership": {"value": "C"}}},
        ]},
    ]}}
    assert g.build(g.Output("x", []), [tree]) == {"B": [], "A": ["B"], "A1": ["A"], "unassigned": [], "C": ["B"]}
    # the name rule overrides the tree and adds the missing intermediate
    named = g.build(g.Output("x", [], parents=g.name_parents(g.hmpv_parent)), [tree])
    assert named == {"B": [], "A": [], "A1": ["A"], "unassigned": [], "C": []}


def test_tree_rule_rejects_label_with_two_parents():
    node = lambda v, *c: {"node_attrs": {"clade_membership": {"value": v}}, "children": list(c)}
    tree = {"tree": node("R", node("A", node("C")), node("D", node("C")))}
    with pytest.raises(ValueError, match="several parents"):
        g.tree_parents([tree], "clade_membership")


def test_validate_rejects_cycles_and_undefined_parents():
    with pytest.raises(ValueError, match="cycle"):
        g.validate({"A": ["B"], "B": ["A"]}, set())
    with pytest.raises(ValueError, match="not defined"):
        g.validate({"A": ["Z"]}, set())
    with pytest.raises(ValueError, match="assignable"):
        g.validate({"A": []}, {"A", "B"})
