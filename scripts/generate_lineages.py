#!/usr/bin/env python3
"""Generate SILO lineage definition files from Nextclade datasets.

    python scripts/generate_lineages.py <system> --dataset-tag <tag>   # e.g. dengue 2026-10-06--17-37-18Z
    python scripts/generate_lineages.py --list

For each output of a system, the script downloads the dataset's tree.json at that tag, derives
each label's parent, validates the result and writes definitions/<path>/<tag>/<filename>.

The tree defines which labels exist, namely every label that Nextclade can assign at that tag.
Each system has its own parent rule, which is one small function.
- Name rules (dotted_parent, dengue_parent, hmpv_parent) derive the parent from the label, as the
  nomenclature defines it. Intermediates that are not on the tree (e.g. CCHF IV above IV.1) are added.
  The tree serves as a cross-check, and a warning is printed where its topology disagrees.
- tree_parents takes the label of the nearest ancestor node that carries a different label. It is
  used for mpox and RSV, whose aliased names (mpox B.1 = A.1.1.1, RSV B.D.E.1 under B.D.4.1.1) do
  not encode the parent.
A reference tree alone is not reliable where a name rule exists. The hmpv tree is rooted inside B,
and in the 2025-09-09 dengue trees 1I_A, 1I_B and 2III_A do not sit under their genotype.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

DATA = "https://data.clades.nextstrain.org/v3"
PLACEHOLDERS = {"None", "Outgroup", "unassigned"}

Hierarchy = dict[str, list[str]]


def walk_tree(trees: list[dict], attr: str) -> tuple[dict[str, set[str]], dict[str, set[str]], dict[str, int]]:
    """Per label of node attribute `attr`: tree parents, all tree ancestors, and how often the label starts a subtree.

    Placeholder labels (unassigned, ...) are skipped when looking for the parent.
    """
    parents: dict[str, set[str]] = {}
    ancestors: dict[str, set[str]] = {}
    entries: dict[str, int] = defaultdict(int)
    for tree in trees:
        stack: list[tuple[dict, str | None, tuple[str, ...]]] = [(tree["tree"], None, ())]
        while stack:
            node, inherited, above = stack.pop()  # above: non-placeholder labels on the path, nearest last
            value = node.get("node_attrs", {}).get(attr, {}).get("value") or inherited
            if value is not None and value != inherited:
                entries[value] += 1
                parents.setdefault(value, set())
                ancestors.setdefault(value, set()).update(above)
                if above and value not in PLACEHOLDERS:
                    parents[value].add(above[-1])
                if value not in PLACEHOLDERS:
                    above = above + (value,)
            stack.extend((c, value, above) for c in node.get("children", []))
    return parents, ancestors, entries


def tree_parents(trees: list[dict], attr: str) -> dict[str, set[str]]:
    """Parent = label of the nearest ancestor node with a different, non-placeholder label."""
    parents, _, entries = walk_tree(trees, attr)
    split = sorted(k for k, n in entries.items() if n > 1 and k not in PLACEHOLDERS)
    if split:
        print(f"warning: labels found in several separate subtrees: {split}", file=sys.stderr)
    errors = [f"{k}: several parents in the tree: {sorted(ps)}" for k, ps in parents.items() if len(ps) > 1]
    if errors:
        raise ValueError("\n".join(errors))
    return parents


def dotted_parent(label: str) -> str | None:
    """MARV.A.1 -> MARV.A -> MARV -> root (CCHF, Marburg)."""
    return label.rsplit(".", 1)[0] if "." in label else None


def hmpv_parent(label: str) -> str | None:
    """A2.2.1 -> A2.2 -> A2 -> A -> root."""
    if "." in label:
        return label.rsplit(".", 1)[0]
    stripped = label.rstrip("0123456789")
    return stripped if stripped and stripped != label else None


def dengue_parent(label: str) -> str | None:
    """2III_D.1.2 -> 2III_D.1 -> 2III_D -> 2III -> root."""
    if "_" not in label:
        return None
    return label.rsplit(".", 1)[0] if "." in label else label.split("_")[0]


def name_parents(rule: Callable[[str], str | None]) -> Callable[[list[dict], str], dict[str, set[str]]]:
    """Plugin from a name rule; adds missing intermediates and warns where the tree disagrees."""

    def parents(trees: list[dict], attr: str) -> dict[str, set[str]]:
        from_tree, tree_ancestors, _ = walk_tree(trees, attr)
        out: dict[str, set[str]] = {}
        todo = list(from_tree)
        while todo:
            label = todo.pop()
            if label in out:
                continue
            p = None if label in PLACEHOLDERS else rule(label)
            out[label] = {p} if p else set()
            if p and p not in out:
                todo.append(p)
        for label in from_tree:
            for p in out[label]:
                if p in from_tree and p not in tree_ancestors[label]:
                    print(f"warning: {label}: name parent {p} is not its ancestor in the tree", file=sys.stderr)
        return out

    return parents


@dataclass
class Output:
    path: str  # under definitions/, without the tag
    datasets: list[str]  # nextclade dataset paths; several are merged (e.g. dengue/all)
    attr: str = "clade_membership"  # node attribute holding the label nextclade assigns
    filename: str = "lineages.yaml"
    extra: list[str] = field(default_factory=list)  # placeholder labels always defined as roots
    parents: Callable[[list[dict], str], dict[str, set[str]]] = tree_parents


DENV = [f"community/v-gen-lab/dengue/denv{i}" for i in range(1, 5)]
DENGUE_EXTRA = sorted(PLACEHOLDERS)
DOTTED = name_parents(dotted_parent)

SYSTEMS: dict[str, list[Output]] = {
    "dengue": [
        Output(path, ds, extra=DENGUE_EXTRA, parents=name_parents(dengue_parent))
        for path, ds in [(f"dengue/{d.rsplit('/', 1)[1]}", [d]) for d in DENV] + [("dengue/all", DENV)]
    ],
    "mpox": [
        Output("mpox", ["nextstrain/mpox/all-clades"], attr="lineage", extra=["None"]),
        Output(
            "mpox",
            ["nextstrain/mpox/all-clades"],
            attr="outbreakLineage",
            filename="outbreak-lineages.yaml",
            extra=["None"],
        ),
    ],
    "rsv-a": [Output("rsv-a", ["nextstrain/rsv/a/EPI_ISL_412866"])],
    "rsv-b": [Output("rsv-b", ["nextstrain/rsv/b/EPI_ISL_1653999"])],
    "hmpv": [Output("hmpv", ["nextstrain/hmpv/all-clades/NC_039199"], parents=name_parents(hmpv_parent))],
    "cchf-S": [Output("cchf/S", ["community/pathoplexus/cchfv/S"], extra=["unassigned"], parents=DOTTED)],
    "marburg": [
        Output(
            "marburg",
            ["community/genspectrum/marburg/HK1980/all-lineages"],
            extra=["unassigned"],
            parents=DOTTED,
        )
    ],
}


def fetch_tree(dataset: str, tag: str, cache: Path | None) -> dict:
    """tree.json of a nextclade dataset at a tag; the file name comes from pathogen.json."""
    local = cache / f"{dataset.replace('/', '_')}__{tag}.json" if cache else None
    if local and local.exists():
        return json.loads(local.read_text())
    base = f"{DATA}/{dataset}/{tag}"
    try:
        with urllib.request.urlopen(f"{base}/pathogen.json", timeout=60) as r:
            name = json.load(r).get("files", {}).get("treeJson", "tree.json")
        with urllib.request.urlopen(f"{base}/{name}", timeout=120) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{base}: {e} (does the dataset have tag {tag}?)") from e
    tree = json.loads(raw)
    if local:
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(raw)
    return tree


def build(output: Output, trees: list[dict]) -> Hierarchy:
    found = output.parents(trees, output.attr)
    assignable = set(walk_tree(trees, output.attr)[0])
    h: Hierarchy = {}
    for label, parents in found.items():
        h[label] = [] if label in PLACEHOLDERS else sorted(parents)
    for label in output.extra:
        h.setdefault(label, [])
    validate(h, assignable)
    return h


def validate(h: Hierarchy, assignable: set[str]) -> None:
    errors = [f"{k}: parent {p} is not defined" for k, ps in h.items() for p in ps if p not in h]
    errors += [f"{k}: assignable by nextclade but not defined" for k in assignable - h.keys()]
    state: dict[str, int] = {}

    def visit(k: str, trail: list[str]) -> None:
        if state.get(k) == 2:
            return
        if state.get(k) == 1:
            errors.append("cycle: " + " -> ".join(trail + [k]))
            return
        state[k] = 1
        for p in h.get(k, []):
            visit(p, trail + [k])
        state[k] = 2

    for k in h:
        visit(k, [])
    errors += [f"{k}: not a plain YAML key" for k in h if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]*", k)]
    if errors:
        raise ValueError("invalid hierarchy:\n" + "\n".join(errors))


def natural_key(label: str) -> list[tuple[int, int | str]]:
    return [(0, int(p)) if p.isdigit() else (1, p) for p in re.split(r"[_./]", label)]


def render(h: Hierarchy) -> str:
    """YAML in the repo's format: placeholders first, then parents before children, siblings in natural order."""
    children: dict[str, list[str]] = defaultdict(list)
    for k, ps in h.items():
        for p in ps:
            children[p].append(k)
    order: list[str] = []
    seen: set[str] = set()

    def walk(k: str) -> None:
        if k in seen or any(p not in seen for p in h[k]):
            return
        seen.add(k)
        order.append(k)
        for c in sorted(children[k], key=natural_key):
            walk(c)

    roots = [k for k, ps in h.items() if not ps]
    for k in sorted((r for r in roots if r in PLACEHOLDERS), key=natural_key):
        walk(k)
    for k in sorted((r for r in roots if r not in PLACEHOLDERS), key=natural_key):
        walk(k)
    lines = []
    for k in order:
        lines.append(f"{k}:\n  aliases: []\n")
        lines.append("  parents:\n" + "".join(f"  - {p}\n" for p in h[k]) if h[k] else "  parents: []\n")
    return "".join(lines)


