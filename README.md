# Lineage system hierarchy definitions for SILO

In order to enable hierarchical wildcard search for lineage systems (e.g. to select all lineages descendant from mpox clade IIb lineage B.1), SILO needs to know the full lineage tree structure.

This repository contains those definitions for viruses supported by Pathoplexus that have hierarchical lineage systems.

The expected file format is documented here: <https://github.com/GenSpectrum/LAPIS-SILO/blob/main/documentation/lineage_definitions.md>

## Generating definitions

`scripts/generate_lineages.py` writes the definitions for a Nextclade dataset tag. It needs Python 3.10 or later and only the standard library.

```sh
python scripts/generate_lineages.py --list                                   # systems and the files they write
python scripts/generate_lineages.py dengue --dataset-tag 2026-10-06--17-37-18Z
```

For every output, the script downloads the dataset's reference tree at that tag and takes from it the labels that Nextclade can assign. It derives each label's parent and writes `definitions/<path>/<tag>/lineages.yaml`. It fails if any parent is undefined, any label that Nextclade can assign is missing, or the hierarchy has a cycle.

Each system has its own parent rule, which is one small function.

| System | Output | Nextclade dataset | Parent rule |
|---|---|---|---|
| `dengue` | `dengue/{denv1..4,all}` | `community/v-gen-lab/dengue/denv{1..4}` (`all` merges the four) | name, `2III_D.1.2` -> `2III_D.1` -> `2III_D` -> `2III` |
| `mpox` | `mpox/lineages.yaml`, `mpox/outbreak-lineages.yaml` | `nextstrain/mpox/all-clades` (`lineage`, `outbreakLineage`) | tree |
| `rsv-a`, `rsv-b` | `rsv-a`, `rsv-b` | `nextstrain/rsv/{a/EPI_ISL_412866,b/EPI_ISL_1653999}` | tree |
| `hmpv` | `hmpv` | `nextstrain/hmpv/all-clades/NC_039199` | name, `A2.2.1` -> `A2.2` -> `A2` -> `A` |
| `cchf-S` | `cchf/S` | `community/pathoplexus/cchfv/S` | name, `IV.1` -> `IV` |
| `marburg` | `marburg` | `community/genspectrum/marburg/HK1980/all-lineages` | name, `MARV.A.1` -> `MARV.A` -> `MARV` |

- **name** means that the parent follows from the label as the nomenclature defines it. The script adds intermediates that are not on the tree. The tree serves only as a cross-check, and the script prints a warning where the tree's topology disagrees. For example, the hmpv tree is rooted inside B.
- **tree** means that the parent is the label of the nearest ancestor node with a different label. Placeholders such as `unassigned` are skipped. A label with two different parents in the tree is an error. The tree rule is used where aliased names do not encode the parent, as in mpox (`B.1` is `A.1.1.1`) and RSV (`B.D.E.1` sits under `B.D.4.1.1`).

To add a system, add an entry to `SYSTEMS` in the script. If its names encode the parent, write a name rule (`label -> parent or None`) and wrap it in `name_parents(...)`.

`scripts/generate_rsv_hierarchy.py` builds the RSV files from the RSV designation repositories instead of the Nextclade tree. Both give the same content for the published RSV files.

The tests check that the script reproduces the content (parsed YAML) of every published timestamped definition, except the duplicate `cchf/S/2025-09-12`. Older hand-made files differ from the script's output in order and comments. Run the tests with `uv run --with pytest --with pyyaml pytest tests`. The first run downloads the trees into `.cache/`.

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
