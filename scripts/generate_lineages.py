#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Generate SILO lineage definition files for a Nextclade dataset tag.

    uv run scripts/generate_lineages.py <system> --dataset-tag <tag>   # e.g. dengue 2026-10-06--17-37-18Z
    uv run scripts/generate_lineages.py --list

Lineage names are the label values in the dataset's tree.json at that tag, which are exactly the
labels that Nextclade can assign. The tree's topology is not used.

Parents come from the nomenclature.
- Name rules (dengue, hmpv, CCHF, Marburg) derive the parent from the label, e.g. 1I_E.1.1 -> 1I_E.1.
  A label that does not follow the system's naming pattern is an error.
- Designation repositories (RSV, mpox outbreak lineages) give each lineage's parent in a `parent:`
  field. They are read at a pinned commit, because their names use aliases (RSV B.D.E.1 sits under
  B.D.4.1.1).
Ancestors that are not in the dataset (e.g. CCHF IV above IV.1) are added.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tarfile
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable

import yaml

DATA = "https://data.clades.nextstrain.org/v3"
PLACEHOLDERS = {"None", "Outgroup", "unassigned"}

Hierarchy = dict[str, list[str]]
ParentRule = Callable[[str], "str | None"]


def check_name(label: str, pattern: str, system: str) -> None:
    if not re.fullmatch(pattern, label):
        raise ValueError(f"{label!r} does not follow the {system} naming pattern {pattern}")


def cchf_parent(label: str) -> str | None:
    """IV.1 -> IV -> root."""
    check_name(label, r"[IVX]+(\.\d+)*", "CCHF")
    return label.rsplit(".", 1)[0] if "." in label else None


def marburg_parent(label: str) -> str | None:
    """MARV.A.1 -> MARV.A -> MARV -> root."""
    check_name(label, r"(MARV|RAVV)(\.[A-Z0-9]+)*", "Marburg")
    return label.rsplit(".", 1)[0] if "." in label else None


def hmpv_parent(label: str) -> str | None:
    """A2.2.1 -> A2.2 -> A2 -> A -> root."""
    check_name(label, r"[AB](\d+(\.\d+)*)?", "hmpv")
    if "." in label:
        return label.rsplit(".", 1)[0]
    stripped = label.rstrip("0123456789")
    return stripped if stripped and stripped != label else None


def dengue_parent(label: str) -> str | None:
    """2III_D.1.2 -> 2III_D.1 -> 2III_D -> 2III -> root (Hill et al. 2024)."""
    check_name(label, r"[1-4][IVX]+(_[A-Z]+(\.\d+)*)?", "dengue")
    if "_" not in label:
        return None
    return label.rsplit(".", 1)[0] if "." in label else label.split("_")[0]


@dataclass
class Designation:
    """Parent rule read from the `parent:` fields of a designation repository at a pinned commit.

    `pattern` selects the lineage files; with `outbreak_prefix`, names become <outbreak dir>/<name>.
    """

    repo: str
    commit: str
    pattern: str
    outbreak_prefix: bool = False
    _parents: dict[str, str | None] | None = field(default=None, repr=False)
    cache: Path | None = field(default=None, repr=False)

    def load(self) -> dict[str, str | None]:
        if self._parents is None:
            self._parents = {}
            for path, doc in read_repo_yaml(self.repo, self.commit, self.pattern, self.cache):
                prefix = f"{path.parent.name}/" if self.outbreak_prefix else ""
                parent = doc.get("parent")
                self._parents[prefix + doc["name"]] = (
                    None if parent in (None, "None", "none") else prefix + parent
                )
        return self._parents

    def __call__(self, label: str) -> str | None:
        parents = self.load()
        if label not in parents:
            raise ValueError(f"{label} is not designated in {self.repo} at {self.commit}")
        return parents[label]


def read_repo_yaml(repo: str, commit: str, pattern: str, cache: Path | None):
    """(path, parsed YAML) for files matching `pattern` in a GitHub repo at a commit."""
    local = cache / f"{repo.replace('/', '_')}__{commit}.tar.gz" if cache else None
    if local and local.exists():
        raw = local.read_bytes()
    else:
        with urllib.request.urlopen(f"https://codeload.github.com/{repo}/tar.gz/{commit}", timeout=120) as r:
            raw = r.read()
        if local:
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(raw)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for member in tar.getmembers():
            path = PurePosixPath(*PurePosixPath(member.name).parts[1:])  # drop "<repo>-<commit>/"
            if member.isfile() and path.match(pattern):
                yield path, yaml.safe_load(tar.extractfile(member))


@dataclass
class Output:
    path: str  # under definitions/, without the tag
    datasets: list[str]  # nextclade dataset paths; several are merged (e.g. dengue/all)
    parent: ParentRule
    attr: str = "clade_membership"  # node attribute holding the label nextclade assigns
    filename: str = "lineages.yaml"
    extra: list[str] = field(default_factory=list)  # placeholder labels always defined as roots


