
## Environment setup with pixi

The project now uses [pixi](https://pixi.sh) (a fast conda/conda-forge package
manager with environments and tasks defined in `pixi.toml`). Install pixi once,
then let it create the environments from the lockfile:

```bash
# one-time install
curl -fsSL https://pixi.sh/install.sh | bash

# create all environments (default, dev, build) from pixi.lock
pixi install
```

Environment split (in `pixi.toml`):
  - `default` — runtime only
  - `dev` — runtime + `ruff` (linting / formatting)
  - `build` — runtime + `pyinstaller` (Windows exe packaging, see below)

Run the tool / tasks via pixi, e.g.:
```bash
pixi run python NterQuant.py                     # GUI (default env)
pixi run python NterQuant.py in.tsv -o results/  # headless: process in.tsv
pixi run python NterQuant.py in.ntq new.tsv -o results/ -n fused   # fuse saved state + new TSV
pixi run -e dev lint                            # ruff check  (dev env)
pixi run -e dev format                          # ruff format (dev env)
pixi run -e dev check                           # lint + format check (CI uses this)
```

## Build python exe for Windows

The Windows exe is built automatically by GitHub Actions (see
`.github/workflows/build-windows-exe.yml`): on every release tag it builds the
one-file exe, runs a smoke test on the `examples/` data, and attaches it to
the GitHub release. The manual steps below are only needed to build the exe
locally.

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

Clone the git repo and create the virtual env (pixi recommended; alternatively `mamba env create -f env.yaml -p .\env`):
```PowerShell
mamba run -n git git clone https://forge.i2bc.paris-saclay.fr/git/nta-quant/nta-quant.git
pixi install -e build
```

Then
```PowerShell
# Get the current Git commit hash
commit_hash=$(git rev-parse --short HEAD)
# Create a version file
echo "__version__ = '$commit_hash'" > version.py

# Run one of the lines below (using the pixi build environment)
pixi run -e build build-exe                      # from NterQuant.spec (what CI uses)
# or directly with pyinstaller
pixi run -e build pyinstaller --hidden-import "openpyxl.cell._writer" --onefile NterQuant.py
# or to make loading and execution quicker, you can use the --onedir option instead of --onefile
pixi run -e build pyinstaller --hidden-import "openpyxl.cell._writer" --onedir NterQuant.py
```

The exe will be generated within a `dist` folder and should be executable from any Windows without needing Python installation
