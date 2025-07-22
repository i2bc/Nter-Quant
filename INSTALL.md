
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

Clone the git repo and create the virtual env
```PowerShell
mamba run -n git git clone https://forge.i2bc.paris-saclay.fr/git/nta-quant/nta-quant.git
mamba env create -f env.yaml -p .\env
```

Then
```PowerShell
# Get the current Git commit hash
commit_hash=$(git rev-parse --short HEAD)
# Create a version file
echo "__version__ = '$commit_hash'" > version.py

# Run one of the lines below
# build the exe from the py script - hidden import is added to make sure pyinstaller doesn't forget that module
mamba run -p .\env pyinstaller --hidden-import "openpyxl.cell._writer" --onefile NterQuant.py
# or directly from the spec file
mamba run -p .\env pyinstaller .\NterQuant.spec
# or to make loading and execution quicker, you can use the --onedir option instead of --onefile
mamba run -p .\env pyinstaller --hidden-import "openpyxl.cell._writer" --onedir NterQuant.py
```

The exe will be generated within a `dist` folder and should be executable from any Windows without needing Python installation
