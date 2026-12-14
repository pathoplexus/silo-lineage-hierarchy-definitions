import argparse
import os
from pathlib import Path
import pandas as pd
import requests


def download_file(url, save_path):
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()

        Path(save_path).parent.mkdir(parents=True, exist_ok=True)
        Path(save_path).write_bytes(response.content)

        print(f"File downloaded successfully and saved to '{save_path}'")

    except requests.exceptions.RequestException as e:
        msg = f"Failed to download path: {e}"
        print(msg)
        raise RuntimeError(msg) from e


def add_default_lineages(lineages: dict[str, dict[str, list[str]]]) -> None:
    if "unassigned" not in lineages:
        lineages["unassigned"] = {"aliases": [], "parents": []}
    if "None" not in lineages:
        lineages["None"] = {"aliases": [], "parents": []}


def load_lineage_files(url: str, output_dir: str) -> dict[str, dict[str, list[str]]]:
    save_path = os.path.join(output_dir, "clades.tsv")
    download_file(url, save_path)
    df = pd.read_csv(save_path, sep="\t")
    unique_clades = df["clade"].dropna().unique()

    print(unique_clades)

    silo_lineages: dict = {}
    for clade in unique_clades:
        add_clade_with_ancestors(clade, silo_lineages)
    return silo_lineages


def get_parent(clade: str) -> str | None:
    """Return the direct parent of a clade, or None for a top-level genotype.

    e.g. 1I_K.1.1.2 -> 1I_K.1.1 -> 1I_K.1 -> 1I_K -> 1I -> None
    """
    if "_" not in clade:
        return None
    genotype, lineage = clade.split("_", 1)
    if "." in lineage:
        return f"{genotype}_{lineage.rsplit('.', 1)[0]}"
    return genotype


def add_clade_with_ancestors(
    clade: str, lineages: dict[str, dict[str, list[str]]]
) -> None:
    """Add a clade and all of its ancestors, so that no hierarchy level is skipped."""
    current: str | None = clade
    while current is not None and current not in lineages:
        parent = get_parent(current)
        lineages[current] = {"aliases": [], "parents": [parent] if parent else []}
        current = parent


def sort_key_for_level(level: str) -> tuple[int, int, str]:
    """Sort key for one level of a lineage name, e.g. "K" or "10".

    Every level maps to a tuple of the same shape, so numeric and text levels can
    be compared without a TypeError. Numeric levels sort before text levels, and
    are compared as numbers so that "2" sorts before "10".
    """
    if level.isdigit():
        return (0, int(level), "")
    return (1, 0, level)


def parse_label(clade: str) -> tuple:
    """Sort key for a clade: its genotype, then the sort key of each lineage level.

    e.g. 1I_K.1.10 -> ("1I", (1, 0, "K"), (0, 1, ""), (0, 10, ""))
    A parent's key is a prefix of its children's keys, so parents sort first.
    """
    genotype, _, lineage = clade.partition("_")
    key: list = [genotype]
    if lineage:
        for level in lineage.split("."):
            key.append(sort_key_for_level(level))
    return tuple(key)


def write_to_yaml(lineages: dict[str, dict[str, list[str]]], output_file: str) -> None:
    with open(output_file, "w") as f:
        # Convert OrderedDict to regular dict for clean YAML output
        # but maintain the topological order by iterating through our sorted structure
        for name in sorted(lineages.keys(), key=parse_label):
            f.write(f"{name}:\n")
            f.write(f"  aliases: {lineages[name]['aliases']}\n")
            if lineages[name]["parents"]:
                f.write(f"  parents:\n")
                for parent in lineages[name]["parents"]:
                    f.write(f"  - {parent}\n")
            else:
                f.write(f"  parents: []\n")


def generate_hierarchy_file(
    lineage_file_url: str, output_dir: str, dataset_tag: str | None = None
) -> None:
    """Generate hierarchy file from github repo."""

    print("Loading lineage files...")
    lineages = load_lineage_files(lineage_file_url, output_dir)
    add_default_lineages(lineages)

    # Create output directory structure
    if dataset_tag:
        subtype_dir = os.path.join("definitions", output_dir, dataset_tag)
    else:
        subtype_dir = os.path.join("definitions", output_dir)
    os.makedirs(subtype_dir, exist_ok=True)

    # Write hierarchy file
    output_file = os.path.join(subtype_dir, "lineages.yaml")

    write_to_yaml(lineages, output_file)


def generate_joined_hierarchy_file(
    lineage_file_base_url: str, output_dir: str, dataset_tag: str | None = None
) -> None:
    """Generate hierarchy file from github repo."""

    print("Loading lineage files...")
    lineages: dict[str, dict[str, list[str]]] = {}
    for subtype in ["denv1", "denv2", "denv3", "denv4"]:
        print(f"Processing {subtype} lineage file...")
        lineages.update(
            load_lineage_files(
                lineage_file_base_url + subtype + "/clades.tsv", output_dir
            )
        )
    add_default_lineages(lineages)

    # Create output directory structure
    if dataset_tag:
        subtype_dir = os.path.join("definitions", output_dir, dataset_tag)
    else:
        subtype_dir = os.path.join("definitions", output_dir)
    os.makedirs(subtype_dir, exist_ok=True)

    # Write hierarchy file
    output_file = os.path.join(subtype_dir, "lineages.yaml")

    write_to_yaml(lineages, output_file)


def main():
    parser = argparse.ArgumentParser(
        description="Generate Dengue hierarchy definition YAML files"
    )

    parser.add_argument(
        "--dataset-tag",
        help="Dataset tag to organize files in subfolders (e.g., nextclade dataset tag)",
    )

    args = parser.parse_args()

    url = "https://raw.githubusercontent.com/V-GEN-Lab/nextclade-datasets-workflow/main/denv/resources/"

    for subtype in ["denv1", "denv2", "denv3", "denv4"]:
        print(f"🚀 Starting {subtype} hierarchy generation...")
        generate_hierarchy_file(
            url + subtype + "/clades.tsv", "dengue/" + subtype, args.dataset_tag
        )
        print(f"✅ {subtype} hierarchy generation completed successfully!")
    generate_joined_hierarchy_file(url, "dengue/all", args.dataset_tag)


if __name__ == "__main__":
    main()
