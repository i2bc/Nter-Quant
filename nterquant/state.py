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

"""Per-experiment state files (``.ntq``).

A ``.ntq`` file is a zip container holding exactly what the v1.x pipeline
wrote as three loose CSVs, plus a self-describing ``meta.json``:

    avg.csv    table averaged over replicates  (MultiIndex header)
    aggr.csv   table aggregated over peptides  (MultiIndex header)
    ref.csv    cross-reference table           (flat header)
    meta.json  format/tool version, source file, column config, ...

The CSVs are byte-identical to the v1.x ``_avg/_aggr/_ref.csv`` files. The
container is what makes incremental fusion possible: a previously processed
experiment can be loaded straight back and fused with new ones without
re-running the (potentially slow) processing step.

``.ntq`` files are meant to be re-consumed by this tool, not opened by hand
(hence the non-obvious extension); they are still plain zips if you ever need
to inspect them.
"""

import hashlib
import io
import json
import logging
import zipfile

import pandas as pd

from nterquant.process import STATE_FORMAT_VERSION, RunResult, _read_back_avg_aggr

# Set up logger
logger = logging.getLogger(__name__)

REQUIRED_PARTS = ("avg.csv", "aggr.csv", "ref.csv", "meta.json")


def sha256_of_file(path: str) -> str:
    """SHA-256 of a file's content (hex digest)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def save_state(run: RunResult, path: str) -> None:
    """Write a RunResult to a .ntq state file."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, key in (("avg.csv", "avg"), ("aggr.csv", "aggr"), ("ref.csv", "ref")):
            text = run.csvs.get(key)
            if text is None:
                # Fall back to re-serializing (e.g. for runs that were loaded
                # from a state file and re-saved).
                frame = {
                    "avg": run.averaged,
                    "aggr": run.aggregated,
                    "ref": run.reference,
                }[key]
                text = frame.to_csv()
            zf.writestr(name, text)
        zf.writestr(
            "meta.json",
            json.dumps(run.meta, indent=2, sort_keys=True, default=str) + "\n",
        )
    logger.info("Saved state file %s", path)


def load_state(path: str) -> RunResult:
    """Load a RunResult from a .ntq state file.

    Raises ValueError if the file is not a valid .ntq or uses an unsupported
    format version.
    """
    if not zipfile.is_zipfile(path):
        raise ValueError(f"{path} is not a valid .ntq state file")
    with zipfile.ZipFile(path) as zf:
        missing = [p for p in REQUIRED_PARTS if p not in zf.namelist()]
        if missing:
            raise ValueError(f"{path} is missing required parts: {', '.join(missing)}")
        with zf.open("meta.json") as f:
            meta = json.load(io.TextIOWrapper(f, encoding="utf-8"))
        version = meta.get("format_version")
        if version != STATE_FORMAT_VERSION:
            raise ValueError(
                f"{path} was written with state format version {version!r}, "
                f"this tool only supports version {STATE_FORMAT_VERSION}"
            )
        averaged = _read_back_avg_aggr(zf.read("avg.csv").decode("utf-8"))
        aggregated = _read_back_avg_aggr(zf.read("aggr.csv").decode("utf-8"))
        reference = pd.read_csv(
            io.StringIO(zf.read("ref.csv").decode("utf-8")), index_col=0, header=0
        )
    logger.info(
        "Loaded state file %s (source: %s, tool: %s)",
        path,
        meta.get("source_file", "?"),
        meta.get("tool_version", "?"),
    )
    return RunResult(
        averaged=averaged,
        aggregated=aggregated,
        reference=reference,
        meta=meta,
    )
