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

"""
Accessory function within the MassSpec project
"""

import os
import logging
import argparse
import math
import re
import sys
from itertools import combinations, compress, count
from operator import ne
import tkinter as tk
import numpy as np
import yaml
import pandas as pd

# import custom modules
import gui

# Set up logger
logger = logging.getLogger(__name__)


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
    # Positional arrays: `seqs[i]` == df.loc[label_i, seqcol] and
    # `group_ids[i]` mirrors groups.loc[label_i, "Peptide group"]. Using numpy
    # scalar access here instead of pandas .loc is ~orders of magnitude faster,
    # while keeping the exact same iteration order and group-numbering so the
    # output is byte-identical to the original implementation.
    npos = len(df)
    seqs = df[seqcol].to_numpy()
    seq_pos = df.index.values  # parallel position <-> label mapping (ordering)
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


def get_elements_with_suffix(element_list: list[str], suffixes: list[str]) -> list[str]:
    """Identify all elements in a list matching any of the suffixes provided"""
    samples = [s for s in element_list if any(map(s.endswith, suffixes))]
    return samples


def longest_common_prefix(str1: str, str2: str) -> str:
    """Function to find the longest common prefix between two strings"""
    str1 = str1.lower()
    str2 = str2.lower()
    i = 0
    while i < len(str1) and i < len(str2) and str1[i] == str2[i]:
        i += 1
    return str1[:i]


def find_best_matching_pairs(
    element_list: list[str], min_nb_match: int = 0
) -> list[tuple[str]]:
    """Function to find the best matching pairs within a list of strings"""
    logger.debug(
        "Trying to pairwise match these elements:\n%s", ", ".join(element_list)
    )
    pairwise_matches = []
    for i, j in combinations(element_list, 2):
        common_prefix = longest_common_prefix(i, j)
        pairwise_matches.append((i, j, common_prefix, len(common_prefix)))
    pairwise_matches.sort(key=lambda x: x[3], reverse=True)
    already_attributed = set()
    pairs = []
    for match in pairwise_matches:
        if match[3] <= min_nb_match:
            continue
        if match[0] in already_attributed or match[1] in already_attributed:
            continue
        pairs.append((match[0], match[1]))
        already_attributed.add(match[0])
        already_attributed.add(match[1])
    logger.debug("Matched elements:\n%s", ", ".join([" + ".join(p) for p in pairs]))
    logger.debug(
        "Unmatched elements:\n%s",
        ", ".join(set(element_list).difference(already_attributed)),
    )
    return pairs


#### Functions to read input #####


def read_table(myfile: str, sep: str) -> pd.DataFrame:
    """Read a table file as dataframe"""
    logger.info("Reading %s", myfile)
    try:
        df = pd.read_csv(myfile, low_memory=False, sep=sep)
        # low_memory=False to handle DtypeWarning: mixed types in column
    except:
        logger.exception("Error reading input file %s", myfile)
        raise
    logger.debug("\n%s", df.head(n=3))
    return df


def reorder_columns(df: pd.DataFrame, search_words: list) -> pd.DataFrame:
    """Search for columns including given search_words (case insensitive) and put them first"""
    idx = [
        bool(
            re.search(
                r"(?=("
                + "|".join(list(map(lambda s: s.lower(), search_words)))
                + r"))",
                st,
            )
        )
        for st in map(lambda s: s.lower(), df.columns)
    ]

    for i, colname in enumerate(df.columns[idx]):
        df.insert(i, colname, df.pop(colname))
    return df


def read_config_file(config_path: str = "config.yaml") -> dict:
    """Reads the configuration file if it exists."""
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as file:
                return yaml.safe_load(file)
        except:
            logger.exception("Error when reading %s", config_path)
            raise
    return {}


def parse_cli_args() -> argparse.Namespace:
    """Parse command line arguments."""

    parser = argparse.ArgumentParser(
        description=os.path.abspath(__file__)
        + " [-i /path/to/combined_ion_label_quant.tsv -o /path/to/outdir]"
    )
    parser.add_argument(
        "-i", "--input_file", type=str, help="Input file path", default=None
    )
    parser.add_argument(
        "-o", "--outdir", type=str, help="Output directory path", default=None
    )

    return parser.parse_args()


def run_gui() -> dict:
    """Display GUI to get missing inputs from the user."""
    root = tk.Tk()
    root.title("Nta-Quant")

    # source: Matt Gregory, Alex Peters on StackOverflow
    # (https://stackoverflow.com/questions/111155/how-do-i-handle-the-window-close-event-in-tkinter)
    def on_closing():
        if tk.messagebox.askokcancel("Quit", "Do you want to quit?"):
            root.destroy()
            sys.exit()

    app = gui.ColumnSelectorApp(root)
    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()

    info = {}
    info["df"] = app.df
    info["seqcol"] = app.seq_column
    info["protidcol"] = app.protid_column
    info["cols2keep"] = app.columns_to_keep
    info["sample_pairs"] = app.pairs
    info["replicates"] = app.replicates
    info["outdir"] = app.output_path
    info["outname"] = app.output_name

    return info


