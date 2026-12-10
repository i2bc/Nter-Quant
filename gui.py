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
Accessory Class for GUI in MassSpec project
"""

import logging
import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import utils

# Set up logger
logger = logging.getLogger(__name__)
MAX_NUM_FILES = 6


class ColumnSelectorApp:
    """A class to generate a custom GUI for user input selection"""

    def __init__(self, myroot):

        logger.debug("Init ColumnSelectorApp object...")
        self.root = myroot
        self.df = None
        self.seq_column = None
        self.protid_column = None
        self.file_path = None
        self.output_path = None
        self.output_name = None
        self.columns_to_keep = None
        self.pairs = None
        self.replicates = None

        self.buttons = {}  # buttons
        self.frames = {}  # frame objects
        self.fields = {}
        self.column_choice = []
        self.frame_order = [
            "file_query",
            "seq_column",
            "protid_column",
            "columns_to_keep",
            "check_pair_columns",
            "check_replicate_columns",
            "output_query",
        ]
        self.prev_frame = None
        self.next_frame = 1
        self.frame_fnct = {
            "file_query": self.create_file_frame,
            "seq_column": self.create_seq_frame,
            "protid_column": self.create_protid_frame,
            "columns_to_keep": self.create_cols2keep_frame,
            "check_pair_columns": self.create_checkpairs_frame,
            "check_replicate_columns": self.create_checkreplicates_frame,
            "error": self.create_error_frame,
            "output_query": self.create_output_frame,
        }
        self.check_fnct = {
            "file_query": self.check_file_frame,
            "seq_column": self.check_seq_frame,
            "protid_column": self.check_protid_frame,
            "columns_to_keep": self.check_cols2keep_frame,
            "check_pair_columns": lambda: True,
            "check_replicate_columns": lambda: True,
            "fixpairs": self.check_fixpairs_frame,
            "output_query": self.check_output_frame,
        }
        self.file_path_entry = None
        self.output_path_entry = None
        self.output_name_entry = None
        self.manual_selection = False

        self.create_button_frame()
        self.show_frame("file_query")

    def check_file_frame(self) -> bool:
        """Check file path exists & load the TSV file into a pandas DataFrame."""
        self.file_path = self.file_path_entry.get()

        if self.file_path and os.path.exists(self.file_path):
            try:
                df = utils.read_table(self.file_path, sep="\t")
                df = utils.reorder_columns(
                    df,
                    [
                        "light intensity",
                        "heavy intensity",
                    ],
                )
                self.df = utils.reorder_columns(
                    df,
                    [
                        "sequence",
                        "protein$",
                        "start",
                        "length",
                    ],
                )

                return True
            except Exception:
                messagebox.showerror("Error", f"Failed to load file: {self.file_path}")
                logger.exception("Error reading input file %s", self.file_path)
                raise
        messagebox.showwarning(
            "Warning",
            "Please check file location and name. "
            + "Also, please make sure it's in the tab-separated format.",
        )
        return False

    def check_output_frame(self) -> bool:
        """Check output directory and file are not none"""
        self.output_path = self.output_path_entry.get()
        self.output_name = self.output_name_entry.get()
        if self.output_name is None:
            self.output_name = "output"
        return True

    def check_seq_frame(self) -> bool:
        """Read & check seq_column field"""
        selected = self.fields["seq_column"].curselection()
        if selected:
            self.seq_column = self.df.columns[selected[0]]
            return True
        messagebox.showwarning("Input Error", "Please select a column.")
        return False

    def check_protid_frame(self):
        """Read & check protid_column field"""
        selected = self.fields["protid_column"].curselection()
        if selected:
            self.protid_column = self.df.columns[selected[0]]  # Get the selected column
            return True
        messagebox.showwarning("Input Error", "Please select a column.")
        return False

    def check_cols2keep_frame(self):
        """Read & check columns_to_keep field"""
        selected = self.fields["columns_to_keep"].curselection()
        if selected:
            self.columns_to_keep = [self.column_choice[s] for s in selected]
        else:
            messagebox.showwarning(
                "Input Warning", "No column was specified, proceeding without"
            )
        return True

    def check_fixpairs_frame(self):
        """Read & check fixpairs field"""
        selected = self.fields["fixpairs"].curselection()
        if selected:
            self.pairs = utils.find_best_matching_pairs(
                [self.df.columns[s] for s in selected]
            )
            messagebox.showinfo(
                "Input Information",
                "New sample columns: "
                + "\n\n".join(["\n".join(p) for p in self.pairs]),
            )
            return True
        messagebox.showerror("Input Error", "No columns specified, cannot continue")
        return False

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
        if self.manual_selection and self.prev_frame + 1 == self.frame_order.index(
            "check_pair_columns"
        ):
            checker = self.check_fnct.get("fixpairs")()
        else:
            checker = self.check_fnct.get(self.frame_order[self.next_frame - 1])()
        self.manual_selection = False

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

    def load_file_into_frame(self) -> None:
        """Load user file path from browser"""
        self.file_path = filedialog.askopenfilename(
            title="Select a File",
            filetypes=(("Tab-separated Files", "*.tsv"), ("All Files", "*.*")),
        )
        if not os.path.exists(self.file_path):
            print("warning")
            self.file_path = None

        # update Entry widget with file path
        if self.file_path:
            self.buttons["next"].config(state=tk.NORMAL)
            self.file_path_entry.delete(0, tk.END)
            self.file_path_entry.insert(0, self.file_path)

    def load_output_into_frame(self) -> None:
        """Load user output path from browser"""
        self.output_path = filedialog.askdirectory(
            title="Select a Folder", mustexist=False
        )

        # update Entry widget with file path
        if self.file_path:
            self.buttons["next"].config(state=tk.NORMAL)
            self.output_path_entry.delete(0, tk.END)
            self.output_path_entry.insert(0, self.output_path)

    def create_file_frame(self) -> None:
        """Create the file selection frame"""
        key = "file_query"
        self.frames[key] = tk.Frame(self.root)

        label_file_path = tk.Label(
            self.frames[key], text="Select your tab-separated (*.tsv) file"
        )
        label_file_path.pack(pady=10)

        self.file_path_entry = tk.Entry(self.frames[key], width=50)
        self.file_path_entry.pack(side=tk.LEFT)

        browse_button = tk.Button(
            self.frames[key], text="Browse", command=self.load_file_into_frame
        )
        browse_button.pack(side=tk.LEFT, pady=10)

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

    def create_seq_frame(self) -> None:
        """Frame to select the column containing the peptide sequence"""
        key = "seq_column"
        self.frames[key] = tk.Frame(self.root)

        label_seq_column = tk.Label(
            self.frames[key],
            text="Which column contains the peptide sequence e.g. 'AAAAEGGDTAGDAK'?",
        )
        label_seq_column.pack(pady=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.SINGLE)
        for column in self.df.columns:
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

    def create_protid_frame(self) -> None:
        """Frame to select the column containing the protid column"""
        key = "protid_column"
        self.frames[key] = tk.Frame(self.root)

        label_value = tk.Label(
            self.frames[key],
            text="Which column contains the protein id e.g. 'AT5G65010.2'?",
        )
        label_value.pack(pady=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.SINGLE)
        for column in self.df.columns:
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

    def create_cols2keep_frame(self) -> None:
        """Frame to select the column to keep in the output"""
        key = "columns_to_keep"
        self.frames[key] = tk.Frame(self.root)

        label_value = tk.Label(
            self.frames[key],
            text="Which columns would you like to keep in the aggregated output file?",
        )
        label_value.pack(pady=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.MULTIPLE)
        self.column_choice = [
            column for column in self.df.columns if column != self.seq_column
        ]
        for column in self.column_choice:
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

    def create_checkpairs_frame(self) -> None:
        """Frame to check the pre-selected sample columns"""
        key = "check_pair_columns"
        self.frames[key] = tk.Frame(self.root)

        label_value = tk.Label(
            self.frames[key],
            text="Are these the correct sample columns?",
        )
        label_value.pack(pady=10)

        light_columns = [
            col for col in self.df.columns if "light intensity" in col.lower()
        ]
        heavy_columns = [
            col for col in self.df.columns if "heavy intensity" in col.lower()
        ]
        tree = ttk.Treeview(
            self.frames[key], columns=["Light", "Heavy"], show="headings", height=5
        )
        self.pairs = list(zip(light_columns, heavy_columns))
        for col in ["Light", "Heavy"]:
            tree.heading(col, text=col)
            tree.column(col, width=100, anchor="center")
        for pair in self.pairs:
            tree.insert("", "end", values=pair)
        tree.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

        button_fix = tk.Button(
            self.frames[key],
            text="Modify selection",
            command=self.create_fix_pairing_frame,
        )
        button_fix.pack(side=tk.BOTTOM, padx=10, pady=10)

    def create_fix_pairing_frame(self) -> None:
        """Create an additional frame to fix column pairing & show"""
        key = "fixpairs"
        self.frames[key] = tk.Frame(self.root)
        self.manual_selection = True

        label_fixpairs = tk.Label(
            self.frames[key],
            text="Manually adjust the intensity column selection below.\n\n"
            + "Which columns are the sample columns with intensity values?",
        )
        label_fixpairs.pack(pady=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.MULTIPLE)
        for column in self.df.columns:
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

        # activate this frame
        for frame in self.frames.values():
            frame.pack_forget()
        self.frames[key].pack(fill=tk.BOTH, expand=True)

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
        label_value.pack(pady=10)
        self.replicates = utils.find_replicates(self.pairs)

        label_value = tk.Label(
            self.frames[key],
            text="\n\n\n".join(
                [
                    f"{i + 1}: " + ", ".join(group)
                    for i, group in enumerate(self.replicates)
                ]
            ),
        )
        label_value.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

    def quit(self):
        """Detroy tkinter window prompt"""
        self.root.destroy()

    def finish(self):
        """Finish the process and show the selected columns"""

        if not self.seq_column or not self.protid_column:
            messagebox.showerror("Input Error", "Please select both columns.")
            return

        logger.info("File path: %s", self.file_path)
        logger.info("Sequence column: %s", self.seq_column)
        logger.info("Protein id column: %s", self.protid_column)
        logger.info("Columns to keep: %s", self.columns_to_keep)
        logger.info("Sample column pairs: %s", self.pairs)
        logger.info("Sample column replicates: %s", self.replicates)
        logger.info("Output directory: %s", self.output_path)
        logger.info("Output name: %s", self.output_name)
        self.quit()


class FileSelectorApp:
    """A class to generate a custom GUI for user input selection"""

    def __init__(self, myroot):

        logger.debug("Init FileSelectorApp object...")
        self.root = myroot
        self.file_paths = None
        self.sorted_file_paths = None
        self.output_path = None
        self.output_name = None

        self.buttons = {}  # buttons
        self.frames = {}  # frame objects
        self.fields = {}
        self.column_choice = []
        self.frame_order = [
            "file_query",
            "output_query",
        ]
        self.prev_frame = None
        self.next_frame = 1
        self.frame_fnct = {
            "file_query": self.create_file_frame,
            "error": self.create_error_frame,
            "output_query": self.create_output_frame,
        }
        self.check_fnct = {
            "file_query": self.check_file_frame,
            "output_query": self.check_output_frame,
        }
        self.file_paths_entry = None
        self.output_path_entry = None
        self.output_name_entry = None
        self.manual_selection = False

        self.create_button_frame()
        self.show_frame("file_query")

    def check_file_frame(self) -> bool:
        """Check file path exists & load the TSV file into a pandas DataFrame."""
        self.file_paths = self.file_paths_entry.get()
        self.file_paths = self.root.tk.splitlist(self.file_paths)

        if self.file_paths:  # and os.path.exists(self.file_paths):
            try:
                d_files = {}
                for f in self.file_paths:
                    res = re.search("(avg|aggr|ref).csv$", f)
                    if not res:
                        messagebox.showwarning(
                            "Warning", f"{f} doesn't follow the proper file syntax"
                        )
                        logger.warning("%s doesn't follow the proper file syntax", f)
                        continue
                    fileroot = re.sub("_avg.csv|_aggr.csv|_ref.csv", "", f)
                    if fileroot not in d_files:
                        d_files[fileroot] = {}
                    d_files[fileroot][res.groups()[0]] = f
                for k, v in d_files.items():
                    if len(v) < 3:
                        msg = f"Missing files for {k}\nThere should be 3 files:\n"
                        extensions = ["_avg.csv", "_aggr.csv", "_ref.csv"]
                        msg += "\n".join([k + ext for ext in extensions])
                        messagebox.showerror("Error", msg)
                        logger.error(msg)
                        raise ValueError(msg)

                self.sorted_file_paths = d_files
                if len(self.sorted_file_paths) > MAX_NUM_FILES:
                    messagebox.showerror(
                        "Error", f"Please upload less than {MAX_NUM_FILES} samples"
                    )
                    logger.error(
                        "Too many input files, please limit to %d samples",
                        MAX_NUM_FILES,
                    )
                    raise ValueError("Too many input files")
                return True
            except Exception:
                messagebox.showerror("Error", f"Failed to load file: {self.file_paths}")
                logger.exception("Error reading input file %s", self.file_paths)
                raise
        messagebox.showwarning(
            "Warning",
            "Please check file location and name. "
            + "Also, please make sure it's in the csv-separated format.",
        )
        return False

    def check_output_frame(self) -> bool:
        """Check output directory and file are not none"""
        self.output_path = self.output_path_entry.get()
        self.output_name = self.output_name_entry.get()
        if self.output_name is None:
            self.output_name = "output"
        return True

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
        if self.manual_selection and self.prev_frame + 1 == self.frame_order.index(
            "check_pair_columns"
        ):
            checker = self.check_fnct.get("fixpairs")()
        else:
            checker = self.check_fnct.get(self.frame_order[self.next_frame - 1])()
        self.manual_selection = False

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

    def load_file_into_frame(self) -> None:
        """Load user file path from browser"""
        self.file_paths = filedialog.askopenfilenames(
            title="Select a File",
            filetypes=(("Comma-separated Files", "*.csv"), ("All Files", "*.*")),
        )
        if not self.file_paths:  # os.path.exists(self.file_paths):
            print("warning")
            self.file_paths = None

        # update Entry widget with file path
        if self.file_paths:
            self.buttons["next"].config(state=tk.NORMAL)
            self.file_paths_entry.delete(0, tk.END)
            self.file_paths_entry.insert(0, self.file_paths)

    def load_output_into_frame(self) -> None:
        """Load user output path from browser"""
        self.output_path = filedialog.askdirectory(
            title="Select a Folder", mustexist=False
        )

        # update Entry widget with file path
        if self.file_paths:
            self.buttons["next"].config(state=tk.NORMAL)
            self.output_path_entry.delete(0, tk.END)
            self.output_path_entry.insert(0, self.output_path)

    def create_file_frame(self) -> None:
        """Create the file selection frame"""
        key = "file_query"
        self.frames[key] = tk.Frame(self.root)

        label_file_paths = tk.Label(
            self.frames[key],
            text="""Select your csv-separated (*.csv) files.

Please upload for each experiment the 3 associated pre-processed
files (*_avg.csv, *_aggr.csv and *_ref.csv) and make sure they
have unique basenames from one experiment to the other.""",
        )
        label_file_paths.pack(pady=10)

        self.file_paths_entry = tk.Entry(self.frames[key], width=50)
        self.file_paths_entry.pack(side=tk.LEFT)

        browse_button = tk.Button(
            self.frames[key], text="Browse", command=self.load_file_into_frame
        )
        browse_button.pack(side=tk.LEFT, pady=10)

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

    def quit(self):
        """Detroy tkinter window prompt"""
        self.root.destroy()

    def finish(self):
        """Finish the process and show the selected columns"""

        logger.info("File paths: %s", self.sorted_file_paths)
        logger.info("Output directory: %s", self.output_path)
        logger.info("Output name: %s", self.output_name)
        self.quit()


if __name__ == "__main__":
    root = tk.Tk()
    root.title("MS input prompt")
    root.geometry("500x400")
    app = FileSelectorApp(root)
    root.mainloop()
