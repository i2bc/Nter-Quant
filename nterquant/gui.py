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

"""Tkinter GUI for NterQuant.

Collects a mix of raw ``.tsv`` experiment files and previously saved
``.ntq`` state files, the column configuration for the raw TSVs (sequence
column, protein id column, columns to keep, sample pairs and replicates) and
the output location. The heavy processing is done by the CLI after the GUI
closes.
"""

import logging
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from nterquant.state import load_state
from nterquant.utils import (
    find_best_matching_pairs,
    find_replicates,
    read_input_tsv,
)

# Set up logger
logger = logging.getLogger(__name__)
MAX_UNITS = 26


class NterQuantApp:
    """A class to generate a custom GUI for user input selection"""

    def __init__(self, myroot):

        logger.debug("Init NterQuantApp object...")
        self.root = myroot
        self.entries = []  # dicts: path, kind (tsv|ntq), df, run, pairs, replicates
        self.seq_column = None
        self.protid_column = None
        self.columns_to_keep = None
        self.output_path = None
        self.output_name = None
        self.save_state = True
        self.result_info = None

        self.buttons = {}  # buttons
        self.frames = {}  # frame objects
        self.fields = {}
        self.frame_order = ["files"]
        self.prev_frame = None
        self.next_frame = 1
        self._fixing_entry = None  # index (into self.entries) of the TSV being paired

        self.frame_fnct = {
            "files": self.create_file_frame,
            "seq_column": self.create_seq_frame,
            "protid_column": self.create_protid_frame,
            "columns_to_keep": self.create_cols2keep_frame,
            "check_pair_columns": self.create_checkpairs_frame,
            "fixpairs": self.create_fixpairs_frame,
            "check_replicate_columns": self.create_checkreplicates_frame,
            "output_query": self.create_output_frame,
            "error": self.create_error_frame,
        }
        self.check_fnct = {
            "files": self.check_file_frame,
            "seq_column": self.check_seq_frame,
            "protid_column": self.check_protid_frame,
            "columns_to_keep": self.check_cols2keep_frame,
            "check_pair_columns": self.check_pairs_frame,
            "check_replicate_columns": lambda: True,
            "output_query": self.check_output_frame,
        }
        self.output_path_entry = None
        self.output_name_entry = None
        self.save_state_var = None

        self.create_button_frame()
        self.show_frame("files")

    # ------------------------------------------------------------------ files

    def check_file_frame(self) -> bool:
        """Check the file list and load TSVs / state files."""
        if not self.entries:
            messagebox.showwarning("Input Error", "Please add at least one input file.")
            return False
        for e in self.entries:
            if e["kind"] == "tsv":
                try:
                    e["df"] = read_input_tsv(e["path"])
                except Exception:
                    logger.exception("Error reading input file %s", e["path"])
                    messagebox.showerror("Error", f"Failed to load file:\n{e['path']}")
                    return False
            else:
                try:
                    e["run"] = load_state(e["path"])
                except Exception as exc:
                    logger.exception("Error reading state file %s", e["path"])
                    messagebox.showerror(
                        "Error",
                        f"Failed to load state file:\n{e['path']}\n\n{exc}",
                    )
                    return False
        self._rebuild_frame_order()
        return True

    def _rebuild_frame_order(self) -> None:
        """The column-configuration frames only make sense when TSVs are present."""
        has_tsv = any(e["kind"] == "tsv" for e in self.entries)
        self.frame_order = ["files"]
        if has_tsv:
            self.frame_order += [
                "seq_column",
                "protid_column",
                "columns_to_keep",
                "check_pair_columns",
                "check_replicate_columns",
            ]
        self.frame_order.append("output_query")

    def _tsv_entries(self) -> list:
        return [e for e in self.entries if e["kind"] == "tsv"]

    def _shared_columns(self) -> list:
        """Columns present in every TSV, in the first file's order."""
        tsvs = self._tsv_entries()
        if not tsvs:
            return []
        shared = list(tsvs[0]["df"].columns)
        for e in tsvs[1:]:
            cols = set(e["df"].columns)
            shared = [c for c in shared if c in cols]
        return shared

    def _refresh_file_list(self) -> None:
        lb = self.fields["files"]
        lb.delete(0, tk.END)
        for e in self.entries:
            kind = "STATE" if e["kind"] == "ntq" else "TSV"
            lb.insert(tk.END, f"{os.path.basename(e['path'])}  [{kind}]")

    def _add_files(self) -> None:
        """Add files from a browser to the input list"""
        paths = filedialog.askopenfilenames(
            title="Select input files",
            filetypes=[
                ("Nter-Quant inputs", "*.tsv *.ntq"),
                ("Tab-separated Files", "*.tsv"),
                ("State files", "*.ntq"),
                ("All Files", "*.*"),
            ],
        )
        for p in paths:
            ap = os.path.abspath(p)
            if any(e["path"] == ap for e in self.entries):
                continue
            low = p.lower()
            if low.endswith(".ntq"):
                kind = "ntq"
            elif low.endswith(".tsv"):
                kind = "tsv"
            else:
                messagebox.showwarning(
                    "Warning", f"Unsupported file type, skipping:\n{p}"
                )
                continue
            self.entries.append(
                {
                    "path": ap,
                    "kind": kind,
                    "df": None,
                    "run": None,
                    "pairs": None,
                    "replicates": None,
                }
            )
            if len(self.entries) > MAX_UNITS:
                self.entries.pop()
                messagebox.showerror(
                    "Error", f"Too many input files (maximum is {MAX_UNITS})."
                )
                break
        self._refresh_file_list()

    def _remove_files(self) -> None:
        """Remove the selected file from the input list"""
        sel = self.fields["files"].curselection()
        for i in sorted(sel, reverse=True):
            del self.entries[i]
        self._refresh_file_list()

    def create_file_frame(self) -> None:
        """Create the file selection frame"""
        key = "files"
        self.frames[key] = tk.Frame(self.root)

        label_file_path = tk.Label(
            self.frames[key],
            text="Select the input files:\n\n"
            "- raw experiment files (*.tsv)\n"
            "- previously saved state files (*.ntq)\n\n"
            "New experiments are processed, state files are loaded back,\n"
            "and everything is fused into one Excel file.",
        )
        label_file_path.pack(pady=10, padx=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.SINGLE, height=8)
        self.fields[key].pack(padx=10, fill=tk.BOTH, expand=True)

        button_frame = tk.Frame(self.frames[key])
        button_frame.pack(pady=5)
        tk.Button(button_frame, text="Add files...", command=self._add_files).pack(
            side=tk.LEFT, padx=5
        )
        tk.Button(
            button_frame, text="Remove selected", command=self._remove_files
        ).pack(side=tk.LEFT, padx=5)

    # ------------------------------------------------------- column selection

    def check_seq_frame(self) -> bool:
        """Read & check seq_column field"""
        selected = self.fields["seq_column"].curselection()
        if selected:
            self.seq_column = self._shared_columns()[selected[0]]
            return True
        messagebox.showwarning("Input Error", "Please select a column.")
        return False

    def check_protid_frame(self) -> bool:
        """Read & check protid_column field"""
        selected = self.fields["protid_column"].curselection()
        if selected:
            self.protid_column = self._shared_columns()[selected[0]]
            return True
        messagebox.showwarning("Input Error", "Please select a column.")
        return False

    def check_cols2keep_frame(self) -> bool:
        """Read & check columns_to_keep field"""
        selected = self.fields["columns_to_keep"].curselection()
        if selected:
            choices = [c for c in self._shared_columns() if c != self.seq_column]
            self.columns_to_keep = [choices[s] for s in selected]
        else:
            self.columns_to_keep = []
            messagebox.showwarning(
                "Input Warning", "No column was specified, proceeding without"
            )
        return True

    def create_seq_frame(self) -> None:
        """Frame to select the column containing the peptide sequence"""
        key = "seq_column"
        self.frames[key] = tk.Frame(self.root)

        label_seq_column = tk.Label(
            self.frames[key],
            text="Which column contains the peptide sequence e.g. 'AAAAEGGDTAGDAK'?\n"
            "(Only columns present in all TSV files are listed.)",
        )
        label_seq_column.pack(pady=10, padx=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.SINGLE)
        for column in self._shared_columns():
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

    def create_protid_frame(self) -> None:
        """Frame to select the column containing the protid column"""
        key = "protid_column"
        self.frames[key] = tk.Frame(self.root)

        label_value = tk.Label(
            self.frames[key],
            text="Which column contains the protein id e.g. 'AT5G65010.2'?\n"
            "(Only columns present in all TSV files are listed.)",
        )
        label_value.pack(pady=10, padx=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.SINGLE)
        for column in self._shared_columns():
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

    def create_cols2keep_frame(self) -> None:
        """Frame to select the columns to keep in the output"""
        key = "columns_to_keep"
        self.frames[key] = tk.Frame(self.root)

        label_value = tk.Label(
            self.frames[key],
            text="Which columns would you like to keep in the aggregated output file?",
        )
        label_value.pack(pady=10, padx=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.MULTIPLE)
        for column in [c for c in self._shared_columns() if c != self.seq_column]:
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

    # ---------------------------------------------------- sample pair selection

    def check_pairs_frame(self) -> bool:
        """Check each TSV got some sample column pairs."""
        for e in self._tsv_entries():
            if not e["pairs"]:
                messagebox.showerror(
                    "Input Error",
                    "No sample columns found in "
                    f"{os.path.basename(e['path'])}.\n"
                    "Please check that it has 'Light Intensity' / "
                    "'Heavy Intensity' columns.",
                )
                return False
        return True

    def create_checkpairs_frame(self) -> None:
        """Frame to check the pre-selected sample columns of each TSV"""
        key = "check_pair_columns"
        self.frames[key] = tk.Frame(self.root)

        label_value = tk.Label(
            self.frames[key],
            text="Are these the correct sample columns for each TSV file?",
        )
        label_value.pack(pady=10, padx=10)

        inner = tk.Frame(self.frames[key])
        inner.pack(padx=10, fill=tk.BOTH, expand=True)
        for i, e in enumerate(self.entries):
            if e["kind"] != "tsv":
                continue
            file_frame = tk.Frame(inner)
            file_frame.pack(fill=tk.X, pady=4)
            tk.Label(file_frame, text=os.path.basename(e["path"])).pack(anchor="w")

            light_columns = [
                col for col in e["df"].columns if "light intensity" in col.lower()
            ]
            heavy_columns = [
                col for col in e["df"].columns if "heavy intensity" in col.lower()
            ]
            if e["pairs"] is None:
                e["pairs"] = list(zip(light_columns, heavy_columns))

            tree = ttk.Treeview(
                file_frame, columns=["Light", "Heavy"], show="headings", height=4
            )
            tree.heading("Light", text="Light")
            tree.heading("Heavy", text="Heavy")
            tree.column("Light", width=160, anchor="w")
            tree.column("Heavy", width=160, anchor="w")
            for pair in e["pairs"]:
                tree.insert("", "end", values=pair)
            tree.pack(fill=tk.X)

            tk.Button(
                file_frame,
                text="Modify selection",
                command=lambda idx=i: self._open_fixpairs(idx),
            ).pack(anchor="e", pady=2)

    def _open_fixpairs(self, entry_index: int) -> None:
        """Show the manual pairing frame for one TSV entry."""
        self._fixing_entry = entry_index
        for frame in self.frames.values():
            frame.pack_forget()
        self.create_fixpairs_frame()
        self.frames["fixpairs"].pack(fill=tk.BOTH, expand=True)

    def _apply_fixpairs(self) -> None:
        """Store the manually selected pairs and go back to the check frame."""
        e = self.entries[self._fixing_entry]
        selected = self.fields["fixpairs"].curselection()
        if not selected:
            messagebox.showerror("Input Error", "No columns specified, cannot continue")
            return
        e["pairs"] = find_best_matching_pairs([e["df"].columns[s] for s in selected])
        messagebox.showinfo(
            "Input Information",
            "New sample columns: " + "\n\n".join(["\n".join(p) for p in e["pairs"]]),
        )
        self.show_frame("check_pair_columns", overwrite=True)

    def create_fixpairs_frame(self) -> None:
        """Create an additional frame to fix column pairing for one TSV"""
        key = "fixpairs"
        self.frames[key] = tk.Frame(self.root)
        e = self.entries[self._fixing_entry]

        label_fixpairs = tk.Label(
            self.frames[key],
            text=f"Manually adjust the intensity column selection for:\n"
            f"{os.path.basename(e['path'])}\n\n"
            "Which columns are the sample columns with intensity values?",
        )
        label_fixpairs.pack(pady=10, padx=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.MULTIPLE)
        for column in e["df"].columns:
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

        tk.Button(
            self.frames[key], text="Apply pairs", command=self._apply_fixpairs
        ).pack(pady=5)

    # -------------------------------------------------------- replicates check

    def create_checkreplicates_frame(self) -> None:
        """Frame to check the pre-selected sample replicate columns"""
        key = "check_replicate_columns"
        self.frames[key] = tk.Frame(self.root)

        label_value = tk.Label(
            self.frames[key],
            text="Are these replicate groupings correct?\n\n"
            + "If not, please make sure to have identical column names\n"
            + "between replicates in your file except for the last number\n"
            + "e.g. my_col_sample1_rep1 and my_col_sample1_rep2",
        )
        label_value.pack(pady=10, padx=10)

        inner = tk.Frame(self.frames[key])
        inner.pack(padx=10, fill=tk.BOTH, expand=True)
        for e in self._tsv_entries():
            e["replicates"] = find_replicates(e["pairs"])
            text = (
                os.path.basename(e["path"])
                + ":\n"
                + "\n".join(
                    [
                        f"  {i + 1}: " + ", ".join(group)
                        for i, group in enumerate(e["replicates"])
                    ]
                )
            )
            tk.Label(inner, text=text, justify="left").pack(anchor="w", pady=4)

    # --------------------------------------------------------------- output

    def check_output_frame(self) -> bool:
        """Check output directory and file are not none"""
        self.output_path = self.output_path_entry.get() or os.path.join(
            os.getcwd(), "results"
        )
        self.output_name = self.output_name_entry.get() or "output"
        self.save_state = bool(self.save_state_var.get())
        return True

    def load_output_into_frame(self) -> None:
        """Load user output path from browser"""
        self.output_path = filedialog.askdirectory(
            title="Select a Folder", mustexist=False
        )

        if self.output_path:
            self.output_path_entry.delete(0, tk.END)
            self.output_path_entry.insert(0, self.output_path)

    def create_output_frame(self) -> None:
        """Create the output selection frame"""
        key = "output_query"
        self.frames[key] = tk.Frame(self.root)

        label_output_path = tk.Label(
            self.frames[key], text="Select the output directory"
        )
        label_output_path.grid(row=0, column=0, columnspan=2, pady=10, padx=10)

        self.output_path_entry = tk.Entry(self.frames[key], width=50)
        self.output_path_entry.grid(row=1, column=0, padx=10, pady=5)

        browse_button = tk.Button(
            self.frames[key], text="Browse", command=self.load_output_into_frame
        )
        browse_button.grid(row=1, column=1, padx=10, pady=5)

        label_output_name = tk.Label(self.frames[key], text="Output file name:")
        label_output_name.grid(row=2, column=0, columnspan=2, pady=10, padx=10)

        self.output_name_entry = tk.Entry(self.frames[key], width=50)
        self.output_name_entry.grid(row=3, column=0, columnspan=2, pady=5, padx=10)

        self.save_state_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            self.frames[key],
            text="Save .ntq state files for each new experiment\n"
            "(needed to fuse more experiments into this result later)",
            variable=self.save_state_var,
        ).grid(row=4, column=0, columnspan=2, sticky="w", padx=10, pady=8)

    # ------------------------------------------------------------ navigation

    def create_error_frame(self) -> None:
        """Frame to print error message"""
        # TODO
        return

    def create_button_frame(self) -> None:
        """Create a frame for the navigation buttons"""
        button_frame = tk.Frame(self.root)
        button_frame.pack(side=tk.BOTTOM, pady=20)

        self.buttons["previous"] = tk.Button(
            button_frame, text="Previous", command=self.go_to_prev_frame
        )
        self.buttons["previous"].pack(side=tk.LEFT, padx=10)

        self.buttons["next"] = tk.Button(
            button_frame, text="Next/Ok", command=self.go_to_next_frame
        )
        self.buttons["next"].pack(side=tk.RIGHT, padx=10)

    def show_frame(self, frame_name: str, overwrite: bool = True) -> None:
        """Show a specific frame based on name and adjust navigation buttons"""
        for frame in self.frames.values():
            frame.pack_forget()

        if overwrite or frame_name not in self.frames:
            self.frame_fnct.get(frame_name, "error")()

        self.buttons["next"].config(state=tk.NORMAL)
        if frame_name == self.frame_order[0]:
            self.buttons["previous"].config(state=tk.DISABLED)
        else:
            self.buttons["previous"].config(state=tk.NORMAL)

        self.frames[frame_name].pack(fill=tk.BOTH, expand=True)

    def go_to_next_frame(self, overwrite: bool = True) -> None:
        """Check input or current frame and move to next frame
        (and generate it if not already the case)
        """
        checker = self.check_fnct.get(self.frame_order[self.next_frame - 1])()

        if not checker:
            return
        if self.next_frame == len(self.frame_order):
            self.finish()
        else:
            frame_name = self.frame_order[self.next_frame]
            self.next_frame += 1
            self.prev_frame = self.prev_frame + 1 if self.prev_frame is not None else 0
            self.show_frame(frame_name, overwrite=overwrite)

    def go_to_prev_frame(self, overwrite: bool = False) -> None:
        """Move to previous frame (and re-generate it if overwrite is True)"""

        if self.prev_frame is not None:
            frame_name = self.frame_order[self.prev_frame]
            if overwrite or frame_name not in self.frames:
                self.frames[frame_name] = self.frame_fnct.get(frame_name, "error")()
            self.next_frame -= 1
            self.prev_frame = self.prev_frame - 1 if self.prev_frame != 0 else None
            self.show_frame(frame_name)

    def quit(self):
        """Destroy tkinter window prompt"""
        self.root.destroy()

    def finish(self):
        """Finish the process and expose the collected inputs"""
        if self._tsv_entries() and (not self.seq_column or not self.protid_column):
            messagebox.showerror("Input Error", "Please select both columns.")
            return

        logger.info("Input files: %s", [e["path"] for e in self.entries])
        logger.info("Sequence column: %s", self.seq_column)
        logger.info("Protein id column: %s", self.protid_column)
        logger.info("Columns to keep: %s", self.columns_to_keep)
        for e in self._tsv_entries():
            logger.info("Sample column pairs for %s: %s", e["path"], e["pairs"])
            logger.info("Replicates for %s: %s", e["path"], e["replicates"])
        logger.info("Output directory: %s", self.output_path)
        logger.info("Output name: %s", self.output_name)

        self.result_info = {
            "entries": self.entries,
            "seqcol": self.seq_column,
            "protidcol": self.protid_column,
            "cols2keep": self.columns_to_keep,
            "outdir": self.output_path,
            "outname": self.output_name,
            "save_state": self.save_state,
        }
        self.quit()


def run_gui() -> dict:
    """Display the GUI and return the collected inputs as a dict."""
    root = tk.Tk()
    root.title("Nter-Quant")
    root.geometry("620x500")

    # source: Matt Gregory, Alex Peters on StackOverflow
    # (https://stackoverflow.com/questions/111155/how-do-i-handle-the-window-close-event-in-tkinter)
    def on_closing():
        if messagebox.askokcancel("Quit", "Do you want to quit?"):
            root.destroy()
            sys.exit()

    app = NterQuantApp(root)
    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()

    if app.result_info is None:
        raise SystemExit
    return app.result_info