DENV = [f"community/v-gen-lab/dengue/denv{i}" for i in range(1, 5)]
RSV_A = Designation("rsv-lineages/lineage-designation-A", "06d6e9c8eaf44925ef8f28799982d8f1f3e99b51", "lineages/*.yml")
RSV_B = Designation("rsv-lineages/lineage-designation-B", "66b2143764995aa1d312eb44cd091101724ef097", "lineages/*.yml")
MPOX_OUTBREAKS = Designation(
    "mpxv-lineages/lineage-designation",
    "6ad7809748c2b878d7607d8e4a36bbb677e05395",
    "definitions/*/*/*.yml",
    outbreak_prefix=True,
)

SYSTEMS: dict[str, list[Output]] = {
    "dengue": [
        Output(path, ds, dengue_parent, extra=sorted(PLACEHOLDERS))
        for path, ds in [(f"dengue/{d.rsplit('/', 1)[1]}", [d]) for d in DENV] + [("dengue/all", DENV)]
    ],
    "mpox": [
        Output(
            "mpox",
            ["nextstrain/mpox/all-clades"],
            MPOX_OUTBREAKS,
            attr="outbreakLineage",
            filename="outbreak-lineages.yaml",
            extra=["None"],
        ),
    ],
    "rsv-a": [Output("rsv-a", ["nextstrain/rsv/a/EPI_ISL_412866"], RSV_A)],
    "rsv-b": [Output("rsv-b", ["nextstrain/rsv/b/EPI_ISL_1653999"], RSV_B)],
    "hmpv": [Output("hmpv", ["nextstrain/hmpv/all-clades/NC_039199"], hmpv_parent)],
    "cchf-S": [Output("cchf/S", ["community/pathoplexus/cchfv/S"], cchf_parent, extra=["unassigned"])],
    "marburg": [
        Output("marburg", ["community/genspectrum/marburg/HK1980/all-lineages"], marburg_parent, extra=["unassigned"])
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


def dataset_labels(trees: list[dict], attr: str) -> set[str]:
    """Every value of node attribute `attr` in the trees, i.e. every label Nextclade can assign."""
    labels: set[str] = set()
    stack = [t["tree"] for t in trees]
    while stack:
        node = stack.pop()
        value = node.get("node_attrs", {}).get(attr, {}).get("value")
        if value:
            labels.add(value)
        stack.extend(node.get("children", []))
    return labels


def build(labels: set[str], parent: ParentRule, extra: list[str] = ()) -> Hierarchy:
    """Hierarchy over the labels and all their ancestors under the parent rule."""
    h: Hierarchy = {}
    todo = sorted(set(labels) | set(extra))
    while todo:
        label = todo.pop()
        if label in h:
            continue
        # Nextclade and Pathoplexus emit the placeholders outside every nomenclature, and no
        # designation repository lists them. They are roots for every system and skip the rule.
        p = None if label in PLACEHOLDERS else parent(label)
        h[label] = [p] if p else []
        if p and p not in h:
            todo.append(p)
    validate(h)
    return h


def validate(h: Hierarchy) -> None:
    errors = [f"{k}: parent {p} is not defined" for k, ps in h.items() for p in ps if p not in h]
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
    errors += [f"{k!r}: unexpected characters" for k in h if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]*", k)]
    if errors:
        raise ValueError("invalid hierarchy:\n" + "\n".join(errors))


def yaml_key(label: str) -> str:
    """The label as a YAML scalar that reads back as the same string; quoted only where needed."""
    try:
        plain = yaml.safe_load(f"{label}: x")
    except yaml.YAMLError:
        plain = None
    return label if plain == {label: "x"} else json.dumps(label)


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
        lines.append(f"{yaml_key(k)}:\n  aliases: []\n")
        lines.append("  parents:\n" + "".join(f"  - {yaml_key(p)}\n" for p in h[k]) if h[k] else "  parents: []\n")
    return "".join(lines)


def generate(system: str, tag: str, cache: Path | None = None) -> dict[str, str]:
    """Relative output path -> file content for every output of a system."""
    out = {}
    for o in SYSTEMS[system]:
        if isinstance(o.parent, Designation):
            o.parent.cache = cache
        labels = dataset_labels([fetch_tree(d, tag, cache) for d in o.datasets], o.attr)
        if not labels:
            raise SystemExit(f"{o.path}/{o.filename}: no {o.attr} labels in {', '.join(o.datasets)} at {tag}")
        out[f"definitions/{o.path}/{tag}/{o.filename}"] = render(build(labels, o.parent, o.extra))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("system", nargs="?", choices=sorted(SYSTEMS))
    ap.add_argument("--dataset-tag", help="nextclade dataset tag, e.g. 2026-10-06--17-37-18Z")
    ap.add_argument("--root", default=Path(__file__).resolve().parent.parent, type=Path, help="repo root")
    ap.add_argument("--cache-dir", type=Path, help="keep downloaded trees and designation archives here")
    ap.add_argument("--list", action="store_true", help="list systems and their outputs")
    a = ap.parse_args()
    if a.list:
        for name, outs in SYSTEMS.items():
            for o in outs:
                rule = f"{o.parent.repo}@{o.parent.commit[:7]}" if isinstance(o.parent, Designation) else o.parent.__name__
                print(f"{name}: definitions/{o.path}/<tag>/{o.filename} <- {', '.join(o.datasets)} [{o.attr}], parents: {rule}")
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
