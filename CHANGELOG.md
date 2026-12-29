# Changelog

## [1.1](https://github.com/i2bc/Nter-Quant/compare/v1.0...v1.1) (2025-04-18)

### Features

* add cross-ref table and add gene + prot desc. if present
* add example results
* add the number per prot group + move gene and description to front
* fuse protein cells with same content & add alterning colour

### Bug Fixes

* bug fix when all samples are replicates of same batch
* fix column name assumptions
* when no replicates, still create avg df
* wrong lines were multiplied for weigthed SE since sort

### Documentation

* move build instructions to INSTALL.md
* update example
* update readme

## 1.0 (2025-01-28)

First tagged release of Nter-Quant (scaffolded December 2024). Commit messages
before this release do not follow the conventional-commit scheme, so this
section is a summary rather than a per-commit list.

* Tkinter GUI for input selection, output naming and output directory.
* Excel output with formatted tables (openpyxl) and alternating row colours.
* Replicate support: weighted averages, standard error and N values.
* Incremental aggregation over columns; reordered default columns.
* Version reporting, file logging and PyInstaller specs for the Windows exe.
* README, example input and license.
