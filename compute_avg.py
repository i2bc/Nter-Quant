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
import pandas as pd
import openpyxl
from openpyxl.styles import Border, Side, NamedStyle

# import custom modules
import utils

# Set up logger
# change logger level here: DEBUG, INFO, WARNING, ERROR, CRITICAL
logging.basicConfig(
    level=logging.DEBUG,
    format="[%(asctime)s] %(levelname)s :: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[logging.StreamHandler()],  # This writes logs to the console
)

# Now, add a file handler manually
file_handler = logging.FileHandler("execution_history.log", mode="w")
file_handler.setLevel(logging.DEBUG)  # Set the file handler to DEBUG level as well
file_handler.setFormatter(
    logging.Formatter("[%(asctime)s] %(levelname)s :: %(message)s", "%Y-%m-%d %H:%M:%S")
)

# Add the file handler to the root logger
logging.getLogger().addHandler(file_handler)


def main(
    df: pd.DataFrame,
    outdir: str,
    protidcol: str,
    seqcol: str,
    sample_pairs: list,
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

    agg_dict = utils.define_aggr_dict(seqcol, ratiocols, cols2keep)

    aggregated_df = (
        df.groupby(["Group"]).agg(**agg_dict).reset_index().set_index("Group")
    )

    for col in aggregated_df.columns:
        if col.startswith("SD "):
            aggregated_df.drop([col], axis=1, inplace=True)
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

    logging.debug(
        "mean_columns: %s, %s", mean_columns, aggregated_df.columns[mean_columns]
    )
    logging.debug("se_columns: %s, %s", se_columns, aggregated_df.columns[se_columns])
    thick_border = Border(left=Side(border_style="thick", color="000000"))
    percentage_style = NamedStyle(name="percentage_style", number_format="0.00%")
    float_style = NamedStyle(name="float_style", number_format="0.00")

    with pd.ExcelWriter(
        os.path.join(outdir, "combined_ion_label_quant_aggr.xlsx"),
    ) as writer:
        aggregated_df.to_excel(writer, index=1, sheet_name="Aggregated_scores")

        # Access the openpyxl workbook and worksheet
        workbook = writer.book
        worksheet = workbook["Aggregated_scores"]

        for row in range(3, len(aggregated_df) + 1 + 3):
            # len(df) + 1 = total num of elements with +1 because range excludes the last element,
            # except that in excel, headers also count in the number of rows,
            # we have multiheader of 2 levels for cols
            # + a header of index which takes up a third line
            # so => +3
            for col in mean_columns:
                cell = worksheet.cell(
                    row=row, column=col + 1 + 1
                )  # +1 because of index, +1 because count starts at 1
                cell.border = thick_border
                cell.style = percentage_style
                logging.debug("cell avg: %s, %s", cell.style, cell.border)
            for col in se_columns:
                cell = worksheet.cell(row=row, column=col + 1 + 1)
                cell.style = float_style
                logging.debug("cell se: %s", cell.style)

    # aggregated_df.to_excel(
    #     os.path.join(outdir, "combined_ion_label_quant_aggr.xlsx"),
    #     float_format="%.2f",
    #     merge_cells=True,
    #     engine="openpyxl",
    # )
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
            cols2keep=info.get("cols2keep"),
        )

    except:
        logging.exception("Something went wrong...")
        # time.sleep(30)
        raise
