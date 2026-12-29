#! python3

# GPL v3 License
#
# Copyright (c) 2024 I2BC (https://www.i2bc.paris-saclay.fr/)
# This script was written for Thierry Meinnel's team as part
# of the MassSpec project.
#
# Licensed under the GPL v3 License. As such, it requires that
# derivative works also be open-source under the same license.
# See the LICENSE file for details.
# https://choosealicense.com/licenses/gpl-3.0/

"""Command-line interface and pipeline orchestration.

Inputs are a mix of raw ``.tsv`` experiment files and previously saved
``.ntq`` state files. TSVs are processed in memory (and their ``.ntq`` state
file saved by default), ``.ntq`` files are loaded back, everything is fused
into one set of tables and written as a single styled Excel workbook.
"""

import argparse
import logging
import os
import sys

import colorlog
import pandas as pd

from nterquant import __version__
from nterquant.fuse import PROT_GROUP, START, fuse_runs
from nterquant.process import process_run
from nterquant.report import write_workbook
from nterquant.state import load_state, save_state, sha256_of_file
from nterquant.utils import (
    find_best_matching_pairs,
    find_replicates,
    get_elements_with_suffix,
    read_config_file,
    read_input_tsv,
)

# Set up logger
logger = logging.getLogger(__name__)

LOG_FILENAME = "execution_history.log"


def setup_logging() -> None:
    """Configure console + file logging.

    The log file is written next to the executable when frozen (double-click
    runs from ``C:\\Windows\\System32`` would otherwise fail to write to the
    CWD), and to the current working directory otherwise.
    """
    LOGLEVEL = logging.INFO
    formatter = colorlog.ColoredFormatter(
        "%(log_color)s%(levelname)-8s%(reset)s [%(asctime)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        log_colors={
            "DEBUG": "blue",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "bold_red",
        },
    )
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    logging.basicConfig(
        level=LOGLEVEL,
        format="[%(asctime)s] %(levelname)s :: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[stream_handler],
    )

    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.getcwd()
    try:
        file_handler = logging.FileHandler(
            os.path.join(base_dir, LOG_FILENAME), mode="w"
        )
        file_handler.setLevel(LOGLEVEL)
        file_handler.setFormatter(
            logging.Formatter(
                "[%(asctime)s] %(levelname)s :: %(message)s", "%Y-%m-%d %H:%M:%S"
            )
        )
        logging.getLogger().addHandler(file_handler)
    except OSError as e:
        logging.warning("Could not create log file in %s: %s", base_dir, e)

    logging.info(
        "Running Nter-Quant - Copyright (c) 2024 I2BC (https://www.i2bc.paris-saclay.fr/) - GPL v3 License"
    )
    logging.info(
        "For more informatin about this programme, please visit: https://forge.i2bc.paris-saclay.fr/redmine/projects/nta-quant/wiki"
    )
    logging.info("Running version: %s", __version__)


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Nter-Quant: process Mass-spec TSV files and/or saved .ntq "
        "state files into a single formatted Excel workbook.",
    )
    parser.add_argument(
        "inputs",
        type=str,
        nargs="*",
        help="Input files: .tsv experiments and/or .ntq state files",
        default=[],
    )
    parser.add_argument(
        "-o", "--outdir", type=str, help="Output directory path", default=None
    )
    parser.add_argument(
        "-n", "--outname", type=str, help="Output basename", default=None
    )
    parser.add_argument(
        "--no-state",
        action="store_true",
        help="Do not write .ntq state files for the new experiments",
    )
    return parser.parse_args(argv)


def _auto_detect_pairs(df) -> list[tuple[str]]:
    samples = get_elements_with_suffix(
        df.columns.to_list(), ["Light Intensity", "Heavy Intensity"]
    )
    return find_best_matching_pairs(samples, min_nb_match=0)


