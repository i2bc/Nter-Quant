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

"""Core processing pipeline: raw TSV dataframe -> RunResult.

`process_run` implements steps 1-2 of the pipeline (light-fraction
computation, peptide grouping, aggregation) and is a verbatim port of the
v1.x `NterQuant.main` logic. The three result tables are serialized to CSV
and read back in memory (the same round-trip the old two-script workflow
did on disk), so every downstream consumer (fusing, Excel formatting,
state-file writing) sees exactly the frames v1.x wrote to disk.
"""

import datetime
import io
import logging
import math

import numpy as np
import pandas as pd

from nterquant import __version__
from nterquant.utils import find_longest_common_prefix

# Set up logger
logger = logging.getLogger(__name__)

# Version of the .ntq state file format (see nterquant.state).
STATE_FORMAT_VERSION = 1


def is_numeric_column(df: pd.DataFrame, column: str) -> bool:
    """Check if a column in a dataframe is numeric"""
    return pd.to_numeric(df[column].fillna(0), errors="coerce").notna().all()


def is_string_column(df: pd.DataFrame, column: str) -> bool:
    """Check if a column in a dataframe is string"""
    return pd.api.types.is_string_dtype(df[column].fillna(""))


def compute_ratios(df: pd.DataFrame, column_pairs: list[tuple[str]]) -> pd.DataFrame:
    """Compute ratio between column pairs of a dataframe as a/(a+b) for [(a,b)]
    If both a and b are NaN, return NaN, else replace NaN by 0
    """
    logging.info("Computing ratios...")
    ratios = pd.DataFrame()
    for l, h in column_pairs:
        if not is_numeric_column(df, l) or not is_numeric_column(df, h):
            logger.warning("Columns %s and/or %s are not numeric", l, h)
            continue
        new_name = l.split(" ")[0]
        ratios[new_name] = df[l].fillna(0) / (df[[l, h]].sum(axis=1))
    return ratios


def is_prefix(p1: str, p2: str) -> bool:
    """Check if 2 strings are substrings of each other"""
    return p2.startswith(p1) or p1.startswith(p2)


def group_sequences(df: pd.DataFrame, groupby: str, seqcol: str) -> pd.DataFrame:
    """Group dataframe by 'groupby' column and use 'seqcol' column fine tune
    the groups by matching string prefix
    """
    #    Condititions:
    #      - protein column has to match (i.e. same protein id)
    #      - identical Nter (i.e. one is a subset of the other)
    logging.info("Grouping peptides according to Nter & protein id...")
    if not is_string_column(df, seqcol):
        logger.error("Elements in column %s are not chains of characters", seqcol)
        raise ValueError(f"Elements in column {seqcol} are not chains of characters")
    if df[groupby].notna().sum() == 0:
        logger.error(
            "Cannot group peptides: column '%s' has no values (all empty).", groupby
        )
        raise ValueError(f"column '{groupby}' has no values; cannot group sequences")
    n_missing = int(df[groupby].isna().sum())
    if n_missing:
        logger.warning(
            "%d rows have no value in column '%s' and will be excluded from peptide grouping",
            n_missing,
            groupby,
        )
    # Positional arrays: `seqs[i]` == df.loc[label_i, seqcol] and
    # `group_ids[i]` mirrors groups.loc[label_i, "Peptide group"]. Using numpy
    # scalar access here instead of pandas .loc is ~orders of magnitude faster,
    # while keeping the exact same iteration order and group-numbering so the
    # output is byte-identical to the original implementation.
    npos = len(df)
    seqs = df[seqcol].to_numpy()
    group_ids = np.full(npos, np.nan, dtype=np.float64)

    groups = pd.DataFrame(index=df.index, columns=["Peptide group"])
    counter = 1
    max_print = 10
    for protein, protein_group in df.groupby(groupby):
        # positions of this protein group's rows, in the same order as their labels
        pos = df.index.get_indexer(protein_group.index).tolist()
        if len(pos) < 2:
            if counter < max_print:
                logging.debug("%s - single, groupid: %d", protein, counter)
            for i in pos:
                group_ids[i] = counter
                counter += 1
        else:
            for a in range(len(pos)):
                ia = pos[a]
                seq_a = seqs[ia]
                for b in range(a + 1, len(pos)):
                    ib = pos[b]
                    seq_b = seqs[ib]
                    if seq_b.startswith(seq_a) or seq_a.startswith(seq_b):
                        ga = group_ids[ia]
                        if not math.isnan(ga):
                            group_ids[ib] = ga
                        elif not math.isnan(group_ids[ib]):
                            group_ids[ia] = group_ids[ib]
                        else:
                            group_ids[ia] = counter
                            group_ids[ib] = counter
                            counter += 1
            for i in pos:
                if math.isnan(group_ids[i]):
                    group_ids[i] = counter
                    counter += 1
            if counter < max_print:
                logging.debug(
                    "%s - multiple with same protid %d, nb groups: %s",
                    protein,
                    len(pos),
                    len(set(group_ids[pos])),
                )
    logging.info("Found a total of %d groups", int(np.nanmax(group_ids)))
    # Mirror the original column: object dtype holding Python ints, so it is
    # serialized identically (e.g. "1" not "1.0").
    groups["Peptide group"] = [int(v) if not math.isnan(v) else v for v in group_ids]
    return groups


