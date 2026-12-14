# Dengue Lineage Definitions

Lineage definitions for each dengue serotype (`denv1`..`denv4`) and for all four merged (`all`), generated from the [v-gen-lab nextclade datasets](https://github.com/nextstrain/nextclade_data/tree/master/data/community/v-gen-lab/dengue).

Each lineage's parent is the lineage one level up in its name, for example `2III_D.1.2` -> `2III_D.1` -> `2III_D` -> `2III`. The genotype (`2III`) is a root. A SILO wildcard query such as `2III_D.1*` therefore includes `2III_D.1.2`.

To generate the files for a newer dataset tag, run

```sh
python scripts/generate_lineages.py dengue --dataset-tag <tag>
```
