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

"""Fuse several processed experiments (RunResults) into one set of tables.

Each unit's sample columns are suffixed with a letter (A, B, C, ...) so that
columns from different experiments stay distinguishable. Rows are matched
across units by ``(Protein group, Start)``. A single global "Peptide group"
id is assigned to each matched row, deterministically (sorted by
``(Protein group, Start)``), and the cross-reference table merges the peptide
sequences contributed by every unit.

The fused tables have the same shape and column layout as the single-run
tables, so the Excel writer can treat them identically.
"""

import logging

import numpy as np
import pandas as pd

from nterquant.process import RunResult

# Set up logger
logger = logging.getLogger(__name__)

PPI = "Protein and peptide information"
AI = "Additional information"

PROT_GROUP = (PPI, "Protein group")
START = (PPI, "Start")
COUNT = (PPI, "Count")
NUM_IN_PROT = (PPI, "Number in protein group")
LONGEST = (PPI, "Longest Peptide Sequence")
PEP_GROUP = (AI, "Peptide group")


def add_letter_to_sample_columns(tab: pd.DataFrame, letter: str) -> pd.DataFrame:
    """Suffix every sample-column header (level 0) with ``<letter>``.

    Info (``Protein and peptide information``) and additional
    (``Additional information``) columns are left untouched. A header like
    ``"Sample\\n(N=2)"`` becomes ``"Sample A\\n(N=2)"``.
    """
    level0 = tab.columns.get_level_values(0)
    level1 = tab.columns.get_level_values(1)
    new_level0 = []
    for s in level0:
        if s in (PPI, AI):
            new_level0.append(s)
        else:
            parts = str(s).split("\n")
            new_level0.append("\n".join([parts[0] + f" {letter}"] + parts[1:]))
    tab.columns = pd.MultiIndex.from_arrays([new_level0, level1])
    return tab


def _is_sample_col(col: tuple) -> bool:
    return col[0] not in (PPI, AI)


def _block_columns(table: pd.DataFrame) -> tuple[list, list, list]:
    """Split a table's columns into (ppi, sample, ai) lists, in table order."""
    ppi, sample, ai = [], [], []
    for c in table.columns:
        if c[0] == PPI:
            ppi.append(c)
        elif c[0] == AI:
            ai.append(c)
        else:
            sample.append(c)
    return ppi, sample, ai


def _union_in_order(first: list, others: list[list]) -> list:
    """First list's order, then any new columns from the other lists."""
    out = list(first)
    seen = set(first)
    for lst in others:
        for c in lst:
            if c not in seen:
                seen.add(c)
                out.append(c)
    return out


def _row_key(row: pd.Series) -> tuple:
    prot = row[PROT_GROUP]
    start = row[START] if START in row.index else None
    return (prot, start)


def _build_unit_rows(lettered: list[pd.DataFrame]) -> list[dict]:
    """Per unit: map (Protein group, Start) -> row Series."""
    unit_rows = []
    for tab in lettered:
        d = {}
        for _, row in tab.iterrows():
            d[_row_key(row)] = row
        unit_rows.append(d)
    return unit_rows


def _sorted_master_keys(unit_rows: list[dict]) -> list[tuple]:
    all_keys = set()
    for d in unit_rows:
        all_keys.update(d.keys())

    def sort_key(k):
        prot, start = k
        return (
            str(prot),
            (0, start)
            if isinstance(start, (int, float)) and not pd.isna(start)
            else (1, str(start)),
        )

    return sorted(all_keys, key=sort_key)


def _join_unique(values: list) -> object:
    vals = [str(v) for v in values if pd.notna(v)]
    if not vals:
        return np.nan
    return ", ".join(sorted(set(vals)))


def _fuse_table(
    lettered: list[pd.DataFrame],
    unit_rows: list[dict],
    master_keys: list[tuple],
    key_to_id: dict,
) -> pd.DataFrame:
    """Fuse one table type (averaged or aggregated) across units."""
    first_ppi, first_sample, first_ai = _block_columns(lettered[0])
    all_ppi = _union_in_order(first_ppi, [_block_columns(t)[0] for t in lettered[1:]])
    all_ai = _union_in_order(first_ai, [_block_columns(t)[2] for t in lettered[1:]])
    all_sample = _union_in_order(
        first_sample, [_block_columns(t)[1] for t in lettered[1:]]
    )

    # Which unit owns each sample column (sample cols are lettered uniquely).
    sample_owner = {}
    for i, tab in enumerate(lettered):
        for c in _block_columns(tab)[1]:
            sample_owner.setdefault(c, i)

    columns = all_ppi + all_sample + all_ai
    col_data = {c: [] for c in columns}

    for key in master_keys:
        prot, start = key
        for c in columns:
            if c == PROT_GROUP:
                col_data[c].append(prot)
            elif c == START:
                col_data[c].append(start)
            elif c == PEP_GROUP:
                col_data[c].append(key_to_id[key])
            elif c in (COUNT, NUM_IN_PROT):
                vals = [
                    d[key][c]
                    for d in unit_rows
                    if key in d and c in d[key].index and pd.notna(d[key][c])
                ]
                col_data[c].append(sum(vals) if vals else np.nan)
            elif c == LONGEST:
                vals = [
                    d[key][c]
                    for d in unit_rows
                    if key in d and c in d[key].index and pd.notna(d[key][c])
                ]
                col_data[c].append(max(vals, key=len) if vals else np.nan)
            elif _is_sample_col(c):
                owner = sample_owner.get(c)
                if owner is not None and key in unit_rows[owner]:
                    col_data[c].append(unit_rows[owner][key][c])
                else:
                    col_data[c].append(np.nan)
            else:
                vals = [d[key][c] for d in unit_rows if key in d and c in d[key].index]
                col_data[c].append(_join_unique(vals))

    df = pd.DataFrame(col_data)
    df.columns = pd.MultiIndex.from_tuples(list(columns))
    return df


