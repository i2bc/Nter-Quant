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

"""Excel formatting: write the three result tables into a styled workbook.

This is a port of the v1.x reformat script's openpyxl styling (merged group
headers, merged protein cells with alternating fill, thick sample separators,
percentage / integer number formats).
"""

import datetime
import logging
import os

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

# Set up logger
logger = logging.getLogger(__name__)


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
                )
            # adjust column width
        ws.column_dimensions[cell.column_letter].width = max_width + 2


def _merge_columns_for(df: pd.DataFrame) -> list[int]:
    """Columns to vertically merge (protein group + gene/description if present)."""
    try:
        return [
            1,
            df.columns.get_level_values(1).get_loc("Gene") + 1,
            df.columns.get_level_values(1).get_loc("Protein Description") + 1,
        ]
    except Exception:
        return [1]


def _separator_columns(df: pd.DataFrame) -> list[int]:
    """0-based positions of the thick-left-border separator columns."""
    loc = df.columns.get_level_values(1).get_loc("Mean")
    if isinstance(loc, int):
        col_lst_mean = [loc]
        col_lst_tot = [
            df.columns.get_level_values(1).get_loc("Total peptide number") + 1
        ]
    else:
        col_lst_mean = np.where(loc)[0]
        col_lst_tot = (
            np.where(df.columns.get_level_values(1).get_loc("Total peptide number"))[0][
                -1:
            ]
            + 1
        )
    return list(np.concatenate([col_lst_mean, col_lst_tot]))


def _apply_separators(ws, df) -> None:
    separator_columns = _separator_columns(df)
    for c, col in enumerate(ws.columns):
        if c in separator_columns:
            for cell in col:
                add_to_cell(
                    cell, border={"left": Side(border_style="thick", color="000000")}
                )


def write_workbook(
    averaged: pd.DataFrame,
    aggregated: pd.DataFrame,
    reference: pd.DataFrame,
    outdir: str,
    outname: str,
) -> str:
    """Write the three tables into a styled .xlsx workbook. Returns the path."""
    wb = openpyxl.Workbook()

    # avg sheet
    column_types = dict(
        [(col, "percentage") for col in averaged.columns if col[1] in ["SE", "Mean"]]
        + [(col, "int") for col in averaged.columns if col[1] == "Total peptide number"]
    )
    ws = wb.create_sheet(title="Averaged over replicates")
    write_header(ws, averaged.columns.tolist())
    write_content(
        ws,
        averaged,
        column_types=column_types,
        merge_columns=_merge_columns_for(averaged),
    )
    _apply_separators(ws, averaged)
    logging.info("...average over replicates done!")

    # aggr sheet
    column_types = dict(
        [(col, "percentage") for col in aggregated.columns if col[1] in ["SE", "Mean"]]
        + [
            (col, "int")
            for col in aggregated.columns
            if col[1] == "Total peptide number"
        ]
    )
    ws = wb.create_sheet(title="Aggregated intensities")
    write_header(ws, aggregated.columns.tolist())
    write_content(
        ws,
        aggregated,
        column_types=column_types,
        merge_columns=_merge_columns_for(aggregated),
    )
    _apply_separators(ws, aggregated)
    logging.info("...average over peptides done!")

    # correspondance table sheet
    ws = wb.create_sheet(title="Cross-reference table")
    write_header(ws, reference.columns.tolist())
    write_content(ws, reference)
    logging.info("...cross-ref done!")

    # Remove the default sheet created with the workbook
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]

    if os.path.exists(os.path.join(outdir, f"{outname}.xlsx")):
        path = os.path.join(
            outdir,
            f"{outname}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')!s}.xlsx",
        )
    else:
        path = os.path.join(outdir, f"{outname}.xlsx")
    wb.save(path)
    return path