def _process_tsv(path: str, cfg_cols: dict) -> object:
    """Process one raw TSV file into a RunResult using column config."""
    df = read_input_tsv(path)

    seqcol = cfg_cols.get("seqcol")
    protidcol = cfg_cols.get("protidcol")
    if not seqcol or seqcol not in df.columns:
        raise ValueError(
            f"'{seqcol}' not found in {os.path.basename(path)} headers "
            "(set 'columns.seqcol' in config.yaml)"
        )
    if not protidcol or protidcol not in df.columns:
        raise ValueError(
            f"'{protidcol}' not found in {os.path.basename(path)} headers "
            "(set 'columns.protidcol' in config.yaml)"
        )

    if cfg_cols.get("sample_pairs"):
        pairs = [
            (l, h)
            for l, h in cfg_cols["sample_pairs"]
            if l in df.columns and h in df.columns
        ]
    else:
        pairs = _auto_detect_pairs(df)
    if not pairs:
        raise ValueError(
            f"no sample column pairs found in {os.path.basename(path)}: "
            "expected columns ending in 'Light Intensity'/'Heavy Intensity' "
            "(or set 'columns.sample_pairs' in config.yaml)"
        )

    replicates = cfg_cols.get("replicates") or find_replicates(pairs)
    cols2keep = [c for c in (cfg_cols.get("cols2keep") or []) if c in df.columns]

    return process_run(
        df,
        protidcol=protidcol,
        seqcol=seqcol,
        sample_pairs=pairs,
        replicates=replicates,
        cols2keep=cols2keep,
        source_file=os.path.basename(path),
        source_sha256=sha256_of_file(path),
    )


def _resolve_headless(args, config: dict) -> dict:
    """Build the unit list from CLI inputs (TSVs and/or .ntq files)."""
    cfg_cols = (config or {}).get("columns") or {}
    units = []
    seen = set()
    for path in args.inputs:
        if not os.path.exists(path):
            raise FileNotFoundError(f"input file not found: {path}")
        if path.lower().endswith(".ntq"):
            run = load_state(path)
        elif path.lower().endswith(".tsv"):
            run = _process_tsv(path, cfg_cols)
        else:
            raise ValueError(
                f"unsupported input file type: {path} (expected .tsv or .ntq)"
            )
        signature = (run.meta.get("source_file"), run.meta.get("source_sha256"))
        if signature in seen:
            logger.warning(
                "Duplicate experiment %s (already in the input list) - "
                "ignoring the second occurrence",
                run.meta.get("source_file") or path,
            )
            continue
        seen.add(signature)
        units.append(run)

    outdir = args.outdir or (config or {}).get("outdir") or "results/"
    outname = args.outname or (config or {}).get("outname")
    if not outname:
        first_tsv = next((p for p in args.inputs if p.lower().endswith(".tsv")), None)
        outname = (
            os.path.splitext(os.path.basename(first_tsv))[0] if first_tsv else "output"
        )

    return {
        "units": units,
        "outdir": outdir,
        "outname": outname,
        "save_state": not args.no_state,
    }


def _resolve_gui(info: dict) -> dict:
    """Process the TSV entries collected by the GUI into RunResults."""
    units = []
    seen = set()
    cols2keep = info.get("cols2keep") or []
    for e in info["entries"]:
        if e["kind"] == "tsv":
            run = process_run(
                e["df"],
                protidcol=info["protidcol"],
                seqcol=info["seqcol"],
                sample_pairs=e["pairs"],
                replicates=e["replicates"],
                cols2keep=cols2keep,
                source_file=os.path.basename(e["path"]),
                source_sha256=sha256_of_file(e["path"]),
            )
        else:
            run = e["run"]
        signature = (run.meta.get("source_file"), run.meta.get("source_sha256"))
        if signature in seen:
            logger.warning(
                "Duplicate experiment %s (already in the input list) - "
                "ignoring the second occurrence",
                run.meta.get("source_file") or e["path"],
            )
            continue
        seen.add(signature)
        units.append(run)
    info["units"] = units
    return info


def _sort_tables(averaged: pd.DataFrame, aggregated: pd.DataFrame):
    """Sort the two result tables by (Protein group, Start), if Start exists."""
    sort_cols = [PROT_GROUP]
    if START in averaged.columns:
        sort_cols.append(START)
    return (
        averaged.sort_values(sort_cols).reset_index(drop=True),
        aggregated.sort_values(sort_cols).reset_index(drop=True),
    )