def _count_sequences(x) -> int:
    if pd.isna(x):
        return 0
    return len([s for s in str(x).split(",") if s.strip()])


def _fuse_ref(
    units: list[RunResult],
    unit_rows_aggr: list[dict],
    master_keys: list[tuple],
    key_to_id: dict,
) -> pd.DataFrame:
    """Build the fused cross-reference table by merging sequences per row."""
    # Pre-index each unit's ref table by its per-run Peptide group id.
    ref_by_gid = []
    for u in units:
        ref = u.reference
        idx = ref.set_index("Peptide group")
        ref_by_gid.append(idx)

    rows = []
    for key in master_keys:
        prot, _start = key
        gid = key_to_id[key]
        longest = np.nan
        all_seqs = set()
        for i, u in enumerate(units):
            d = unit_rows_aggr[i]
            if key not in d:
                continue
            per_run_gid = d[key][PEP_GROUP]
            if per_run_gid not in ref_by_gid[i].index:
                continue
            mrow = ref_by_gid[i].loc[per_run_gid]
            seq = mrow["Longest peptide sequence"]
            if pd.notna(seq) and (
                pd.isna(longest) or len(str(seq)) > len(str(longest))
            ):
                longest = seq
            allseq = mrow["All unique peptide sequences"]
            if pd.notna(allseq):
                all_seqs.update(s for s in str(allseq).split(", ") if s)
        rows.append(
            {
                "Peptide group": gid,
                "Protein group": prot,
                "Longest peptide sequence": longest,
                "All unique peptide sequences": (
                    ", ".join(sorted(all_seqs)) if all_seqs else np.nan
                ),
            }
        )
    return pd.DataFrame(
        rows,
        columns=[
            "Peptide group",
            "Protein group",
            "Longest peptide sequence",
            "All unique peptide sequences",
        ],
    )


def fuse_runs(
    units: list[RunResult],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Fuse a list of RunResults into (averaged, aggregated, reference).

    For a single unit this returns the unit's own tables unchanged (no
    lettering), matching the single-run behaviour.
    """
    if len(units) == 1:
        u = units[0]
        return u.averaged, u.aggregated, u.reference

    n = len(units)
    if n > 26:
        raise ValueError(f"cannot fuse {n} experiments (max 26, one letter each)")
    letters = [chr(ord("A") + i) for i in range(n)]
    logger.info("Fusing %d experiments (letters %s)", n, "".join(letters))

    lettered_avg = [
        add_letter_to_sample_columns(u.averaged.copy(), letters[i])
        for i, u in enumerate(units)
    ]
    lettered_aggr = [
        add_letter_to_sample_columns(u.aggregated.copy(), letters[i])
        for i, u in enumerate(units)
    ]

    unit_rows_aggr = _build_unit_rows(lettered_aggr)
    unit_rows_avg = _build_unit_rows(lettered_avg)

    master_keys = _sorted_master_keys(unit_rows_aggr)
    key_to_id = {k: i + 1 for i, k in enumerate(master_keys)}

    aggregated = _fuse_table(lettered_aggr, unit_rows_aggr, master_keys, key_to_id)
    averaged = _fuse_table(lettered_avg, unit_rows_avg, master_keys, key_to_id)
    reference = _fuse_ref(units, unit_rows_aggr, master_keys, key_to_id)

    # Recompute "Number in protein group" from the merged sequence lists.
    seq_counts = reference.set_index("Peptide group")[
        "All unique peptide sequences"
    ].map(_count_sequences)
    for tab in (aggregated, averaged):
        if NUM_IN_PROT in tab.columns:
            tab[NUM_IN_PROT] = tab[PEP_GROUP].map(seq_counts)

    # Sort like the single-run output (by Start only if it exists).
    sort_cols = [PROT_GROUP]
    if START in aggregated.columns:
        sort_cols.append(START)
    aggregated = aggregated.sort_values(sort_cols).reset_index(drop=True)
    averaged = averaged.sort_values(sort_cols).reset_index(drop=True)
    reference = reference.sort_values(["Protein group", "Peptide group"]).reset_index(
        drop=True
    )

    return averaged, aggregated, reference
