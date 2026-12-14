# Lineage system hierarchy definitions for SILO

In order to enable hierarchical wildcard search for lineage systems (e.g. to select all lineages descendant from mpox clade IIb lineage B.1), SILO needs to know the full lineage tree structure.

This repository contains those definitions for viruses supported by Pathoplexus that have hierarchical lineage systems.

The expected file format is documented here: <https://github.com/GenSpectrum/LAPIS-SILO/blob/main/documentation/lineage_definitions.md>

## Generating definitions

`scripts/generate_lineages.py` writes the definitions for a Nextclade dataset tag. Run it with [uv](https://docs.astral.sh/uv/), which installs its one dependency (PyYAML).

```sh
uv run scripts/generate_lineages.py --list                                   # systems and the files they write
uv run scripts/generate_lineages.py dengue --dataset-tag 2026-10-06--17-37-18Z
```

The lineage names are the label values in the dataset's `tree.json` at that tag. These are exactly the labels that Nextclade can assign with that dataset. The script does not use the tree's topology.

Parents come from the nomenclature. Where names encode the parent, a one-line name rule gives it. Where names use aliases, the script reads the `parent:` field from the official designation repository at a pinned commit. The script adds every ancestor that the dataset does not assign itself, for example CCHF `IV` above `IV.1`. It fails if a label does not follow the system's naming pattern, if a label is missing from the designation repository, if the dataset has no labels for an output, if a parent is undefined, or if the hierarchy has a cycle. Any one of these is enough. The placeholders `None`, `Outgroup` and `unassigned` are roots in every system and skip these checks, because they are not part of any nomenclature.

| System | Output | Nextclade dataset | Parents |
|---|---|---|---|
| `dengue` | `dengue/{denv1..4,all}` | `community/v-gen-lab/dengue/denv{1..4}` (`all` merges the four) | name rule, `2III_D.1.2` -> `2III_D.1` -> `2III_D` -> `2III` |
| `mpox` | `mpox/outbreak-lineages.yaml` | `nextstrain/mpox/all-clades` (`outbreakLineage`) | [mpxv-lineages/lineage-designation](https://github.com/mpxv-lineages/lineage-designation) `definitions/<clade>/<outbreak>/*.yml` |
| `rsv-a`, `rsv-b` | `rsv-a`, `rsv-b` | `nextstrain/rsv/{a/EPI_ISL_412866,b/EPI_ISL_1653999}` | [rsv-lineages/lineage-designation-A](https://github.com/rsv-lineages/lineage-designation-A), [-B](https://github.com/rsv-lineages/lineage-designation-B) `lineages/*.yml` |
| `hmpv` | `hmpv` | `nextstrain/hmpv/all-clades/NC_039199` | name rule, `A2.2.1` -> `A2.2` -> `A2` -> `A` |
| `cchf-S` | `cchf/S` | `community/pathoplexus/cchfv/S` | name rule, `IV.1` -> `IV` |
| `marburg` | `marburg` | `community/genspectrum/marburg/HK1980/all-lineages` | name rule, `MARV.A.1` -> `MARV.A` -> `MARV` |

The designation commits are pinned in `SYSTEMS` in the script. If a new dataset assigns a lineage that the pinned commit lacks, the script fails. Move the pin to a newer commit in that case.

The mpox `lineages.yaml` files (the `lineage` attribute without outbreak prefix) are hand-made and not generated. The same names occur in more than one outbreak (`A.1` in both sh2017 and sh2023), and a hierarchy without the prefix cannot keep them apart.

To add a system, add an entry to `SYSTEMS`. Its parent rule is a function from label to parent (or `None` for a root), or a `Designation` for a repository with `name` and `parent` fields.

The tests check that the script reproduces the content (parsed YAML) of every published timestamped definition that it covers, except the duplicates `cchf/S/2025-09-12` and `marburg/2025-11-24/lineages.yml`. The dengue files were written by this script, so tests with hand-written dengue cases check the dengue rule itself. Older hand-made files differ from the script's output in order and comments. Run the tests with `uv run --with pytest --with pyyaml pytest tests`. The first run downloads the trees and designation archives into `.cache/trees`.

## Contributing

When making changes to lineage definitions, please ensure that:

- You use the short organism name as used in Pathoplexus urls
- You name each lineage file `lineages.yaml` and put it in a folder with the timestamp of the corresponding Nextclade release. That's because lineage definitions may change over time. The timestamp ensures we can easily track which Nextclade release a lineage definition corresponds to.
- Before you remove or modify a file here, ensure it is not used on Pathoplexus (and Loculus) anymore. We currently reference these definitions in:
  - Pathoplexus values.yaml under `.lineageSystemDefinitions`: <https://github.com/pathoplexus/pathoplexus/blob/main/loculus_values/values.yaml>
  - Loculus values.yaml under `.lineageSystemDefinitions`: <https://github.com/loculus-project/loculus/blob/main/kubernetes/loculus/values.yaml>
- For multi-segmented/multi-pathogen organisms, add an extra folder level for the segment/pathogen short name under the organism, e.g. `cchf/S/2025-09-12--03-01-02Z/lineages.yaml`

It's possible that new Nextclade releases don't change the lineage definitions - in that case we don't need to add a new folder.

Repo layout:

```txt
definitions/
  <organism_short_name>/
    <nextclade_release_timestamp>/
      lineages.yaml
  <multi_segmented_organism_short_name>/
    <segment_or_pathogen_short_name>/
      <nextclade_release_timestamp>/
        lineages.yaml
```

## Notice

Non-timestamped lineage definitions in this repository are deprecated and will be removed at some point in the future. Please use the timestamped definitions instead.
