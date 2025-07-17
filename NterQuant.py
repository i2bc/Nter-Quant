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
This is the main script of the MassSpec project NterQuant.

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
import datetime
import numpy as np
import pandas as pd
import colorlog
import openpyxl
from openpyxl.styles import (
    Border,
    Side,
    NamedStyle,
    Alignment,
    Font,
    PatternFill,
    Color,
)

# import custom modules
import utils

try:
    from version import __version__
except:
    __version__ = None

# change logger level here: DEBUG, INFO, WARNING, ERROR, CRITICAL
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
logging.info(
    "Running Nter-Quant - Copyright (c) 2024 I2BC (https://www.i2bc.paris-saclay.fr/) - GPL v3 License"
)
logging.info(
    "For more informatin about this programme, please visit: https://forge.i2bc.paris-saclay.fr/redmine/projects/nta-quant/wiki"
)
logging.info("Running version: %s", __version__)


def add_to_cell(cell, **kwargs):
    for k, v in kwargs.items():
        if k == "border":
            newparams = {}
            for param in cell.border.__dict__.keys():
                if param in v:
                    newparams[param] = v[param]
                else:
                    newparams[param] = eval(f"cell.border.{param}")
            cell.border = Border(**newparams)
        if k == "alignment":
            newparams = {}
            for param in cell.alignment.__dict__.keys():
                if param in v:
                    newparams[param] = v[param]
                else:
                    newparams[param] = eval(f"cell.alignment.{param}")
            cell.alignment = Alignment(**newparams)
        if k == "number_format":
            cell.number_format = v
        if k == "font":
            newparams = {}
            for param in cell.font.__dict__.keys():
                if param in v:
                    newparams[param] = v[param]
                else:
                    newparams[param] = eval(f"cell.font.{param}")
            cell.font = Font(**newparams)
        if k == "fill":
            cell.fill = PatternFill(**v)
            # "ffffa07a" = 100% lightred, first 2 ff = 100%
            # see https://stackoverflow.com/questions/23201134/transparent-argb-hex-value#answer-28481374 for full table


def write_header(ws: openpyxl.worksheet.worksheet, columns: list) -> None:
    """
    write header of a dataframe given as list
    (or list of lists if multilevel) into a worksheet
    """
    if isinstance(columns[0], list) or isinstance(columns[0], tuple):
        columns = list(zip(*columns))
    else:
        columns = [columns]
    # write headers:
    for r, header in enumerate(columns, start=1):
        mem = header[0]
        mem_idx = 1
        for c, h in enumerate(list(header) + [None], start=1):
            if h is not None:
                cell = ws.cell(row=r, column=c, value=h)
                add_to_cell(
                    cell,
                    alignment={
                        "horizontal": "center",
                        "wrap_text": True,
                        "wrapText": True,
                    },
                    font={"b": True},
                    border={
                        k: Side(border_style="thin", color="000000")
                        for k in ["bottom", "left", "right", "top"]
                    },
                )
                if r == len(columns):
                    add_to_cell(
                        cell,
                        border={"bottom": Side(border_style="thick", color="000000")},
                    )
            if h != mem:
                if c - 1 - mem_idx > 1:
                    start_coord = ws.cell(row=r, column=mem_idx).coordinate
                    end_coord = ws.cell(row=r, column=c - 1).coordinate
                    ws.merge_cells(f"{start_coord}:{end_coord}")
                mem = h
                mem_idx = c