def find_longest_common_prefix(chain1: str, chain2: str) -> str:
    """Find longest common prefix of 2 strings"""
    if chain1 != chain2:
        return chain1[: next(compress(count(), map(ne, chain1, chain2)))]
    else:
        return chain1


def find_replicates(column_pairs: list[list[str]]) -> list[list]:
    """Find replicates within column pairs, we assume that the
    basename is the string before the first space
    """
    # assuming replicate names are identical except for number at end
    logger.debug("finding replicates from %s", column_pairs)
    matchup = {}
    for p1, p2 in column_pairs:
        logger.debug("   %s %s", p1.split(" ")[0], p2.split(" ")[0])
        common_name = find_longest_common_prefix(
            p1.split(" ")[0], p2.split(" ")[0]
        ).strip()
        res = re.search(r"^(.*\D)[\d]+$", common_name)
        if res:
            if res.groups(0)[0] not in matchup:
                matchup[res.groups(0)[0]] = []
            matchup[res.groups(0)[0]].append(common_name)
        else:
            matchup[common_name] = [common_name]
    return list(matchup.values())


def get_input() -> dict:
    """Fetch and read input from multiple sources, priority order CLI > config > GUI"""
    config = read_config_file("config.yaml")
    args = parse_cli_args()
    # CLI > config > GUI
    input_file = args.input_file or (
        config and config.get("input_file")
    )  # Prefer CLI args over config
    outdir = (
        args.outdir or (config and config.get("outdir")) or "results/"
    )  # Prefer CLI args over config
    outname = (
        outdir or (config and config.get("outname")) or "combined_ion_label_quant"
    )  # Prefer CLI args over config

    if not input_file or not os.path.exists(input_file):
        info = run_gui()
    else:
        df = read_table(input_file, sep="\t")
        if not config.get("sample_pairs"):
            sample_col_suffixes = ["Light Intensity", "Heavy Intensity"]
            samples = get_elements_with_suffix(
                df.columns.to_list(), sample_col_suffixes
            )
            config["sample_pairs"] = find_best_matching_pairs(samples, min_nb_match=0)
        if not config.get("replicates"):
            # assuming replicate names are identical except for number at end
            config["replicates"] = find_replicates(config.get("sample_pairs"))
        info = {}
        info["df"] = df
        for k, v in config.items():
            if k != "columns" and not info.get(k):
                info[k] = v
            if k == "columns":
                for kk, v2 in v.items():
                    if not info.get(kk):
                        info[kk] = v2

    # check important args are specified
    if (
        not info.get("seqcol")
        or not info.get("protidcol")
        or not info.get("sample_pairs")
    ):
        logger.debug("info:\n%s", "\n".join([f"{k}: {v}" for k, v in info.items()]))
        logger.error(
            "Missing information. Not enough information to proceed."
            + "Missing seqcol, protidcol or sample_pairs"
        )
        raise ValueError("Missing information")

    # check output is specified
    if not info.get("outdir"):
        info["outdir"] = outdir

    if not os.path.exists(info["outdir"]):
        os.makedirs(info["outdir"], exist_ok=True)

    # check output name is specified
    if not info.get("outname"):
        info["outname"] = outname

    # check if columns are in df:
    if info.get("seqcol") not in info.get("df").columns:
        logger.debug("seqcol '%s' not found in tsv column headers", info.get("seqcol"))
        logger.error(
            "Wrong sequence column name given. Not enough information to proceed."
        )
        raise ValueError(f"'{info.get('seqcol')}' not found in input file headers")
    if info.get("protidcol") not in info.get("df").columns:
        logger.debug(
            "protidcol '%s' not found in tsv column headers", info.get("protidcol")
        )
        logger.error(
            "Wrong protein id column name given. Not enough information to proceed."
        )
        raise ValueError(f"'{info.get('protidcol')}' not found in input file headers")
    for col in info.get("cols2keep", []):
        if col not in info.get("df").columns:
            info.get("cols2keep").remove(col)
            logger.warning(
                "column '%s' not found in tsv column headers, ignoring it", col
            )
    for col1, col2 in info.get("sample_pairs", []):
        if col1 not in info.get("df").columns or col2 not in info.get("df").columns:
            info.get("sample_pairs").remove([col1, col2])
            logger.warning(
                "column pair '%s','%s' not found in tsv column headers, ignoring them",
                col1,
                col2,
            )
    return info
