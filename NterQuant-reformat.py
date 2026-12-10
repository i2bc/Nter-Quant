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
This is a down-stream script of the MassSpec project NterQuant to reformat/fuse results into a clean excel table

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

import warnings

warnings.simplefilter(action="ignore", category=FutureWarning)

import datetime
import logging
import os
import string
import time

import colorlog
import numpy as np
import openpyxl
import pandas as pd
from openpyxl.styles import (
    Alignment,
    Border,
    Color,
    Font,
    PatternFill,
    Side,
)

# import custom modules
import utils

try:
    from version import __version__
except ImportError:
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
file_handler = logging.FileHandler("reformat_history.log", mode="w")
file_handler.setLevel(LOGLEVEL)
file_handler.setFormatter(
    logging.Formatter("[%(asctime)s] %(levelname)s :: %(message)s", "%Y-%m-%d %H:%M:%S")
)

# Add the file handler to the root logger
logging.getLogger().addHandler(file_handler)
logging.info(
    "Running Nter-Quant reformatting module - Copyright (c) 2025 I2BC (https://www.i2bc.paris-saclay.fr/) - GPL v3 License"
)
logging.info(
    "For more informatin about this programme, please visit: https://forge.i2bc.paris-saclay.fr/redmine/projects/nta-quant/wiki"
)
logging.info("Running version: %s", __version__)


def add_to_cell(cell, **kwargs):
    for k, v in kwargs.items():
        if k == "border":
            newparams = {}
            for param in cell.border.__dict__:
                if param in v:
                    newparams[param] = v[param]
                else:
                    newparams[param] = eval(f"cell.border.{param}")
            cell.border = Border(**newparams)
        if k == "alignment":
            newparams = {}
            for param in cell.alignment.__dict__:
                if param in v:
                    newparams[param] = v[param]
                else:
                    newparams[param] = eval(f"cell.alignment.{param}")
            cell.alignment = Alignment(**newparams)
        if k == "number_format":
            cell.number_format = v
        if k == "font":
            newparams = {}
            for param in cell.font.__dict__:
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
    if isinstance(columns[0], (list, tuple)):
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
    ws, df, column_types: dict | None = None, merge_columns: list[int] | None = None
) -> None:
    """
    write content of dataframe into a worksheet
    column_types should be within the following:
    - int, float, str, percentage
    merge_first_column: bool, merge cells within the first column that are identical
    """
    if merge_columns is None:
        merge_columns = []
    if column_types is None:
        column_types = {}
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
        if isinstance(col, (list, tuple)):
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
            if c in merge_columns and c == merge_columns[0] and value != mem:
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


def main(input_csvs, outdir, outname):

    if len(input_csvs) > 1:
        # needs fusing
        for it, v in enumerate(input_csvs.values()):
            if it == 0:
                averaged_df = utils.add_letter_to_sample_columns(
                    pd.read_csv(v["avg"], index_col=0, header=[0, 1]),
                    string.ascii_uppercase[it],
                )
                aggregated_df = utils.add_letter_to_sample_columns(
                    pd.read_csv(v["aggr"], index_col=0, header=[0, 1]),
                    string.ascii_uppercase[it],
                )
                table = pd.read_csv(v["ref"], index_col=0, header=0)
            else:
                subaveraged_df = utils.add_letter_to_sample_columns(
                    pd.read_csv(v["avg"], index_col=0, header=[0, 1]),
                    string.ascii_uppercase[it],
                )
                averaged_df = utils.fuse_2_avg_tables(
                    averaged_df.copy(),
                    subaveraged_df.copy(),
                )
                del subaveraged_df

                subaggregated_df = utils.add_letter_to_sample_columns(
                    pd.read_csv(v["aggr"], index_col=0, header=[0, 1]),
                    string.ascii_uppercase[it],
                )
                aggregated_df = utils.fuse_2_avg_tables(
                    aggregated_df.copy(),
                    subaggregated_df.copy(),
                )
                del subaggregated_df

                equivalencies = {
                    ll: i
                    for i, l in enumerate(
                        averaged_df[("Additional information", "Peptide group")]
                    )
                    for ll in str(l).split(", ")
                }

                averaged_df[("Additional information", "Peptide group")] = averaged_df[
                    ("Additional information", "Peptide group")
                ].apply(
                    lambda x, equiv=equivalencies: equiv.get(
                        str(x).split(", ", maxsplit=1)[0]
                    )
                )
                aggregated_df[("Additional information", "Peptide group")] = (
                    aggregated_df[("Additional information", "Peptide group")].apply(
                        lambda x, equiv=equivalencies: equiv.get(
                            str(x).split(", ", maxsplit=1)[0]
                        )
                    )
                )

                subtable = pd.read_csv(v["ref"], index_col=0, header=0)
                subtable["Peptide group"] = subtable["Peptide group"].apply(
                    lambda x, it=it: f"B{x}"
                )

                table = utils.fuse_2_ref_tables(
                    table.copy(), subtable.copy(), equivalencies
                )

                del subtable
                del equivalencies

        aggregated_df[
            ("Protein and peptide information", "Number in protein group")
        ] = aggregated_df[("Additional information", "Peptide group")].map(
            table.set_index("Peptide group")["All unique peptide sequences"].apply(
                lambda x: len(x.split(","))
            )
        )
        averaged_df[("Protein and peptide information", "Number in protein group")] = (
            averaged_df[("Additional information", "Peptide group")].map(
                table.set_index("Peptide group")["All unique peptide sequences"].apply(
                    lambda x: len(x.split(","))
                )
            )
        )

    else:
        files = input_csvs[next(iter(input_csvs.keys()))]
        avgfile, aggrfile, reffile = (
            files.get("avg"),
            files.get("aggr"),
            files.get("ref"),
        )
        averaged_df = pd.read_csv(avgfile, index_col=0, header=[0, 1])
        aggregated_df = pd.read_csv(aggrfile, index_col=0, header=[0, 1])
        table = pd.read_csv(reffile, index_col=0, header=0)

    averaged_df.sort_values(
        [
            ("Protein and peptide information", "Protein group"),
            ("Protein and peptide information", "Start"),
        ],
        inplace=True,
    )
    aggregated_df.sort_values(
        [
            ("Protein and peptide information", "Protein group"),
            ("Protein and peptide information", "Start"),
        ],
        inplace=True,
    )
    table.sort_values(["Protein group", "Peptide group"], inplace=True)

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
            # averaged_df.columns.get_level_values(1).get_loc("Number in protein group")
            # + 1,
        ]
    except Exception:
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
            # aggregated_df.columns.get_level_values(1).get_loc("Number in protein group")
            # + 1,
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
                f"{outname}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')!s}.xlsx",
            )
        )
    else:
        wb.save(
            os.path.join(
                outdir,
                f"{outname}.xlsx",
            )
        )


if __name__ == "__main__":
    # avgfile = "results/combined_ion_label_quant_avg.csv"
    # aggrfile = "results/combined_ion_label_quant_aggr.csv"
    # reffile = "results/combined_ion_label_quant_ref.csv"
    # outdir = "results/"
    # outname = "testing"

    try:
        info = utils.get_input_reformat()
        main(
            info.get("sorted_file_paths"),
            info.get("outdir"),
            info.get("outname"),
        )

    except SystemExit:
        logging.info("Execution aborted by user...")
    except Exception:
        logging.exception("Something went wrong...")
        time.sleep(30)
        raise
