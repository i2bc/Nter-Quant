# Contributing

Thanks for taking the time to contribute! Before making a change, please
discuss it with the maintainers (via issue or email) so the effort is not
duplicated.

## Development environment setup

The project is managed with [pixi](https://pixi.sh) (conda/conda-forge
environments and tasks, defined in `pixi.toml`, locked in `pixi.lock`):

1. Clone and move into the repository

   ```bash
   git clone https://github.com/i2bc/Nter-Quant.git && cd Nter-Quant
   ```

2. Install pixi once (if not already installed): <https://github.com/prefix-dev/pixi>

3. Create the environments from the lockfile:

   ```bash
   pixi install
   ```

4. Develop inside the environment (activate env. to work in):

   ```bash
   pixi shell
   ```

The default environment only holds what is needed to *run* NterQuant.
The development tools live in their own environments:

| Environment | Use                                       | Example                     |
| ----------- | ----------------------------------------- | --------------------------- |
| `default`   | run the tool                              | `pixi run run`              |
| `dev`       | ruff (lint & format) and pre-commit       | `pixi run -e dev check`     |
| `build`     | pyinstaller (Windows exe packaging)       | `pixi run -e build build-exe` |

### Pixi tasks

| Task           | Environment | What it does                              |
| -------------- | ----------- | ----------------------------------------- |
| `run`          | default     | launch the tool (`python NterQuant.py`)   |
| `lint`         | dev         | `ruff check .`                            |
| `format`       | dev         | `ruff format .`                           |
| `format-check` | dev         | `ruff format --check .`                   |
| `check`        | dev         | `lint` + `format-check` (what CI runs)    |
| `build-exe`    | build       | `pyinstaller NterQuant.spec`              |

### Pre-commit

Hygiene hooks (ruff with autofix, ruff-format, file checks, LF line
endings) are wired through [pre-commit](https://pre-commit.com); see
`.pre-commit-config.yaml`. After `pixi install`, install the hooks once:

```bash
pixi run -e dev pre-commit install
```

They run on every commit and fix what they can automatically. To check the
whole repository at once:

```bash
pixi run -e dev pre-commit run --all-files
```

Note the `no-commit-to-branch` hook: commit on a feature branch, not on the
main branch directly.

## Checks and conventions

### CI (on every pull request)

- **Formatting & lint** (`.github/workflows/lint.yml`): sets up pixi's
  `dev` environment and runs `pixi run -e dev format-check` and
  `pixi run -e dev lint`.
- **PR title** (`.github/workflows/check-pr-title.yml`): the PR title must
  be a [semantic title](https://github.com/amannn/action-semantic-pull-request)
  (`feat: ...`, `fix: ...`, `docs: ...`, ...) - this is essential for creating
  the automatic changelog via release-please.

### Commits and pull requests

- PRs are **squashed** on merge, so the *PR title* becomes the commit
  title — this is the title release-please reads. Squashing allows for
  a linear history but this means that each PR (and subsequent branch)
  should correspond to a single task/update/feature/fix/etc.
- [release-please](https://google.github.io/release-please/) watches
  `main`: conventional `feat:` / `fix:` titles bump the version, and the
  `CHANGELOG.md`, `version.py` and `pixi.toml` version are updated
  automatically by its release commits — do not edit those by hand.

### Releases

- Merging `feat:` / `fix:` PRs makes release-please open a `chore: release`
  PR on `main` but these have to be activated by hand in the GitHub Actions
  tab by clicking on "Run workflow" (for now).
- Merging that PR pushes a version tag (`v*`), which triggers
  `.github/workflows/build-windows-exe.yml`: it builds the one-file exe
  with the pixi `build` environment, smoke-tests it headlessly on the
  `examples/` data, and attaches it to the GitHub release. The workflow
  can also be run manually (workflow dispatch) to test a build without a
  release; the exe is then only available as an Actions artifact.

### Building the exe locally (optional)

The exe is normally produced by the workflow above. To build it yourself
you need a **Windows** machine, since the target is Windows:

```powershell
pixi install -e build
pixi run -e build build-exe    # from NterQuant.spec, as CI does
```

The exe is written to `dist/`.

## Project layout

```text
.
├── NterQuant.py              # Entry point: parses args, opens GUI or headless CLI
├── NterQuant.spec            # PyInstaller spec used by CI to build the Windows exe
├── config.yaml               # Sample column configuration (used by headless runs)
├── pixi.toml                 # Pixi environments (default/dev/build) and tasks
├── pixi.lock                 # Locked dependencies (committed)
├── pyproject.toml            # Ruff configuration
├── version.py                # __version__ — auto-managed by release-please
├── examples/                 # Data fixtures + expected output (used by the CI smoke test)
└── nterquant/                # The package
    ├── cli.py                # Arg parsing + pipeline orchestration
    ├── gui.py                # Tkinter GUI (input files & column config selection)
    ├── process.py            # TSV -> RunResult (light fractions, grouping, aggregation)
    ├── fuse.py               # Fuses several RunResults into one set of tables
    ├── report.py             # Styled Excel workbook writing (openpyxl)
    ├── state.py              # .ntq state file read/write (zip container)
    └── utils.py              # Shared helpers: table reading, column discovery, config
```
