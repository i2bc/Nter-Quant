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

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import logging
import utils

# Set up logger
logger = logging.getLogger(__name__)


class ColumnSelectorApp:
    """A class to generate a custom GUI for user input selection"""

    def __init__(self, myroot):

        logger.debug("Init ColumnSelectorApp object...")
        self.root = myroot
        self.df = None
        self.seq_column = None
        self.protid_column = None
        self.file_path = None
        self.columns_to_keep = None
        self.pairs = None

        self.whereami = 1
        self.buttons = {}  # buttons
        self.frames = {}  # frame objects
        self.frame_names = []
        self.fields = {}
        self.column_choice = []

        self.run_step1()

    def create_button_frame(self):
        """Create a frame for the navigation buttons"""
        button_frame = tk.Frame(self.root)
        button_frame.pack(side=tk.BOTTOM, pady=20)

        self.buttons["previous"] = tk.Button(
            button_frame, text="Previous", command=self.go_previous
        )
        self.buttons["previous"].pack(side=tk.LEFT, padx=10)

        self.buttons["next"] = tk.Button(
            button_frame, text="Next", command=self.go_next
        )
        self.buttons["next"].pack(side=tk.RIGHT, padx=10)

        self.buttons["finished"] = tk.Button(
            button_frame, text="Finish", command=self.finish, state=tk.DISABLED
        )
        self.buttons["finished"].pack(side=tk.RIGHT, padx=10)

    def create_file_frame(self):
        """Create the file selection frame"""
        key = "file_query"
        self.frames[key] = tk.Frame(self.root)
        if key not in self.frame_names:
            self.frame_names.append(key)

        label_file_path = tk.Label(
            self.frames[key], text="Select your tab-separated (*.tsv) file"
        )
        label_file_path.pack(pady=10)

        browse_button = tk.Button(
            self.frames[key], text="Browse", command=self.load_dataframe
        )
        browse_button.pack(pady=10)

    def create_fix_pairing_frame(self):
        """Create an additional end frame to fix column pairing"""
        ##### Frame 5 #####
        key = "fix_pairs"
        self.frames[key] = tk.Frame(self.root)
        if key not in self.frame_names:
            self.frame_names.append(key)

        label_fix_pairs = tk.Label(
            self.frames[key],
            text="Which columns are the sample columns with intensity values?",
        )
        label_fix_pairs.pack(pady=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.MULTIPLE)
        for column in self.df.columns:
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

        self.whereami += 1
        self.show_frame(self.whereami)

    def create_seq_frame(self):
        """Frame to select the column containing the peptide sequence"""
        key = "seq_column"
        self.frames[key] = tk.Frame(self.root)
        if key not in self.frame_names:
            self.frame_names.append(key)

        label_seq_column = tk.Label(
            self.frames[key],
            text="Which column contains the peptide sequence e.g. 'AAAAEGGDTAGDAK'?",
        )
        label_seq_column.pack(pady=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.SINGLE)
        for column in self.df.columns:
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

    def create_protid_frame(self):
        """Frame to select the column containing the protid column"""
        key = "protid_column"
        self.frames[key] = tk.Frame(self.root)
        if key not in self.frame_names:
            self.frame_names.append(key)

        label_value = tk.Label(
            self.frames[key],
            text="Which column contains the protein id e.g. 'AT5G65010.2'?",
        )
        label_value.pack(pady=10)

        self.fields[key] = tk.Listbox(self.frames[key], selectmode=tk.SINGLE)
        for column in self.df.columns:
            self.fields[key].insert(tk.END, column)
        self.fields[key].pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

    def create_cols2keep_frame(self):
        """Frame to select the column to keep in the output"""
        key = "columns_to_keep"
        self.frames[key] = tk.Frame(self.root)
        if key not in self.frame_names:
            self.frame_names.append(key)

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

    def create_checkpairs_frame(self):
        """Frame to check the pre-selected sample columns"""
        key = "check_pair_columns"
        self.frames[key] = tk.Frame(self.root)
        if key not in self.frame_names:
            self.frame_names.append(key)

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
            self.frames[key],
            columns=["Light", "Heavy"],
            show="headings",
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
        button_fix.pack(side=tk.BOTTOM, padx=10)

    def load_dataframe(self):
        """Load the TSV file into a pandas DataFrame."""
        try:
            file_path = filedialog.askopenfilename(
                title="Select a File",
                filetypes=(("Tab-separated Files", "*.tsv"), ("All Files", "*.*")),
            )
            logger.debug("Loading input file %s", file_path)

            if file_path and os.path.exists(file_path):
                self.file_path = file_path
                self.df = utils.read_table(self.file_path, sep="\t")
                self.run_step2()  # once we have input data, unblock the rest

            else:
                messagebox.showerror(
                    "Error",
                    "Please check its location and name. "
                    + "Also, please make sure it's in the tab-separated format.",
                )
                raise ValueError

        except Exception:
            messagebox.showerror("Error", f"Failed to load file: {file_path}")
            logger.exception("Error reading input file %s", file_path)

    def show_frame(self, frame_number):
        """Show a specific frame based on index and adjust navigation buttons"""
        for frame in self.frames.values():
            frame.pack_forget()
        self.frames[self.frame_names[frame_number]].pack(fill=tk.BOTH, expand=True)

        if frame_number == 0:
            self.buttons["previous"].config(state=tk.DISABLED)
            self.buttons["next"].config(state=tk.DISABLED)
            self.buttons["finished"].config(state=tk.DISABLED)
        elif frame_number == 1:
            self.buttons["previous"].config(state=tk.DISABLED)
            self.buttons["next"].config(state=tk.NORMAL)
            self.buttons["finished"].config(state=tk.DISABLED)
        elif frame_number > 3:
            self.buttons["previous"].config(state=tk.NORMAL)
            self.buttons["next"].config(state=tk.DISABLED)
            self.buttons["finished"].config(state=tk.NORMAL)
        else:
            self.buttons["previous"].config(state=tk.NORMAL)
            self.buttons["next"].config(state=tk.NORMAL)
            self.buttons["finished"].config(state=tk.DISABLED)

    def check_frame_seq_column(self):
        """Read & check seq_column field"""
        selected = self.fields["seq_column"].curselection()
        if selected:
            self.seq_column = self.df.columns[selected[0]]  # Get the selected column
        else:
            messagebox.showerror("Input Error", "Please select a column.")

    def check_frame_protid_column(self):
        """Read & check protid_column field"""
        selected = self.fields["protid_column"].curselection()
        if selected:
            self.protid_column = self.df.columns[selected[0]]  # Get the selected column
        else:
            messagebox.showerror("Input Error", "Please select a column.")

    def check_frame_columns_to_keep(self):
        """Read & check columns_to_keep field"""
        selected = self.fields["columns_to_keep"].curselection()
        if selected:
            self.columns_to_keep = [self.column_choice[s] for s in selected]
        else:
            messagebox.showwarning(
                "Input Warning", "No column was specified, proceeding without"
            )

    def check_frame_fix_pairs(self):
        """Read & check fix_pairs field"""
        selected = self.fields["fix_pairs"].curselection()
        if selected:
            self.pairs = utils.find_best_matching_pairs(
                [self.df.columns[s] for s in selected]
            )
            messagebox.showinfo(
                "Input Information",
                "New sample columns: "
                + "\n\n".join(["\n".join(p) for p in self.pairs]),
            )
        else:
            messagebox.showerror("Input Error", "No columns specified, cannot continue")

    def go_previous(self):
        """Go to the previous frame"""
        self.whereami -= 1
        self.show_frame(self.whereami)

    def go_next(self):
        """Check input data & go to the next frame"""
        if self.frame_names[self.whereami] == "seq_column":
            self.check_frame_seq_column()
            self.run_step3()  # create leftover frames

        elif self.frame_names[self.whereami] == "protid_column":
            self.check_frame_protid_column()

        elif self.frame_names[self.whereami] == "columns_to_keep":
            self.check_frame_columns_to_keep()

        self.whereami += 1
        self.show_frame(self.whereami)  # show next frame

    def finish(self):
        """Finish the process and show the selected columns"""

        if self.frame_names[self.whereami] == "columns_to_keep":
            self.check_frame_columns_to_keep()

        elif self.frame_names[self.whereami] == "fix_pairs":
            self.check_frame_fix_pairs()

        if not self.seq_column or not self.protid_column:
            messagebox.showerror("Input Error", "Please select both columns.")
            return

        logger.info("File path: %s", self.file_path)
        logger.info("Sequence column: %s", self.seq_column)
        logger.info("Protein id column: %s", self.protid_column)
        logger.info("Columns to keep: %s", self.columns_to_keep)
        logger.info("Sample column pairs: %s", self.pairs)
        self.root.quit()

    def run_step1(self):
        """Step 1: create button and input file query frames"""
        # Create button & initial file input frame
        self.create_button_frame()
        ##### Frame 0 #####
        self.create_file_frame()
        self.show_frame(0)

    def run_step2(self):
        """Step 2: executed within load_dataframe(), creates the leftover frames"""
        # hide frame & generate the next ones
        self.frames["file_query"].pack_forget()
        ##### Frame 1 #####
        self.create_seq_frame()
        ##### Frame 2 #####
        self.create_protid_frame()
        self.show_frame(self.frame_names.index("seq_column"))

    def run_step3(self):
        """Step 3: creates leftover frames onces seq_column was selected"""
        ##### Frame 3 #####
        self.create_cols2keep_frame()
        ##### Frame 4 #####
        self.create_checkpairs_frame()


if __name__ == "__main__":

    root = tk.Tk()
    app = ColumnSelectorApp(root)
    root.mainloop()
