# Dengue Lineage Definitions

Lineage definitions for each dengue serotype (`denv1`..`denv4`) and for all four merged (`all`), generated from the [v-gen-lab nextclade datasets](https://github.com/nextstrain/nextclade_data/tree/master/data/community/v-gen-lab/dengue).

Each lineage's parent is the lineage one level up in its name, for example `2III_D.1.2` -> `2III_D.1` -> `2III_D` -> `2III`. The genotype (`2III`) is a root. A SILO wildcard query such as `2III_D.1*` therefore includes `2III_D.1.2`.

To generate the files for a newer dataset tag, run

```sh
uv run scripts/generate_lineages.py dengue --dataset-tag <tag>
```

## 2025-09-09--12-13-13Z and the fixed copy

The files in `<serotype>/2025-09-09--12-13-13Z/` put every sub-lineage directly under its major lineage. For example, `1I_E.1.1` has parent `1I_E` instead of `1I_E.1`. A query for `1I_E.1*` therefore misses `1I_E.1.1`. This affects 64 lineages (9 in denv1, 36 in denv2, 8 in denv3, 11 in denv4). The full list is in `tests/dengue-2025-09-09--12-13-13Z-parent-fixes.tsv`.

These files stay unchanged because Pathoplexus dengue pipeline version 34 uses the URL of `all/2025-09-09--12-13-13Z/lineages.yaml`. A file behind a URL in use should not change its meaning without a config change.

`<serotype>/2025-09-09--12-13-13Z-fixed-on-2026-12-14/` holds the same lineages with each one under its direct parent. A configuration that uses dataset tag 2025-09-09--12-13-13Z can switch to this copy.
