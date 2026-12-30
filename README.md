# Nter-Quant

## Project description

A quick script to help process the data comming from Mass Spec.
Written by BIOI2 for Dr. Thierry Meinnel's team of the I2BC.

What it does? It takes as input one or more `.tsv` files similar to `examples/combined_ion_label_quant.tsv`,
then computes light vs heavy ion frequencies per peptide, sample and replicate. Frquencies are aggregated and averaged.

The final output is a directory containing:

- one Excel file with 3 tabs:
  - aggregated frequencies over peptides with additionnal stats (SE, N & SD)
  - aggregated frequencies over replicates based on the previous data with additionnal stats (SE & N)
  - a cross-reference table (peptide group -> protein, sequences)
- one `.ntq` state file per processed experiment

### Fusing experiments later on

A `.ntq` state file is a compact, self-describing snapshot of one processed
experiment (the result tables plus the column configuration that produced
them). To combine a new batch of experiments with previous results, simply
run the tool again with the `.ntq` file(s) of the previous run(s) together
with the new `.tsv` file(s): the previous results are loaded back without
re-processing, and everything is fused into a single Excel file (each
experiment's sample columns are labelled A, B, C, ... in input order).

## Usage

### Running the executable on Windows

It's sufficient to download the `NterQuant-<version>-win64.exe` from the
releases somewhere and double-click on it, then follow the questions.
The GUI accepts a mix of raw experiment files (`*.tsv`) and previously saved
state files (`*.ntq`).

The exe can also be run from a command line:

```bat
NterQuant.exe input1.tsv previous_run.ntq input2.tsv -o results\ -n my_output
```

### Running the code directly

1. Clone this repository

2. Create the environments using pixi (see CONTRIBUTING.md): `pixi install`

3. Run:

```bash
# GUI (no input files given on the command line)
pixi run python NterQuant.py

# headless: process one experiment
pixi run python NterQuant.py examples/combined_ion_label_quant.tsv -o results/ -n combined_ion_label_quant

# headless: fuse a saved state file with two new experiments
pixi run python NterQuant.py results/combined_ion_label_quant.ntq new_batch1.tsv new_batch2.tsv -o results/ -n fused
```

Headless runs read the column configuration from a `config.yaml` in the
current directory: `columns.seqcol` and `columns.protidcol` are required;
`columns.sample_pairs`, `columns.replicates` and `columns.cols2keep` are
optional (without `sample_pairs`/`replicates`, the sample columns are
auto-detected from the `... Light Intensity` / `... Heavy Intensity` column
names). Add `--no-state` to skip writing the `.ntq` state files.

Example input tsv in examples/ folder
Example sequence column: "Peptide Sequence"
Example protein id column (grouping column): "Protein"
Example "to keep" columns: "Protein, Start,..."
Example output in examples/results: xlsx file with aggregated stats and stats averaged over replicates

## Protocole

### Step 1:

Calculate the fraction of light ions:
  fraction = L/(L+H)
It could be that there are no values for L and/or H, in which case:
- if there's a value for L but not H, fraction = 1
- if there's a value for H but not L, fraction = 0
- if there are no values, fraction = empty (no value)

The computed light ion fractions per peptide are the starting point of the
aggregation steps below (the per-group peptide list is in the
"Cross-reference table" tab of the output file).

### Step 2:

Regroup sequences with identical Nter & calculate the average fraction per sample (+ SE, SD & N), ignoring empty fields.
2 sequences are considered to be the same protein if the following is met:
   - one of them is a subsequence of the other (in Nter)
   - they have the same protein code ('Protein' column in Example)

To calculate the statistics, for each sample, we ignore the empty fields

e.g. for ATCG00280.1, we have a group of 11 peptides, but only 4 have a non-empty value for the first sample so the average, SD & SE are computed on those 4 values only:

```text
AAAAGFEKGIDR    0,00
AAAAGFEKGIDRDFEPVLS
AAAAGFEKGIDRDFEPVLSM    0,28
AAAAGFEKGIDRDFEPVLSMTPLN        0,00
AAAAGFEKGIDRDFEPVLSMTPLN
AAAAGFEKGIDRDFEPVLSMTPLN        0,00
AAAAGFEKGIDRDFEPVLSMTPLN
AAAAGFEKGIDRDFEPVLSMTPLN
AAAAGFEKGIDRDFEPVLSMTPLN
AAAAGFEKGIDRDFEPVLSMTPLN
AAAAGFEKGIDRDFEPVLSMTPLN
```

To know what peptide belongs to what group: have a look at the "Cross-reference table" tab of the output.
Average intensity fraction values & other stats can be found in the "Aggregated Intensities" tab.
To compute all stats, per sample, we ignore empty fields. If a single value is found per group, the SE will be empty.

### Step 3:

We regroup the previous results (in step 2) per replicate by computing averages over the previous average frequencies (ignoring NA), weighted averages over SE values per replicate (ignoring NA) and sums of all N.
For groups where SE = empty field, SE is calculated on the distribution of mean frequencies over all replicates instead (it stays empty if there are less than 2 values).
