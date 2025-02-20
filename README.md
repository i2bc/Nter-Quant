# Nta-Quant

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

It's sufficient to download the `Nta-Quant.exe` and it's `_internal` folder somewhere and double-click on it, then follow the questions.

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
python3 Nta-Quant.py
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

## Build python exe for Windows

WARNING: it should be done on a Windows computer or VM in order to be used on a Windows computer!

### (optional) setting up the env in Windows

I used a Windows VM and installed miniforge as follows:

1. Download latest exe on Github https://github.com/conda-forge/miniforge/releases/tag/24.11.0-0
2. Run the exe as admin
3. Open "Miniforge commmand prompt" from the Start menu and type `mamba init powershell` to be able to run mamba/conda from Powershell instead (cf. https://github.com/conda-forge/miniforge/issues/516)

N.B. If you have restriction errors mentionning `profile.ps1` script execution in Powershell, check what default execution policy was set with the following command:
`Get-ExecutionPolicy`
If it says 'Restricted', you can change it to 'RemoteSigned' with this command: `Set-ExecutionPolicy RemoteSigned -Scope CurrentUser`

Install git or create an environment with git:
`mamba create -n git git`

### create the exe with pyinstaller

Clone the git repo
```PowerShell
mamba run -n git git clone https://forge.i2bc.paris-saclay.fr/git/nta-quant/nta-quant.git
```

Then
```PowerShell
# Get the current Git commit hash
commit_hash=$(git rev-parse --short HEAD)
# Create a version file
echo "__version__ = '$commit_hash'" > version.py

mamba env create -f env.yaml -p .\env
# build the exe from the py script - hidden import is added to make sure pyinstaller doesn't forget that module
mamba run -p .\env pyinstaller --hidden-import "openpyxl.cell._writer" --onefile Nta-Quant.py
# or directly from the spec file
mamba run -p .\env pyinstaller .\Nta-Quant.spec
# or to make loading and execution quicker, you can use the --onedir option instead of --onefile
mamba run -p .\env pyinstaller --hidden-import "openpyxl.cell._writer" --onedir Nta-Quant.py
```

The exe will be generated within a `dist` folder and should be executable from any Windows with needing Python installation
