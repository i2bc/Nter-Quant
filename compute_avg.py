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
This is the main script of the MassSpec project.

Usage:
`python3 this_script.py -h` for details
arguments can be passed direcly:
- via CLI at execution
- via GUI if input isn't given

Requirements:
- python3 (tested with v3.12)
- pandas (tested with v2.2.3)
- numpy (tested with v2.1.3)
"""

import os
import time
import logging
import numpy as np
import pandas as pd
import colorlog
import openpyxl
from openpyxl.styles import Border, Side, NamedStyle

# import custom modules
import utils

try:
    from version import __version__
except:
    __version__ = None

# change logger level here: DEBUG, INFO, WARNING, ERROR, CRITICAL
LOGLEVEL = logging.INFO

formatter = colorlog.ColoredFormatter(
    "%(log_color)s%(levelname)-8s%(reset)s %(message)s",
    datefmt=None,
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

# Set up logger
logging.basicConfig(
    level=LOGLEVEL,
    format="[%(asctime)s] %(levelname)s :: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[stream_handler],
)

# Now, add a file handler manually
file_handler = logging.FileHandler("execution_history.log", mode="w")
file_handler.setLevel(LOGLEVEL)
file_handler.setFormatter(
    logging.Formatter("[%(asctime)s] %(levelname)s :: %(message)s", "%Y-%m-%d %H:%M:%S")
)

# Add the file handler to the root logger
logging.getLogger().addHandler(file_handler)
logging.info("Running version: %s", __version__)


def main(
    df: pd.DataFrame,
    outdir: str,
    protidcol: str,
    seqcol: str,
    sample_pairs: list,
    replicates: list,
    cols2keep: list = [],
) -> None:
    """Main function of this script. Runs 3 main steps:
    1. compute light fraction
    2. aggregate fractions over peptide groups
    3. save results as files within outdir
    """

    ####################################################
    # Step 1 - Calculate light fraction

    # calculate ratio light/(light+heavy)
    # _if light or heavy is missing, replace with 0
    # _if both are missing, leave NaN
    df_ratios = utils.compute_ratios(df, sample_pairs)
    ratiocols = df_ratios.columns.to_list()
    df = pd.concat([df, df_ratios], axis=1)

    ####################################################
    # Step 2 - Aggregate over peptides from a same group

    # 1. Identify peptide groups
    #    Condititions:
    #      - protein column has to match (i.e. same protein id)
    #      - identical Nter (i.e. one is a subset of the other)
    df = pd.concat([df, utils.group_sequences(df, protidcol, seqcol)], axis=1)

    # 2. Compute stats (counts, average, std and standard error) per sample and per group
    #    Count: Number of peptides within a group (same for all sample measurements)
    #    Mean: Average over all peptides
    #    SD: Standard deviation over all peptides
    #    N: Number of non-NaN peptides within a group (not the same for all samples)
    #    SE: Standard error over all peptides (SD/sqrt(N))
    logging.info("Aggregating groups...")

    # add by default protein id and start to cols2keep
    cols2keepifpresent = ["Protein", "Start"]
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

    agg_dict = utils.define_aggr_dict(seqcol, ratiocols, cols2keep)

    aggregated_df = (
        df.groupby(["Group"]).agg(**agg_dict).reset_index().set_index("Group")
    )
    for i, colname in enumerate(cols2keepifpresent):
        aggregated_df.insert(i + 2, colname, aggregated_df.pop(colname))

    logging.debug("Aggregation: ok")

    # 3. rename columns so that we have MultiIndex columns
    logging.debug("Renaming columns...")
    new_columns = []
    initial = True
    for col in aggregated_df.columns:
        if (
            col.startswith("Mean ")
            or col.startswith("SD ")
            or col.startswith("SE ")
            or col.startswith("N ")
        ):
            initial = False
            new_columns.append(tuple(col.split(" ", 1)[::-1]))
            # e.g. ['MW_Oct2023_Naa20_KO_RepBio1', 'SE']
        else:
            if not initial:
                new_columns.append(("Other information", col))
            else:
                new_columns.append(("", col))
    aggregated_df.columns = pd.MultiIndex.from_tuples(new_columns)
    logging.debug("Renaming columns: ok")

    # create second aggregation df with replicates averaged
    idx = np.where(aggregated_df.columns.get_level_values(1) == "Mean")[0][0]
    averaged_df = aggregated_df.iloc[:, :idx]
    for group in replicates:
        group_name = (
            utils.find_longest_common_prefix(group[0], group[1])
            if len(group) > 1
            else group[0]
        )
        group_name = f"{group_name} N={len(group)}"
        group_columns = aggregated_df.columns[
            np.isin(aggregated_df.columns.get_level_values(0), group)
        ]
        mean_columns = group_columns[group_columns.get_level_values(1) == "Mean"]
        se_columns = group_columns[group_columns.get_level_values(1) == "SE"]
        n_columns = group_columns[group_columns.get_level_values(1) == "N"]

        # Calculate the mean over the "RepBio" levels for Mean, SE, and N columns
        averaged_df[(group_name, "Mean (avg)")] = aggregated_df[mean_columns].mean(
            axis=1
        )
        averaged_df[(group_name, "SE (avg)")] = aggregated_df[se_columns].mean(axis=1)
        averaged_df[(group_name, "N (tot)")] = aggregated_df[n_columns].sum(axis=1)
    averaged_df = pd.concat(
        [
            averaged_df,
            aggregated_df.iloc[
                :,
                np.where(
                    aggregated_df.columns.get_level_values(0) == "Other information"
                )[0],
            ],
        ],
        axis=1,
    )

    ####################################################
    # Step 3 - Write results to file

    os.makedirs(outdir, exist_ok=True)

    # put interesting columns first
    important_columns = (
        ["Group"] + cols2keep + ratiocols + [pp for p in sample_pairs for pp in p]
    )
    for i, colname in enumerate(important_columns):
        df.insert(i, colname, df.pop(colname))
    logging.debug("Reorder columns: ok")

    logging.info("Writing to files...")
    df.to_csv(
        os.path.join(outdir, "combined_ion_label_quant.tsv"), sep="\t", index=False
    )

    # sample columns are  groups of 4
    # detect idx of sample columns
    mean_columns = []
    se_columns = []
    n_columns = []
    for group in aggregated_df.columns.get_level_values(0).unique():
        try:
            col_idx = aggregated_df.columns.get_loc((group, "Mean"))
            mean_columns.append(col_idx)
        except KeyError:
            pass
        try:
            col_idx = aggregated_df.columns.get_loc((group, "SE"))
            se_columns.append(col_idx)
        except KeyError:
            pass
        try:
            col_idx = aggregated_df.columns.get_loc((group, "N"))
            n_columns.append(col_idx)
        except KeyError:
            pass
    last_sampl_col = max(n_columns)

    thick_side = Side(border_style="thick", color="000000")
    thin_side = Side(border_style="thin", color="000000")
    thick_border_header = Border(
        left=thick_side, right=thin_side, bottom=thin_side, top=thin_side
    )
    thick_border_cell = Border(left=thick_side)
    percentage_style = NamedStyle(name="percentage_style", number_format="0.0%")
    int_style = NamedStyle(name="int_style", number_format="0")

    with pd.ExcelWriter(
        os.path.join(outdir, "combined_ion_label_quant_aggr.xlsx"),
    ) as writer:
        aggregated_df.to_excel(writer, index=1, sheet_name="Aggregated_scores")

        worksheet = writer.book["Aggregated_scores"]
        for r in range(1, 4):
            for col in mean_columns:
                cell = worksheet.cell(row=r, column=col + 2)
                # +1 because of index, +1 because count starts at 1
                cell.border = thick_border_header

            # thick border for last column in sample columns
            cell = worksheet.cell(
                row=r, column=last_sampl_col + 3
            )  # +3 (index + start @1 + left border of column that comes after)
            cell.border = thick_border_header

        for r in range(3, len(aggregated_df) + 4):
            # len(df) + 1 = total num of elements with +1 because range excludes the last element,
            # except that in excel, headers also count in the number of rows,
            # we have multiheader of 2 levels for cols
            # + a header of index which takes up a third line
            # so => +3
            for col in mean_columns:
                cell = worksheet.cell(row=r, column=col + 2)
                # +1 because of index, +1 because count starts at 1
                cell.style = percentage_style
                cell.border = thick_border_cell
            for col in se_columns:
                cell = worksheet.cell(row=r, column=col + 2)
                cell.style = percentage_style
            for col in n_columns:
                cell = worksheet.cell(row=r, column=col + 2)
                cell.style = int_style

            # thick border for last column in sample columns
            cell = worksheet.cell(row=r, column=last_sampl_col + 3)
            # +3 (index + start @1 + left border of column that comes *after*)
            cell.border = thick_border_cell

    ### write averaged output
    logging.debug("averaged dataframe column types:\n%s", averaged_df.dtypes)
    # detect idx of sample columns
    mean_columns = []
    se_columns = []
    n_columns = []
    for group in averaged_df.columns.get_level_values(0).unique():
        try:
            col_idx = averaged_df.columns.get_loc((group, "Mean (avg)"))
            mean_columns.append(col_idx)
        except KeyError:
            pass
        try:
            col_idx = averaged_df.columns.get_loc((group, "SE (avg)"))
            se_columns.append(col_idx)
        except KeyError:
            pass
        try:
            col_idx = averaged_df.columns.get_loc((group, "N (tot)"))
            n_columns.append(col_idx)
        except KeyError:
            pass
    last_sampl_col = max(n_columns)

    with pd.ExcelWriter(
        os.path.join(outdir, "combined_ion_label_quant_avgrep.xlsx"),
    ) as writer:
        averaged_df.to_excel(writer, index=1, sheet_name="Averaged_replicates")

        worksheet = writer.book["Averaged_replicates"]
        for r in range(1, 4):
            for col in mean_columns:
                cell = worksheet.cell(row=r, column=col + 2)
                # +1 because of index, +1 because count starts at 1
                cell.border = thick_border_header

            # thick border for last column in sample columns
            cell = worksheet.cell(
                row=r, column=last_sampl_col + 3
            )  # +3 (index + start @1 + left border of column that comes after)
            cell.border = thick_border_header

        for r in range(3, len(averaged_df) + 4):
            # len(df) + 1 = total num of elements with +1 because range excludes the last element,
            # except that in excel, headers also count in the number of rows,
            # we have multiheader of 2 levels for cols
            # + a header of index which takes up a third line
            # so => +3
            for col in mean_columns:
                cell = worksheet.cell(row=r, column=col + 2)
                # +1 because of index, +1 because count starts at 1
                cell.style = percentage_style
                cell.border = thick_border_cell

            for col in se_columns:
                cell = worksheet.cell(row=r, column=col + 2)
                cell.style = percentage_style

            # thick border for last column in sample columns
            cell = worksheet.cell(row=r, column=last_sampl_col + 3)
            # +3 (index + start @1 + left border of column that comes *after*)
            cell.border = thick_border_cell

    logging.info("Done!")


if __name__ == "__main__":

    try:
        info = utils.get_input()
        main(
            info.get("df"),
            info.get("outdir"),
            info.get("protidcol"),
            info.get("seqcol"),
            info.get("sample_pairs"),
            info.get("replicates"),
            cols2keep=info.get("cols2keep"),
        )

    except:
        logging.exception("Something went wrong...")
        time.sleep(30)
        raise
