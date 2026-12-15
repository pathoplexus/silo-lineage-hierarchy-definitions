#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Generate the SILO lineage hierarchy for the `dengue` lineage system.

Dengue lineage names encode their ancestry in their prefix:

  1III            genotype     (serotype digit + roman numeral)
  1III_B          major        (genotype + "_" + letters)
  1III_B.3        minor        (major + ".n", nestable)
  1III_B.3.2      minor        parent is 1III_B.3

so the parent of a name is the name with its last ".n" or "_X" component
stripped. Genotypes are roots. There are no aliases.

Lineage names are the clade_membership labels in the tree.json of the
community/v-gen-lab/dengue/denv{1..4} Nextclade datasets. These are exactly the
values the preprocessing pipeline can assign. Labels that are not lineage names
(e.g. "Outgroup", "unassigned") are kept as roots.

"None", "Outgroup" and "unassigned" are always added as roots, even if the
dataset trees don't contain them.

If a name's direct parent is missing from the trees (e.g. 1I_K.1.1.1 present
without 1I_K.1.1), the missing intermediates are added so the chain is intact.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SEROTYPES = ("denv1", "denv2", "denv3", "denv4")
DATASET_PREFIX = "community/v-gen-lab/dengue/"

# Always included as roots, whether or not the dataset trees contain them.
# "None" and "unassigned" match add_default_lineages in generate_denv_lineage_files.py.
# "Outgroup" was a clade label in older dataset trees (e.g. 2025-09-09--12-13-13Z) but
# not in newer ones; kept so data assigned with an older dataset still passes SILO.
DEFAULT_LABELS = {"None", "Outgroup", "unassigned"}

# 1I, 1I_A, 1I_AB, 1I_A.1, 1I_A.1.2, ...
LINEAGE_RE = re.compile(r"^[1-4][IVX]+(_[A-Z]+(\.\d+)*)?$")


def parent_of(name: str) -> str | None:
    if "." in name:
        return name.rsplit(".", 1)[0]
    if "_" in name:
        return name.split("_", 1)[0]
    return None


def build_hierarchy(names: set[str]) -> dict[str, list[str]]:
    """Map every name (plus missing intermediate ancestors) to its parents."""
    hierarchy: dict[str, list[str]] = {}
    for name in sorted(names):
        if not LINEAGE_RE.match(name):
            print(f"note: '{name}' is not a dengue lineage name, adding as root", file=sys.stderr)
            hierarchy[name] = []
            continue
        while name is not None and name not in hierarchy:
            parent = parent_of(name)
            hierarchy[name] = [parent] if parent else []
            if parent and parent not in names:
                print(f"warning: adding missing ancestor '{parent}' (of '{name}')", file=sys.stderr)
            name = parent
    return hierarchy


def sort_key(name: str) -> tuple:
    # Lineage names before other labels; each genotype's descendants directly after it.
    # Roman numerals I..VII happen to sort correctly as strings.
    if not LINEAGE_RE.match(name):
        return (1, name, "", ())
    genotype, _, rest = name.partition("_")
    major, *minor = rest.split(".")
    return (0, genotype, major, tuple(int(n) for n in minor))


def to_yaml(hierarchy: dict[str, list[str]]) -> str:
    # Written by hand, unquoted, to match the format of generate_denv_lineage_files.py.
    lines = []
    for name in sorted(hierarchy, key=sort_key):
        lines.append(f"{name}:")
        lines.append("  aliases: []")
        parents = hierarchy[name]
        if parents:
            lines.append("  parents:")
            lines.extend(f"  - {p}" for p in parents)
        else:
            lines.append("  parents: []")
    return "\n".join(lines) + "\n"


def clades_in_tree(node: dict) -> set[str]:
    clades = set()
    stack = [node]
    while stack:
        n = stack.pop()
        value = n.get("node_attrs", {}).get("clade_membership", {}).get("value")
        if value:
            clades.add(value)
        stack.extend(n.get("children", []))
    return clades


def names_from_dataset_dir(dataset_dir: Path) -> set[str]:
    pathogen = json.loads((dataset_dir / "pathogen.json").read_text())
    tree_file = pathogen.get("files", {}).get("treeJson")
    if not tree_file:
        sys.exit(f"error: {dataset_dir}/pathogen.json declares no treeJson")
    tree = json.loads((dataset_dir / tree_file).read_text())
    return clades_in_tree(tree["tree"])


def names_from_nextclade(tag: str | None, dataset_dirs: list[Path] | None) -> set[str]:
    if dataset_dirs:
        return set().union(*(names_from_dataset_dir(d) for d in dataset_dirs))
    names: set[str] = set()
    with tempfile.TemporaryDirectory() as tmp:
        for serotype in SEROTYPES:
            out = Path(tmp) / serotype
            cmd = ["nextclade", "dataset", "get", "--name", DATASET_PREFIX + serotype, "--output-dir", str(out)]
            if tag:
                cmd += ["--tag", tag]
            subprocess.run(cmd, check=True)
            names |= names_from_dataset_dir(out)
    return names


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", help="nextclade dataset tag, e.g. 2025-09-09--12-13-13Z (default: latest)")
    ap.add_argument("--dataset-dir", type=Path, nargs="+", help="use already-downloaded nextclade datasets instead")
    ap.add_argument("-o", "--output", type=Path, help="output file (default: stdout)")
    args = ap.parse_args()

    names = names_from_nextclade(args.tag, args.dataset_dir)
    names |= DEFAULT_LABELS
    hierarchy = build_hierarchy(names)
    yaml = to_yaml(hierarchy)
    if args.output:
        args.output.write_text(yaml)
        print(f"wrote {len(hierarchy)} lineages to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(yaml)


if __name__ == "__main__":
    main()