def aggregate_dataframe(
    df: pd.DataFrame,
    seqcol: str,
    ratiocols: list[str],
    cols2keep: list[str],
    group: str = "Peptide group",
) -> pd.DataFrame:
    """Aggregate rows of `df` per peptide group into a summary table identical in
    column names, order, values and dtypes to the former per-column ``groupby.agg``
    with ``define_aggr_dict``, but computed with compiled pandas/NumPy reductions
    (mean, count, std) that skip NaN exactly like ``.dropna()`` did.

    seqcol is used for the longest-peptide/count stats; ratiocols get Mean/SE/N;
    cols2keep are kept as a unique, comma-joined occurrence (or max if named "Start").
    """
    g = df.groupby(group)

    # Longest Peptide Sequence + Count. Longest is the sequence of max length per
    # group (first in tie, matching the original ``.str.len().idxmax()``).
    longest = df[seqcol].str.len().groupby(df[group]).idxmax()
    longest_seqs = df.loc[longest.values, seqcol]
    longest_seqs.index = longest.index
    longest_seqs.name = "Longest Peptide Sequence"
    counts = g.size().rename("Count")

    # ratio stats: mean/N/SE computed per group with NumPy reductions on the
    # non-NaN values, bit-identical to the original ``x.dropna().mean/count/std``.
    mean_df, se_df, cnt_df = _group_ratio_stats(df, ratiocols, group)

    ratio_cols: dict[str, pd.Series] = {}
    for c in ratiocols:
        ratio_cols[f"Mean {c}"] = mean_df[c]
        ratio_cols[f"SE {c}"] = se_df[c]
        ratio_cols[f"N {c}"] = cnt_df[c]
    ratio_df = pd.DataFrame(ratio_cols, index=mean_df.index)

    # cols2keep
    ck_df = pd.DataFrame(index=mean_df.index)
    for c in cols2keep:
        if c not in df.columns:
            continue
        if c.lower() == "start":
            ck_df[c] = g[c].max()
        else:
            ck_df[c] = g[c].apply(
                lambda x: ", ".join(map(str, x.unique())), include_groups=False
            )

    result = pd.concat(
        [longest_seqs.to_frame(), counts.to_frame(), ratio_df, ck_df], axis=1
    )
    result.index.name = group
    return result


