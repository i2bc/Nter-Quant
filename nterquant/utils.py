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

"""Accessory functions shared across the NterQuant modules: table reading,
column discovery and configuration handling.
"""

import logging
import os
import re
from itertools import combinations, compress, count
from operator import ne

import pandas as pd
import yaml

# Set up logger
logger = logging.getLogger(__name__)


def read_table(myfile: str, sep: str) -> pd.DataFrame:
    """Read a table file as dataframe"""
    logger.info("Reading %s", myfile)
    try:
        df = pd.read_csv(myfile, low_memory=False, sep=sep)
        # low_memory=False to handle DtypeWarning: mixed types in column
    except Exception:
        logger.exception("Error reading input file %s", myfile)
        raise
    logger.debug("\n%s", df.head(n=3))
    return df


def read_input_tsv(myfile: str) -> pd.DataFrame:
    """Read an input TSV and bring the intensity / sequence / protein columns first."""
    df = read_table(myfile, sep="\t")
    df = reorder_columns(df, ["light intensity", "heavy intensity"])
    df = reorder_columns(df, ["sequence", "protein$", "start", "length"])
    return df


def reorder_columns(df: pd.DataFrame, search_words: list) -> pd.DataFrame:
    """Search for columns including given search_words (case insensitive) and put them first"""
    idx = [
        bool(
            re.search(
                r"(?=(" + "|".join([s.lower() for s in search_words]) + r"))",
                st,
            )
        )
        for st in (s.lower() for s in df.columns)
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
        except Exception:
            logger.exception("Error when reading %s", config_path)
            raise
    return {}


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
