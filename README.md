# Usage

```bash
python3 compute_avg.py
```

# Project description

A quick script to help process the data comming from Mass Spec.
Written by BIOI2 for Dr. Thierry Meinnel's team of the I2BC.

What it does? It takes as input a .tsv file similar to `examples/input/combined_ion_label_quant.tsv`, then computes "light ion" frequencies per peptide and sample, then aggregates these frequencies computing averages and standard deviations and errors. The final output is a directory containing 2 different files.

# Build python exe for Windows

```
mamba env create -f env.yaml -p ./env
mamba activate ./env
pyinstaller --onefile compute_avg.py
```
