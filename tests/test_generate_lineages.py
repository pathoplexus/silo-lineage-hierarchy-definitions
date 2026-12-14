"""Run with: uv run --with pytest --with pyyaml pytest tests

Downloads the nextclade trees and designation archives on first run and keeps them in .cache/trees.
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


# Written by hand from the dengue nomenclature (Hill et al. 2024), not from generated files.
DENGUE_PARENTS = [
    ("1I", None),  # genotype
    ("4IV", None),
    ("2III_D", "2III"),  # major lineage
    ("1V_AB", "1V"),
    ("2III_D.1", "2III_D"),  # depth 1
    ("2III_D.1.2", "2III_D.1"),  # depth 2
    ("2II_F.1.1.10", "2II_F.1.1"),  # depth 3, multi-digit
    ("1I_E.1.12.3", "1I_E.1.12"),  # depth 3 under a multi-digit level
    ("4II_A.1.1.2.10", "4II_A.1.1.2"),  # depth 4
]


@pytest.mark.parametrize("label,parent", DENGUE_PARENTS)
def test_dengue_parent(label, parent):
    assert g.dengue_parent(label) == parent


def test_dengue_build_gives_full_chain_and_placeholder_roots():
    h = g.build({"2II_F.1.1.10", "None", "Outgroup", "unassigned"}, g.dengue_parent)
    assert h == {
        "2II_F.1.1.10": ["2II_F.1.1"], "2II_F.1.1": ["2II_F.1"], "2II_F.1": ["2II_F"], "2II_F": ["2II"],
        "2II": [], "None": [], "Outgroup": [], "unassigned": [],
    }


@pytest.mark.parametrize("rule,label", [
    (g.dengue_parent, "1I.1"),
    (g.dengue_parent, "DENV1"),
    (g.dengue_parent, "Unassigned"),
    (g.dengue_parent, "1I_E.1a"),
    (g.hmpv_parent, "A2b"),
    (g.cchf_parent, "IV.a"),
    (g.marburg_parent, "MARV-A"),
])
def test_name_rules_reject_malformed_labels(rule, label):
    with pytest.raises(ValueError, match="naming pattern"):
        rule(label)


def test_other_name_rules():
    assert g.hmpv_parent("A2.2.1") == "A2.2"
    assert g.hmpv_parent("A2") == "A"
    assert g.hmpv_parent("B") is None
    assert g.cchf_parent("IV.1") == "IV"
    assert g.cchf_parent("IV") is None
    assert g.marburg_parent("MARV.A.1") == "MARV.A"
    assert g.marburg_parent("RAVV") is None


def test_render_quotes_keys_that_yaml_would_not_read_as_strings():
    labels = ["1.1", "No", "1_0", "null", "true", "0x10", "A.1", "sh2017/A.1"]
    h = {k: [] for k in labels}
    h["child"] = ["1.1"]
    parsed = yaml.safe_load(g.render(h))
    assert set(parsed) == set(h)
    assert all(type(k) is str for k in parsed)
    assert parsed["child"]["parents"] == ["1.1"]
    assert all(g.yaml_key(k) == k for k in ["2III_D.1.2", "sh2017/A.1", "None", "unassigned", "MARV.A"])


def test_empty_output_is_an_error(monkeypatch):
    monkeypatch.setattr(g, "fetch_tree", lambda *a: {"tree": {"node_attrs": {}}})
    with pytest.raises(SystemExit, match="no outbreakLineage labels"):
        g.generate("mpox", "2000-01-01--00-00-00Z")


def test_placeholders_are_roots_without_a_designation_lookup():
    rule = g.Designation("x/y", "0" * 40, "*.yml", _parents={"A": None})
    assert g.build({"A", "unassigned", "None"}, rule) == {"A": [], "unassigned": [], "None": []}
    with pytest.raises(ValueError, match="not designated"):
        g.build({"A", "Unassigned"}, rule)


def test_build_adds_ancestors_and_keeps_placeholders_as_roots():
    labels = {"A2.2.1", "B", "unassigned"}
    assert g.build(labels, g.hmpv_parent) == {
        "A2.2.1": ["A2.2"], "A2.2": ["A2"], "A2": ["A"], "A": [], "B": [], "unassigned": []
    }


def test_dataset_labels_lists_attribute_values():
    node = lambda v, *c: {"node_attrs": {"clade_membership": {"value": v}}, "children": list(c)}
    tree = {"tree": node("A", node("A.1", node("A.1")), {"node_attrs": {}})}
    assert g.dataset_labels([tree], "clade_membership") == {"A", "A.1"}


def test_designation_rule_rejects_undesignated_label():
    rule = g.Designation("x/y", "0" * 40, "*.yml", _parents={"A": None, "A.1": "A"})
    assert rule("A.1") == "A"
    with pytest.raises(ValueError, match="not designated"):
        rule("A.2")


def test_validate_rejects_cycles_and_undefined_parents():
    with pytest.raises(ValueError, match="cycle"):
        g.validate({"A": ["B"], "B": ["A"]})
    with pytest.raises(ValueError, match="not defined"):
        g.validate({"A": ["Z"]})
