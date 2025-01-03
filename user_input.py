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

Requirements: 
- python3 (tested with v3.12)
- pandas (tested with v2.2.3)
"""

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import pandas as pd
import logging

# Set up logger
logger = logging.getLogger(__name__)
stream_handler = logging.StreamHandler()
stream_handler.setFormatter(
    logging.Formatter('[%(asctime)s] %(levelname)s :: %(message)s', "%Y-%m-%d %H:%M:%S")
)
logger.addHandler(stream_handler)

def longest_common_prefix(str1, str2):
    """ Function to find the longest common prefix between two strings """
    str1 = str1.lower()
    str2 = str2.lower()
    i = 0
    while i < len(str1) and i < len(str2) and str1[i] == str2[i]:
        i += 1
    return str1[:i]

def find_best_matching_pairs(columns, min_nb_match=0):
    """ Function to find the best matching pairs within a list of strings """
    pairwise_matches = []
    for i in range(len(columns)):
        for j in range(i + 1, len(columns)):
            common_prefix = longest_common_prefix(columns[i], columns[j])
            pairwise_matches.append((columns[i], columns[j], common_prefix, len(common_prefix)))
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
    return pairs

class ColumnSelectorApp:

    def __init__(self, root):

        logger.debug("Init ColumnSelectorApp object...")
        self.root = root
        self.df = None
        self.frame_index = 1
        self.seq_column = None
        self.protid_column = None
        self.file_path = None
        self.columns_to_keep = None
        self.pairs = None

        self.frames = []
        self.button_frame = None

        self.seq_column_listbox = None
        self.protid_column_listbox = None

        # Create button & initial file input frame
        self.create_button_frame()
        self.create_file_frame()

    def create_button_frame(self):
        """ Create a frame for the navigation buttons """
        logger.debug("Create button frame...")
        self.button_frame = tk.Frame(self.root)
        self.button_frame.pack(side=tk.BOTTOM, pady=20)

        self.button_previous = tk.Button(self.button_frame, text="Previous", command=self.go_previous)
        self.button_previous.pack(side=tk.LEFT, padx=10)

        self.button_next = tk.Button(self.button_frame, text="Next", command=self.go_next)
        self.button_next.pack(side=tk.RIGHT, padx=10)

        self.button_finish = tk.Button(self.button_frame, text="Finish", command=self.finish, state=tk.DISABLED)
        self.button_finish.pack(side=tk.RIGHT, padx=10)
        logger.debug("Create button frame... ok")


    def create_file_frame(self):
        """ Create the file selection frame """
        logger.debug("Create file input frame...")
        ##### Frame 0 #####
        self.frame_file_path = tk.Frame(self.root)
        self.frames.append(self.frame_file_path)

        label_file_path = tk.Label(
            self.frame_file_path, 
            text="Select your tab-separated (*.tsv) file"
            )
        label_file_path.pack(pady=10)
        
        browse_button = tk.Button(self.frame_file_path, text="Browse", command=self.load_dataframe)
        browse_button.pack(pady=10)
        logger.debug("Create file input frame... ok")

        self.show_frame(0)


    def load_dataframe(self):
        """ Load the TSV file into a pandas DataFrame. """
        try:
            file_path = filedialog.askopenfilename(
                title="Select a File", filetypes=(("Tab-separated Files", "*.tsv"),
                                                   ("All Files", "*.*"))
                )

            if file_path and os.path.exists(file_path):
                self.file_path = file_path
                self.df = pd.read_csv(self.file_path, sep="\t", low_memory=False)

                # hide frame & generate the next ones
                self.frame_file_path.pack_forget()
                self.create_column_frames()
                self.show_frame(1) 
            else:
                messagebox.showerror("Error", f"Please check its location and name. Also, please make sure it's in the tab-separated format.")
                raise ValueError

        except:
            messagebox.showerror("Error", f"Failed to load file: {file_path}")
            logger.exception("Error reading input file %s", file_path)


    def create_fix_pairing_frame(self):
        """ Create an additional end frame to fix column pairing """
        ##### Frame 5 #####
        self.frame_fix_pairs = tk.Frame(self.root)
        self.frames.append(self.frame_fix_pairs)

        label_fix_pairs = tk.Label(
            self.frame_fix_pairs, 
            text="Which columns are the sample columns with intensity values?"
            )
        label_fix_pairs.pack(pady=10)
        
        self.fix_pairs_listbox = tk.Listbox(self.frame_fix_pairs, selectmode=tk.MULTIPLE)
        for column in self.df.columns:
            self.fix_pairs_listbox.insert(tk.END, column)
        self.fix_pairs_listbox.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

        self.frame_index += 1
        self.show_frame(self.frame_index)


    def create_column_frames(self):
        """ Create frames for selecting the right columns in the dataframe """
        ##### Frame 1 #####
        self.frame_seq_column = tk.Frame(self.root)
        self.frames.append(self.frame_seq_column)

        label_seq_column = tk.Label(
            self.frame_seq_column, 
            text="Which column contains the peptide sequence e.g. 'AAAAEGGDTAGDAK'?"
            )
        label_seq_column.pack(pady=10)
        
        self.seq_column_listbox = tk.Listbox(self.frame_seq_column, selectmode=tk.SINGLE)
        for column in self.df.columns:
            self.seq_column_listbox.insert(tk.END, column)
        self.seq_column_listbox.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)        


        ##### Frame 2 #####
        self.frame_protid_column = tk.Frame(self.root)
        self.frames.append(self.frame_protid_column)

        label_value = tk.Label(
            self.frame_protid_column, 
            text="Which column contains the protein id e.g. 'AT5G65010.2'?"
            )
        label_value.pack(pady=10)

        self.protid_column_listbox = tk.Listbox(self.frame_protid_column, selectmode=tk.SINGLE)
        for column in self.df.columns:
            self.protid_column_listbox.insert(tk.END, column)
        self.protid_column_listbox.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)


        ##### Frame 3 #####
        self.frame_columns_to_keep = tk.Frame(self.root)
        self.frames.append(self.frame_columns_to_keep)

        label_value = tk.Label(
            self.frame_columns_to_keep, 
            text="Which columns would you like to keep in the aggregated output file?"
            )
        label_value.pack(pady=10)

        self.columns_to_keep_listbox = tk.Listbox(self.frame_columns_to_keep, selectmode=tk.MULTIPLE)
        for column in self.df.columns:
            self.columns_to_keep_listbox.insert(tk.END, column)
        self.columns_to_keep_listbox.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)


        ##### Frame 4 #####
        self.frame_check_pair_columns = tk.Frame(self.root)
        self.frames.append(self.frame_check_pair_columns)

        label_value = tk.Label(
            self.frame_check_pair_columns, 
            text="Are these the correct sample columns?"
            )
        label_value.pack(pady=10)

        light_columns = [col for col in self.df.columns if "light intensity" in col.lower()]
        heavy_columns = [col for col in self.df.columns if "heavy intensity" in col.lower()]
        tree = ttk.Treeview(self.frame_check_pair_columns, columns=['light','heavy'], show='headings')
        self.pairs = list(zip(light_columns, heavy_columns))
        for col in ['light','heavy']:
            tree.heading(col, text=col)
            tree.column(col, width=100, anchor='center')   
        for pair in self.pairs:
            tree.insert("", "end", values=pair)
        tree.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

        button_fix = tk.Button(self.frame_check_pair_columns, text="Modify selection", command=self.create_fix_pairing_frame)
        button_fix.pack(side=tk.BOTTOM, padx=10)


    def show_frame(self, frame_number):
        """Show a specific frame based on index and adjust navigation buttons"""
        for frame in self.frames:
            frame.pack_forget()
        self.frames[frame_number].pack(fill=tk.BOTH, expand=True)

        if frame_number == 0:
            self.button_previous.config(state=tk.DISABLED)
            self.button_next.config(state=tk.DISABLED)
            self.button_finish.config(state=tk.DISABLED)
        elif frame_number == 1:
            self.button_previous.config(state=tk.DISABLED)
            self.button_next.config(state=tk.NORMAL)
            self.button_finish.config(state=tk.DISABLED)
        elif frame_number > 3: 
            self.button_previous.config(state=tk.NORMAL)
            self.button_next.config(state=tk.DISABLED)
            self.button_finish.config(state=tk.NORMAL)
        else:
            self.button_previous.config(state=tk.NORMAL)
            self.button_next.config(state=tk.NORMAL)
            self.button_finish.config(state=tk.DISABLED)


    def go_previous(self):
        """Go to the previous frame"""
        self.frame_index -= 1
        self.show_frame(self.frame_index)


    def check_frame_seq_column(self):
        """ Read & check seq_column field """
        selected = self.seq_column_listbox.curselection()
        if selected:
            self.seq_column = self.df.columns[selected[0]]  # Get the selected column
        else:
            messagebox.showerror("Input Error", "Please select a column.")
            return
        

    def check_frame_protid_column(self):
        """ Read & check protid_column field """
        selected = self.protid_column_listbox.curselection()
        if selected:
            self.protid_column = self.df.columns[selected[0]]  # Get the selected column
        else:
            messagebox.showerror("Input Error", "Please select a column.")
            return


    def check_frame_columns_to_keep(self):
        """ Read & check columns_to_keep field """
        selected = self.columns_to_keep_listbox.curselection()
        if selected:
            self.columns_to_keep = [self.df.columns[s] for s in selected]  # Get the selected column
        else:
            messagebox.showwarning("Input Warning", "No column was specified, proceeding without")


    def check_frame_fix_pairs(self):
        """ Read & check fix_pairs field """
        selected = self.fix_pairs_listbox.curselection()
        if selected:
            self.pairs = find_best_matching_pairs([self.df.columns[s] for s in selected])  # Get the selected column
            messagebox.showinfo("Input Information", f"New sample columns: {'\n\n'.join(['\n'.join(p) for p in self.pairs])}")
        else:
            messagebox.showerror("Input Error", "No columns specified, cannot continue")


    def go_next(self):
        """Go to the next frame"""
        if self.frame_index == 1:
            self.check_frame_seq_column()

        elif self.frame_index == 2:
            self.check_frame_protid_column()

        elif self.frame_index == 3:
            self.check_frame_columns_to_keep()

        self.frame_index += 1
        self.show_frame(self.frame_index)


    def finish(self):
        """Finish the process and show the selected columns"""

        if self.frame_index == 3:
            self.check_frame_columns_to_keep()

        elif self.frame_index == 5:
            self.check_frame_fix_pairs()
        
        if not self.seq_column or not self.protid_column:
            messagebox.showerror("Input Error", "Please select both columns.")
            return

        # Do something with the columns (e.g., display selected columns)
        print(f"File path: {self.file_path}")
        print(f"Sequence column: {self.seq_column}")
        print(f"Protein id column: {self.protid_column}")
        print(f"Columns to keep: {self.columns_to_keep}")
        print(f"Pairs: {self.pairs}")
        self.root.quit()

if __name__ == "__main__":

    root = tk.Tk()
    app = ColumnSelectorApp(root)
    root.mainloop()