def generate(system: str, tag: str, cache: Path | None = None) -> dict[str, str]:
    """Relative output path -> file content for every output of a system."""
    out = {}
    for o in SYSTEMS[system]:
        trees = [fetch_tree(d, tag, cache) for d in o.datasets]
        if not walk_tree(trees, o.attr)[0]:
            print(f"skipping {o.path}/{o.filename}: no {o.attr} labels in the tree at {tag}", file=sys.stderr)
            continue
        out[f"definitions/{o.path}/{tag}/{o.filename}"] = render(build(o, trees))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("system", nargs="?", choices=sorted(SYSTEMS))
    ap.add_argument("--dataset-tag", help="nextclade dataset tag, e.g. 2026-10-06--17-37-18Z")
    ap.add_argument("--root", default=Path(__file__).resolve().parent.parent, type=Path, help="repo root")
    ap.add_argument("--cache-dir", type=Path, help="keep downloaded tree.json files here")
    ap.add_argument("--list", action="store_true", help="list systems and their outputs")
    a = ap.parse_args()
    if a.list:
        for name, outs in SYSTEMS.items():
            for o in outs:
                print(f"{name}: definitions/{o.path}/<tag>/{o.filename} <- {', '.join(o.datasets)} [{o.attr}]")
        return
    if not a.system or not a.dataset_tag:
        ap.error("system and --dataset-tag are required")
    for rel, text in generate(a.system, a.dataset_tag, a.cache_dir).items():
        path = a.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        print(f"wrote {rel} ({text.count('  aliases:')} lineages)", file=sys.stderr)


if __name__ == "__main__":
    main()
