# Nter-Quant

## Project description

A quick script to help process the data comming from Mass Spec.
Written by BIOI2 for Dr. Thierry Meinnel's team of the I2BC.

What it does? It takes as input a .tsv file similar to `examples/input/combined_ion_label_quant.tsv`,
then computes light vs heavy ion frequencies per peptide, sample and replicate. Frquencies are aggregated and averaged.

The final output is a directory containing an Excel file with 3 tabs :

- original input with computed light ion frequencies and group number
- aggregated frequencies over peptides with additionnal stats (SE, N & SD)
- aggregated frequencies over replicates based on the previous data with additionnal stats (SE & N)

## Usage

### Running the executable on Windows

It's sufficient to download the `Nter-Quant.exe` and it's `_internal` folder somewhere and double-click on it, then follow the questions.

Example input tsv in example/input/ folder
Example sequence column: "Peptide Sequence"
Example protein id column (grouping column): "Protein"
Example "to keep" columns: "Protein, Start,..."
Example output in example/results: xlsx file with annotated input values, aggregated stats and stats averaged over replicates

### Running the code directly

1. Clone this repository

2. Create the conda/mamba environment using `env.yaml`

3. Activate the environment and run:

```bash
python3 Nter-Quant.py
```

## Protocole

### Step 1:

Calculate the fraction of light ions:
  fraction = L/(L+H)
It could be that there are no values for L and/or H, in which case:
- if there's a value for L but not H, fraction = 1
- if there's a value for H but not L, fraction = 0
- if there are no values, fraction = empty (no value)

This information is in the "Individual data" tab of the output file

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

To know what peptide belongs to what group: have a look at the "Individual data" tab of the output.
Average intensity fraction values & other stats can be found in the "Aggregated Intensities" tab.
To compute all stats, per sample, we ignore empty fields. If a single value is found per group, the SE will be empty.

### Step 3:

We regroup the previous results (in step 2) per replicate by computing averages over the previous average frequencies (ignoring NA), weighted averages over SE values per replicate (ignoring NA) and sums of all N.
For groups where SE = empty field, SE is calculated on the distribution of mean frequencies over all replicates instead (it stays empty if there are less than 2 values).