def _group_ratio_stats(
    df: pd.DataFrame, ratiocols: list[str], group: str
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Per-group mean / standard-error / count over the non-NaN values of each
    ratio column, bit-identical to the original
    ``lambda x: x.dropna().mean()`` / ``x.dropna().count()`` and
    ``x.dropna().std() / np.sqrt(x.dropna().count())`` per peptide group.
    Groups are made contiguous via a stable sort of the group key; each value
    uses ``np.sum`` of the NaN-masked slice (pandas' dropna semantics), which
    differs from ``np.nansum`` in the last ulp.
    """
    if not ratiocols:
        idx = pd.unique(df[group])
        return (
            pd.DataFrame(index=idx),
            pd.DataFrame(index=idx),
            pd.DataFrame(index=idx),
        )
    d = df[group].to_numpy()
    arr = df[ratiocols].to_numpy(dtype="float64")

    order = np.argsort(d, kind="stable")
    ar = arr[order]
    ds = d[order]
    bounds = np.flatnonzero(np.concatenate(([True], ds[1:] != ds[:-1])))
    ends = np.concatenate((bounds[1:], [len(ds)]))
    n_groups = len(bounds)
    ncols = len(ratiocols)

    means = np.empty((n_groups, ncols))
    cnts = np.empty((n_groups, ncols), dtype="int64")
    ses = np.empty((n_groups, ncols))

    with np.errstate(invalid="ignore", divide="ignore"):
        for gi in range(n_groups):
            v = ar[bounds[gi] : ends[gi]]
            for ci in range(ncols):
                col = v[:, ci]
                mask = ~np.isnan(col)
                vv = col[mask]
                cnt = vv.size
                cnts[gi, ci] = cnt
                if cnt == 0:
                    means[gi, ci] = np.nan
                    ses[gi, ci] = np.nan
                    continue
                m = vv.sum() / cnt
                means[gi, ci] = m
                if cnt < 2:
                    ses[gi, ci] = np.nan  # ddof=1 std undefined
                    continue
                dev = vv - m
                ss = np.sum(dev * dev)
                ses[gi, ci] = np.sqrt(ss / (cnt - 1)) / np.sqrt(cnt)

    keys = ds[bounds]
    return (
        pd.DataFrame(means, index=keys, columns=ratiocols),
        pd.DataFrame(ses, index=keys, columns=ratiocols),
        pd.DataFrame(cnts, index=keys, columns=ratiocols),
    )


class RunResult:
    """Processed result of a single experiment.

    - averaged:   table averaged over replicates (MultiIndex columns)
    - aggregated: table aggregated over peptides (MultiIndex columns)
    - reference:  cross-reference table (flat columns)
    - meta:       self-describing metadata (see `process_run`)
    - csvs:       the CSV serialization of the 3 tables, byte-identical to the
                  loose `_avg.csv`/`_aggr.csv`/`_ref.csv` files written by v1.x
    """

    def __init__(
        self,
        averaged: pd.DataFrame,
        aggregated: pd.DataFrame,
        reference: pd.DataFrame,
        meta: dict,
        csvs: dict[str, str] | None = None,
    ) -> None:
        self.averaged = averaged
        self.aggregated = aggregated
        self.reference = reference
        self.meta = meta
        self.csvs = csvs if csvs is not None else {}


def _read_back_avg_aggr(csv_text: str) -> pd.DataFrame:
    """Read a table back exactly the way the old reformat script did."""
    return pd.read_csv(io.StringIO(csv_text), index_col=0, header=[0, 1])


def process_run(
    df: pd.DataFrame,
    protidcol: str,
    seqcol: str,
    sample_pairs: list,
    replicates: list,
    cols2keep: list | None = None,
    source_file: str = "",
    source_sha256: str = "",
) -> RunResult:
    """Run steps 1-2 of the pipeline on one raw experiment table.

    1. compute light fraction per sample pair
    2. aggregate fractions over peptide groups and over replicates

    Returns a RunResult whose tables are exactly the frames v1.x wrote to
    `{outname}_avg.csv`, `{outname}_aggr.csv` and `{outname}_ref.csv`.
    """
    n_peptides = len(df)
    n_proteins = int(df[protidcol].nunique())
    input_cols2keep = list(cols2keep) if cols2keep else []

    ####################################################
    # Step 1 - Calculate light fraction

    # calculate ratio light/(light+heavy)
    # _if light or heavy is missing, replace with 0
    # _if both are missing, leave NaN
    if cols2keep is None:
        cols2keep = []
    df_ratios = compute_ratios(df, sample_pairs)
    ratiocols = df_ratios.columns.to_list()
    df = pd.concat([df, df_ratios], axis=1)

    # Identify peptide groups
    #    Condititions:
    #      - protein column has to match (i.e. same protein id)
    #      - identical Nter (i.e. one is a subset of the other)
    df = pd.concat([df, group_sequences(df, protidcol, seqcol)], axis=1)

    # Create summary table (1 peptide group per line)
    agg_dict = {
        "Protein group": pd.NamedAgg(
            column=protidcol,
            aggfunc=lambda x: x.unique()[0],
        ),
        "Longest peptide sequence": pd.NamedAgg(
            column="Peptide Sequence",
            aggfunc=lambda x: x.loc[x.str.len().idxmax()],
        ),
        "All unique peptide sequences": pd.NamedAgg(
            column="Peptide Sequence",
            aggfunc=lambda x: ", ".join(sorted(x.unique())),
        ),
    }
    table = df.groupby(["Peptide group"]).agg(**agg_dict).reset_index()

    ####################################################
    # Step 2 - Aggregate over peptides from a same group

    # Compute stats (counts, average, std and standard error) per sample and per group
    #    Count: Number of peptides within a group (same for all sample measurements)
    #    Mean: Average over all peptides
    #    SD: Standard deviation over all peptides
    #    N: Number of non-NaN peptides within a group (not the same for all samples)
    #    SE: Standard error over all peptides (SD/sqrt(N))
    logging.info("Aggregating groups...")

    # add by default protein id and start to cols2keep
    cols2keepifpresent = [protidcol, "Start", "Gene", "Protein Description"]
    to_rm = set()
    for col in cols2keepifpresent:
        if col in df.columns:
            if col in cols2keep:
                cols2keep.remove(col)
            cols2keep.insert(0, col)
        else:
            to_rm.add(col)
    for col in to_rm:
        cols2keepifpresent.remove(col)

    if "Start" in df.columns:
        df.sort_values(
            [protidcol, "Start"],
            inplace=True,
        )
    else:
        df.sort_values(
            protidcol,
            inplace=True,
        )

    ## aggregate all aggregations in a single groupby pass (faster than many)
    logging.info("Aggregating groups in a single pass...")
    aggregated_df = aggregate_dataframe(df, seqcol, ratiocols, cols2keep).reset_index()

    for i, colname in enumerate(cols2keepifpresent):
        aggregated_df.insert(i + 1, colname, aggregated_df.pop(colname))

    if "Start" in aggregated_df.columns:
        aggregated_df.sort_values(
            [protidcol, "Start"],
            inplace=True,
        )
    else:
        aggregated_df.sort_values(
            protidcol,
            inplace=True,
        )

    # add protein group
    aggregated_df.insert(
        0,
        "Protein group",
        aggregated_df[protidcol],
    )
    logging.debug("Aggregation: ok")

    # add counts of number of unique peptide sequences within each peptide group
    aggregated_df["Number in protein group"] = aggregated_df["Peptide group"].map(
        table.set_index("Peptide group")["All unique peptide sequences"].apply(
            lambda x: len(x.split(","))
        )
    )

    # move protidcol and peptide group col to back of table
    col = aggregated_df.pop(protidcol)
    aggregated_df.insert(aggregated_df.shape[1], protidcol, col)
    col = aggregated_df.pop("Peptide group")
    aggregated_df.insert(aggregated_df.shape[1], "Peptide group", col)
    col = aggregated_df.pop("Number in protein group")
    aggregated_df.insert(1, "Number in protein group", col)

    # 3. rename columns so that we have MultiIndex columns
    logging.debug("Renaming columns...")
    label_level1_before_samples = "Protein and peptide information"
    label_level1_after_samples = "Additional information"
    new_columns = []
    initial = True
    for col in aggregated_df.columns:
        if col.startswith(("Mean ", "SD ", "SE ", "N ")):
            initial = False
            if col.startswith("N "):  # rename "N"
                new_columns.append((col.split(" ", 1)[1], "Total peptide number"))
            else:
                new_columns.append(tuple(col.split(" ", 1)[::-1]))
                # e.g. ['MW_Oct2023_Naa20_KO_RepBio1', 'SE']
        else:
            if not initial:
                new_columns.append((label_level1_after_samples, col))
            else:
                new_columns.append((label_level1_before_samples, col))
    aggregated_df.columns = pd.MultiIndex.from_tuples(new_columns)
    logging.debug("Renaming columns: ok")

    logging.info("Aggregating over replicates...")
    # create second aggregation df with replicates averaged
    idx = np.where(aggregated_df.columns.get_level_values(1) == "Mean")[0][0]
    averaged_df = aggregated_df.iloc[:, :idx]
    averaged_df.drop((label_level1_before_samples, "Count"), axis=1, inplace=True)
    for group in replicates:
        group_name = (
            find_longest_common_prefix(group[0], group[1])
            if len(group) > 1
            else group[0]
        )
        logging.info("\t- %s", group_name)
        group_name = f"{group_name}\n(N={len(group)})"
        group_columns = aggregated_df.columns[
            np.isin(aggregated_df.columns.get_level_values(0), group)
        ]
        mean_columns = group_columns[group_columns.get_level_values(1) == "Mean"]
        se_columns = group_columns[group_columns.get_level_values(1) == "SE"]
        n_columns = group_columns[
            group_columns.get_level_values(1) == "Total peptide number"
        ]

        # Calculate the mean over the "RepBio" levels for Mean, SE, and N columns
        averaged_df[(group_name, "Mean")] = aggregated_df[mean_columns].mean(axis=1)
        # weighted mean
        tmp = pd.DataFrame(
            aggregated_df[se_columns].values * aggregated_df[n_columns].values
        ).sum(axis=1, skipna=True)
        tmp.index = aggregated_df.index
        averaged_df[(group_name, "SE")] = tmp
        del tmp
        denominator = pd.DataFrame(
            ~aggregated_df[se_columns].isna().values * aggregated_df[n_columns].values
        ).sum(axis=1)
        denominator.index = averaged_df.index
        averaged_df[(group_name, "SE")] = averaged_df[(group_name, "SE")] / denominator
        del denominator
        arrays = aggregated_df[mean_columns].to_numpy()
        n_valid = np.sum(~np.isnan(arrays), axis=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            row_std = np.nanstd(arrays, axis=1, ddof=1)
            alternate_se = row_std / np.sqrt(n_valid)
        alternate_se = pd.Series(
            alternate_se, index=averaged_df.index
        )  # object column, matches row-wise pd result
        averaged_df[(group_name, "SE")] = averaged_df[(group_name, "SE")].fillna(
            alternate_se
        )
        averaged_df[(group_name, "N values")] = aggregated_df[mean_columns].count(
            axis=1
        )
        averaged_df[(group_name, "Total peptide number")] = aggregated_df[
            n_columns
        ].sum(axis=1)
    averaged_df = pd.concat(
        [
            averaged_df,
            aggregated_df.iloc[
                :,
                np.where(
                    aggregated_df.columns.get_level_values(0)
                    == label_level1_after_samples
                )[0],
            ],
        ],
        axis=1,
    )

    ####################################################
    # Serialize & read back (mirrors the v1.x CSV round-trip)

    csv_avg = averaged_df.to_csv()
    csv_aggr = aggregated_df.to_csv()
    csv_ref = table.to_csv()
    averaged = _read_back_avg_aggr(csv_avg)
    aggregated = _read_back_avg_aggr(csv_aggr)
    reference = pd.read_csv(io.StringIO(csv_ref), index_col=0, header=0)

    meta = {
        "format_version": STATE_FORMAT_VERSION,
        "tool_version": __version__ or "unknown",
        "source_file": source_file,
        "source_sha256": source_sha256,
        "seqcol": seqcol,
        "protidcol": protidcol,
        "cols2keep": input_cols2keep,
        "sample_pairs": [list(p) for p in sample_pairs],
        "replicates": [list(r) for r in replicates],
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "n_peptides": n_peptides,
        "n_proteins": n_proteins,
        "n_peptide_groups": len(table),
    }
    logging.info(
        "Processed %s: %d peptides, %d proteins, %d peptide groups",
        source_file or "<dataframe>",
        n_peptides,
        n_proteins,
        len(table),
    )
    return RunResult(
        averaged=averaged,
        aggregated=aggregated,
        reference=reference,
        meta=meta,
        csvs={"avg": csv_avg, "aggr": csv_aggr, "ref": csv_ref},
    )