def write_content(
    ws, df, column_types: dict = {}, merge_columns: list[int] = []
) -> None:
    """
    write content of dataframe into a worksheet
    column_types should be within the following:
    - int, float, str, percentage
    merge_first_column: bool, merge cells within the first column that are identical
    """
    skip = 1
    if isinstance(df.columns, pd.MultiIndex):
        skip = df.columns.nlevels

    for column in df.columns:
        if column not in column_types:
            column_types[column] = {
                "i": "int",
                "u": "int",
                "f": "float",
                "c": "float",
            }.get(df[column].dtypes.kind, "str")

    # Write the DataFrame values to the Excel file starting from row 3
    merge_counter = 0
    merge_colours = [
        Color(rgb="D9B1B1B1"),  # 85% lightgrey
        Color(rgb="D9DDDDDD"),  # 85% lightergrey
    ]
    to_merge = []
    for c, col in enumerate(df.columns, start=1):
        if isinstance(col, list) or isinstance(col, tuple):
            max_width = len(col[-1])
        else:
            max_width = len(col)
        mem_idx = 1 + skip
        mem = df[col].iloc[0]
        for r, value in enumerate(list(df[col]) + [None], start=1 + skip):
            if value is not None:
                cell = ws.cell(row=r, column=c, value=value)
                if column_types.get(col) == "float":
                    max_width = max(max_width, len(f"{value:.2f}"))
                    add_to_cell(
                        cell, alignment={"horizontal": "center"}, number_format="0.00"
                    )
                elif column_types.get(col) == "int":
                    max_width = max(max_width, len(f"{value:.0f}"))
                    add_to_cell(
                        cell, alignment={"horizontal": "center"}, number_format="0"
                    )
                elif column_types.get(col) == "percentage":
                    max_width = max(max_width, len(f"{value:.2f}%"))
                    add_to_cell(
                        cell, alignment={"horizontal": "center"}, number_format="0.0%"
                    )
                else:
                    max_width = max(max_width, len(f"{value}"))
                if c == 1:
                    add_to_cell(cell, font={"b": True})
            if c in merge_columns:
                if c == merge_columns[0]:
                    if value != mem:
                        if r - mem_idx > 1:
                            merge_counter += 1
                            start_coord = ws.cell(row=mem_idx, column=c).coordinate
                            end_coord = ws.cell(row=r - 1, column=c).coordinate
                            ws.merge_cells(f"{start_coord}:{end_coord}")
                            cell = ws.cell(row=mem_idx, column=c)
                            add_to_cell(
                                cell,
                                alignment={"vertical": "center"},
                                fill={
                                    "fgColor": merge_colours[merge_counter % 2],
                                    "fill_type": "solid",
                                },
                            )
                            to_merge.append((mem_idx, r - 1))
                        mem = value
                        mem_idx = r
        if len(merge_columns) > 1 and c in merge_columns[1:]:
            for r1, r2 in to_merge:
                start_coord = ws.cell(row=r1, column=c).coordinate
                end_coord = ws.cell(row=r2, column=c).coordinate
                ws.merge_cells(f"{start_coord}:{end_coord}")
                cell = ws.cell(row=r1, column=c)
                add_to_cell(
                    cell,
                    alignment={"vertical": "center"},
                    # fill={
                    #     "fgColor": merge_colours[merge_counter % 2],
                    #     "fill_type": "solid",
                    # },
                )
            # adjust column width
        ws.column_dimensions[cell.column_letter].width = max_width + 2