def _state_path(outdir: str, run) -> str:
    """Target .ntq path for a freshly processed run (named after its TSV)."""
    stem = os.path.splitext(run.meta.get("source_file") or "output")[0]
    path = os.path.join(outdir, f"{stem}.ntq")
    # Avoid clobbering a different experiment that happens to share the name.
    counter = 2
    while os.path.exists(path):
        try:
            existing = load_state(path)
        except ValueError:
            break
        if existing.meta.get("source_sha256") == run.meta.get("source_sha256"):
            break
        path = os.path.join(outdir, f"{stem}_{counter}.ntq")
        counter += 1
    return path


def _validate_units(units) -> None:
    """Warn about cross-unit configuration mismatches."""
    protcols = {u.meta.get("protidcol") for u in units}
    if len(protcols) > 1:
        logger.warning(
            "Protein id column differs across units: %s - rows may not merge "
            "across all experiments",
            ", ".join(str(p) for p in sorted(protcols, key=str)),
        )
    seqcols = {u.meta.get("seqcol") for u in units}
    if len(seqcols) > 1:
        logger.warning(
            "Sequence column differs across units: %s",
            ", ".join(str(s) for s in sorted(seqcols, key=str)),
        )


def run_pipeline(info: dict) -> None:
    """Save state files, fuse all units and write the final workbook."""
    units = info["units"]
    outdir = info["outdir"]
    os.makedirs(outdir, exist_ok=True)

    _validate_units(units)

    if info.get("save_state", True):
        for run in units:
            if run.meta.get("source_sha256") and not _already_saved(run, outdir):
                save_state(run, _state_path(outdir, run))

    if len(units) == 1:
        u = units[0]
        reference = u.reference.sort_values(
            ["Protein group", "Peptide group"]
        ).reset_index(drop=True)
        averaged, aggregated = _sort_tables(u.averaged, u.aggregated)
    else:
        averaged, aggregated, reference = fuse_runs(units)

    path = write_workbook(averaged, aggregated, reference, outdir, info["outname"])
    logging.info("Wrote %s", path)
    logging.info("Done!")


def _already_saved(run, outdir: str) -> bool:
    """True if this exact run already has a state file in outdir."""
    for name in os.listdir(outdir):
        if not name.endswith(".ntq"):
            continue
        try:
            existing = load_state(os.path.join(outdir, name))
        except ValueError:
            continue
        if existing.meta.get("source_sha256") == run.meta.get("source_sha256"):
            return True
    return False


def _show_error_dialog() -> None:
    """Popup so double-click users see the failure (console may flash by)."""
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        log_path = (
            os.path.join(os.path.dirname(sys.executable), LOG_FILENAME)
            if getattr(sys, "frozen", False)
            else os.path.join(os.getcwd(), LOG_FILENAME)
        )
        messagebox.showerror(
            "Nter-Quant error",
            "Something went wrong.\n\n"
            f"Details: {log_path}\n\nClose this window to exit.",
        )
        root.destroy()
    except Exception:
        logger.debug("Could not show error dialog", exc_info=True)


def main(argv: list[str] | None = None) -> int:
    """Entry point. Returns a process exit code."""
    setup_logging()
    args = parse_cli_args(argv)

    try:
        config = read_config_file("config.yaml")

        inputs = list(args.inputs)
        if not inputs and (config or {}).get("input_file"):
            candidate = config["input_file"]
            if os.path.exists(candidate):
                inputs = [candidate]

        if inputs:
            info = _resolve_headless(args, config)
        else:
            from nterquant.gui import run_gui

            info = _resolve_gui(run_gui())

        if not info.get("units"):
            raise ValueError("No input files were selected")

        run_pipeline(info)
        return 0
    except SystemExit:
        logging.info("Execution aborted by user...")
        return 0
    except Exception:
        logging.exception("Something went wrong...")
        _show_error_dialog()
        return 1


if __name__ == "__main__":
    sys.exit(main())