def main(
    df: pd.DataFrame,
    outdir: str,
    outname: str,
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

    agg_dict = utils.define_aggr_dict(seqcol, ratiocols, cols2keep)

    ## OPTION 1: aggregate all at once
    # aggregated_df = (
    #     df.groupby(["Peptide group"])
    #     .agg(**agg_dict)
    #     .reset_index()  # .set_index("Group")
    # )

    ## OPTION 2: aggregate progressively - maybe it takes up less RAM
    to_aggr = []
    for k, v in agg_dict.items():
        logging.info("\t- %s", k)
        to_aggr.append(df.groupby(["Peptide group"]).agg(**{k: v}))
    aggregated_df = pd.concat(to_aggr, axis=1).reset_index()
    del to_aggr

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

    # add counts of number of lines with each protein id
    counts = aggregated_df[protidcol].value_counts()
    aggregated_df["Number in protein group"] = aggregated_df[protidcol].map(counts)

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
        if (
            col.startswith("Mean ")
            or col.startswith("SD ")
            or col.startswith("SE ")
            or col.startswith("N ")
        ):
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
            utils.find_longest_common_prefix(group[0], group[1])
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
        # averaged_df[(group_name, "SE")] = aggregated_df[se_columns].mean(axis=1)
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
        alternate_se = aggregated_df[mean_columns].apply(
            lambda x: x.dropna().std() / np.sqrt(x.dropna().count()), axis=1
        )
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
    # Step 3 - Write results to file

    os.makedirs(outdir, exist_ok=True)

    # put interesting columns first
    important_columns = (
        cols2keepifpresent
        + list(set(cols2keep).difference(cols2keepifpresent))
        + ratiocols
        + [pp for p in sample_pairs for pp in p]
    )
    for i, colname in enumerate(important_columns):
        df.insert(i, colname, df.pop(colname))
    logging.debug("Reorder columns: ok")
    logging.info("Writing results to output...")
    wb = openpyxl.Workbook()

    # avg sheet
    column_types = dict(
        [(col, "percentage") for col in averaged_df.columns if col[1] in ["SE", "Mean"]]
        + [
            (col, "int")
            for col in averaged_df.columns
            if col[1] == "Total peptide number"
        ]
    )
    ws = wb.create_sheet(title="Averaged over replicates")
    write_header(ws, averaged_df.columns.tolist())
    try:
        idx = [
            1,
            averaged_df.columns.get_level_values(1).get_loc("Gene") + 1,
            averaged_df.columns.get_level_values(1).get_loc("Protein Description") + 1,
            averaged_df.columns.get_level_values(1).get_loc("Number in protein group")
            + 1,
        ]
    except:
        idx = [1]
    write_content(
        ws,
        averaged_df,
        column_types=column_types,
        merge_columns=idx,
    )

    # handle bipolar behaviour of get_loc (1 vs multiple matches)
    loc = averaged_df.columns.get_level_values(1).get_loc("Mean")
    if isinstance(loc, int):
        col_lst_mean = [loc]
        col_lst_tot = [
            averaged_df.columns.get_level_values(1).get_loc("Total peptide number") + 1
        ]
    else:
        col_lst_mean = np.where(loc)[0]
        col_lst_tot = (
            np.where(
                averaged_df.columns.get_level_values(1).get_loc("Total peptide number")
            )[0][-1:]
            + 1
        )
    separator_columns = np.concat([col_lst_mean, col_lst_tot])
    for c, col in enumerate(ws.columns):
        if c in separator_columns:
            for cell in col:
                add_to_cell(
                    cell, border={"left": Side(border_style="thick", color="000000")}
                )
    logging.info("...average over replicates done!")

    # aggr sheet
    column_types = dict(
        [
            (col, "percentage")
            for col in aggregated_df.columns
            if col[1] in ["SE", "Mean"]
        ]
        + [
            (col, "int")
            for col in averaged_df.columns
            if col[1] == "Total peptide number"
        ]
    )
    ws = wb.create_sheet(title="Aggregated intensities")
    write_header(ws, aggregated_df.columns.tolist())
    try:
        idx = [
            1,
            aggregated_df.columns.get_level_values(1).get_loc("Gene") + 1,
            aggregated_df.columns.get_level_values(1).get_loc("Protein Description")
            + 1,
            aggregated_df.columns.get_level_values(1).get_loc("Number in protein group")
            + 1,
        ]
    except Exception as e:
        logging.debug("%s", e)
        idx = [1]
    write_content(ws, aggregated_df, column_types=column_types, merge_columns=idx)

    # handle bipolar behaviour of get_loc (1 vs multiple matches)
    loc = aggregated_df.columns.get_level_values(1).get_loc("Mean")
    if isinstance(loc, int):
        col_lst_mean = [loc]
        col_lst_tot = [
            aggregated_df.columns.get_level_values(1).get_loc("Total peptide number")
            + 1
        ]
    else:
        col_lst_mean = np.where(loc)[0]
        col_lst_tot = (
            np.where(
                aggregated_df.columns.get_level_values(1).get_loc(
                    "Total peptide number"
                )
            )[0][-1:]
            + 1
        )
    separator_columns = np.concat([col_lst_mean, col_lst_tot])
    for c, col in enumerate(ws.columns):
        if c in separator_columns:
            for cell in col:
                add_to_cell(
                    cell, border={"left": Side(border_style="thick", color="000000")}
                )
    logging.info("...average over peptides done!")

    # correspondance table sheet
    # peptide group, longest peptide sequence, list of all unique peptide sequences in this group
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
    table = (
        df.groupby(["Peptide group"])
        .agg(**agg_dict)
        .reset_index()  # .set_index("Group")
    )
    ws = wb.create_sheet(title="Cross-reference table")
    write_header(ws, table.columns.tolist())
    write_content(ws, table)
    logging.info("...cross-ref done!")

    # Remove the default sheet created with the workbook
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]

    if os.path.exists(os.path.join(outdir, f"{outname}.xlsx")):
        wb.save(
            os.path.join(
                outdir,
                f"{outname}_{str(datetime.datetime.today().strftime('%Y%m%d_%H%M%S'))}.xlsx",
            )
        )
    else:
        wb.save(
            os.path.join(
                outdir,
                f"{outname}.xlsx",
            )
        )

    logging.info("Done!")


if __name__ == "__main__":

    try:
        info = utils.get_input()
        main(
            info.get("df"),
            info.get("outdir"),
            info.get("outname"),
            info.get("protidcol"),
            info.get("seqcol"),
            info.get("sample_pairs"),
            info.get("replicates"),
            cols2keep=info.get("cols2keep"),
        )
    except SystemExit:
        logging.info("Execution aborted by user...")
    except:
        logging.exception("Something went wrong...")
        time.sleep(30)
        raise
