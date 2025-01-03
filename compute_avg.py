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
import argparse
import logging
from itertools import combinations
import numpy as np
import pandas as pd
import tkinter as tk
from user_input import ColumnSelectorApp

# Set up logger
logger = logging.getLogger(__name__)
stream_handler = logging.StreamHandler()
stream_handler.setFormatter(
    logging.Formatter('[%(asctime)s] %(levelname)s :: %(message)s', "%Y-%m-%d %H:%M:%S")
)
logger.addHandler(stream_handler)


def parse_arguments() -> argparse.Namespace:
    """Define & collect arguments & set default values

    Returns:
        argparse Namespace: all arguments given (or default) at execution
    """

    parser = argparse.ArgumentParser(
        description="command line example: "
        + os.path.abspath(__file__)
        + " [-i /path/to/combined_ion_label_quant.tsv -o /path/to/outdir --verbose 2]",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument(
        "-i",
        "--input_file",
        help="absolute or relative path to the combined_ion_label_quant.tsv file",
        type=str,
        default=None,
    )
    parser.add_argument(
        "-o",
        "--outdir",
        help="absolute or relative path to the output directory",
        type=str,
        default="results/",
    )
    parser.add_argument(
        "--verbose",
        help="verbose mode",
        type=int,
        default=1,
        choices=[0,1,2],
    )

    return parser.parse_args()


def read_tsv(myfile: str) -> pd.DataFrame:
    """Read a tsv file as dataframe"""
    logger.info("Reading %s", myfile)
    df = pd.read_csv(myfile, sep="\t", low_memory=False)
    # DtypeWarning: mixed types. Specify dtype option on import or set low_memory=False.
    logger.debug("\n%s", df.head(n=3))
    return df

def get_sample_columns(columns: list[str], suffixes: list[str]) -> list[str]:
    """Identify all columns matching any suffix provided"""
    samples = [s for s in columns if any(map(s.endswith, suffixes))]
    return samples

def get_sample_pair_columns(samples: list[str]) -> list[tuple[str]]:
    """Assuming we have an even number and identical order, match up column names as tuples"""
    nb_pairs = int(len(samples)/2)
    sample_pairs = [(samples[i],samples[i+nb_pairs]) for i in range(nb_pairs)]
    logger.info("Found %d samples:\n%s", nb_pairs, sample_pairs)
    return sample_pairs

def compute_ratios(df: pd.DataFrame, column_pairs: list[tuple[str]]) -> pd.DataFrame:
    """Compute ratio between column pairs of a dataframe as a/(a+b) for [(a,b)]
       If both a and b are NaN, return NaN, else replace NaN by 0
    """
    logger.info("Computing ratios...")
    ratios = pd.DataFrame()
    for l,h in column_pairs:
        new_name = l.replace('Light Intensity','')
        ratios[new_name] = df[l].fillna(0)/(df[[l,h]].sum(axis=1))
    return ratios

def is_prefix(p1: str, p2: str) -> bool:
    """Check if 2 strings are substrings of each other"""
    return p2.startswith(p1) or p1.startswith(p2)

def group_sequences(df: pd.DataFrame, groupby: str, seqcol: str) -> pd.DataFrame:
    """
    groupby='Protein'
    seqcol='Peptide Sequence'
    """
    #    Condititions:
    #      - protein column has to match (i.e. same protein id)
    #      - identical Nter (i.e. one is a subset of the other)
    logger.info("Grouping peptides according to Nter & protein id...")
    groups = pd.DataFrame(index=df.index, columns=['Group'])
    counter = 1
    for protein, protein_group in df.groupby(groupby):
        if protein_group.shape[0] < 2:
            logger.debug("%s - single, group: %d", protein, counter)
            for i in protein_group.index:
                groups.loc[i,'Group'] = counter
                counter += 1
        else:
            pairs = list(combinations(protein_group.index.to_list(), 2))
            for i,j in pairs:
                if is_prefix(df.loc[i,seqcol],df.loc[j,seqcol]):
                    if groups.loc[i,'Group']:
                        groups.loc[j,'Group'] = groups.loc[i,'Group']
                    elif groups.loc[j,'Group']:
                        groups.loc[i,'Group'] = groups.loc[j,'Group']
                    else:
                        groups.loc[i,'Group'] = counter
                        groups.loc[j,'Group'] = counter
                        counter += 1
            for i in protein_group.index:
                if groups.loc[i,'Group'] == 0:
                    groups.loc[i,'Group'] = counter
                    counter += 1
            logger.debug("%s - multiple %d, groups: %s",  protein, protein_group.shape[0],
                         groups.loc[protein_group.index].Group.unique())
    logger.info("Found a total of %d groups",  len(groups.Group.unique()))
    return groups

def define_aggr_dict(seqcol: str, ratiocols: list[str], cols2keep: list[str]) -> \
                                                            dict[str, pd.NamedAgg]:
    """seqcol is the column used to count occurences, ratiocols are subject to average
       std, ste and counts calculations, any column names in cols2keep are added as unique
       occurences
    """
    agg_dict = {}
    agg_dict['Peptide Sequence'] = pd.NamedAgg(
        column=seqcol, aggfunc=lambda x: x.loc[x.str.len().idxmax()])
    agg_dict['Count'] = pd.NamedAgg(column=seqcol, aggfunc='size')
    for col in ratiocols:
        # with .dropna() we exclude lines with no value for light and heavy
        agg_dict[f'Mean {col}'] = pd.NamedAgg(
            column=col, aggfunc=lambda x: x.dropna().mean())
        agg_dict[f'SD {col}'] = pd.NamedAgg(
            column=col, aggfunc=lambda x: x.dropna().std())
        agg_dict[f'N {col}'] = pd.NamedAgg(
            column=col, aggfunc=lambda x: x.dropna().count())
        agg_dict[f'SE {col}'] = pd.NamedAgg(
            column=col, aggfunc=lambda x: x.dropna().std() / np.sqrt(x.dropna().count()))
    for col in cols2keep:
        agg_dict[col] = pd.NamedAgg(column=col, aggfunc=lambda x: ", ".join(map(str,x.unique())))
    return agg_dict

def main(myfile: str, outdir: str) -> None:
    """Main function of this script. Runs 3 main steps:
        1. read intput tsv file
        2. compute ligth fraction
        3. aggregate fractions over peptide groups
        4. save results as files within outdir

    Args:
        myfile (str): combined_ion_label_quant.tsv file
        outdir (str): path to output directory (created if non-existant)

    Returns:
        None
    """

    if not myfile:
        root = tk.Tk()
        app = ColumnSelectorApp(root)
        root.mainloop()
        df = app.df
        seqcol = app.seq_column
        protidcol = app.protid_column
        cols2keep = app.columns_to_keep
        sample_pairs = app.pairs
    else:
        seqcol: str = 'Peptide Sequence'
        protidcol: str = 'Protein'
        samplecol_suffixes: list[str] = ['Light Intensity', 'Heavy Intensity']
        cols2keep: list[str] = ['Protein', 'Start', 'Protein ID', 'Entry Name', 'Gene',
                                'Protein Description', 'Mapped Genes', 'Mapped Proteins']

        ####################################################
        # Step 0 - Read input file
        df = read_tsv(myfile)

        # 1. identify sample columns (finish with one of the terms in sample_suffixes list)
        samples = get_sample_columns(df.columns.to_list(), samplecol_suffixes)
        if len(samples)%2 != 0:
            logger.error("Identified an uneven number of sample columns: %s", samples)
            raise AssertionError(f"Identified an uneven number of sample columns: {samples}")

        # 2. find matching light/heavy columns (assumption: all light then all heavy
        #    columns are listed and in the same order)
        sample_pairs = get_sample_pair_columns(samples)


    ####################################################
    # Step 1 - Calculate light fraction

    # 3. calculate ratio light/(light+heavy)
    #    _if light or heavy is missing, replace with 0; if both are missing, leave NaN_
    df_ratios = compute_ratios(df, sample_pairs)
    ratiocols = df_ratios.columns.to_list()
    df = pd.concat([df,df_ratios], axis=1)


    ####################################################
    # Step 2 - Aggregate over peptides from a same group

    # 1. Identify peptide groups
    #    Condititions:
    #      - protein column has to match (i.e. same protein id)
    #      - identical Nter (i.e. one is a subset of the other)
    df = pd.concat([df, group_sequences(df, protidcol, seqcol)], axis=1)

    # 2. Compute stats (counts, average, std and standard error) per sample and per group
    #    Count: Number of peptides within a group (same for all sample measurements)
    #    Mean: Average over all peptides
    #    SD: Standard deviation over all peptides
    #    N: Number of non-NaN peptides within a group (not the same for all samples)
    #    SE: Standard error over all peptides (SD/sqrt(N))
    logger.info("Aggregating groups...")

    agg_dict = define_aggr_dict(seqcol, ratiocols, cols2keep)

    aggregated_df = (
        df.groupby(['Group'])
        .agg(**agg_dict)
        .reset_index()
        .set_index('Group')
    )
    logger.debug("Aggregation: ok")

    # 3. rename columns so that we have MultiIndex columns
    logger.debug("Renaming columns...")
    new_columns = []
    initial = True
    for col in aggregated_df.columns:
        if (col.startswith('Mean ') or col.startswith('SD ') or
            col.startswith('SE ') or col.startswith('N ')):
            initial=False
            new_columns.append(tuple(col.split(' ', 1)[::-1]))
            # e.g. ['MW_Oct2023_Naa20_KO_RepBio1', 'SE']
        else:
            if not initial:
                new_columns.append(('Other information', col))
            else:
                new_columns.append(('', col))
    aggregated_df.columns = pd.MultiIndex.from_tuples(new_columns)
    logger.debug("Renaming columns: ok")


    ####################################################
    # Step 3 - Write results to file

    os.makedirs(outdir, exist_ok=True)

    # put interesting columns first
    important_columns = ['Group'] + cols2keep +\
          ratiocols + [pp for p in sample_pairs for pp in p]
    for i,colname in enumerate(important_columns):
        df.insert(i, colname, df.pop(colname))
    logger.debug("Reorder columns: ok")

    logger.info("Writing to files...")
    df.to_csv(os.path.join(outdir,"combined_ion_label_quant.tsv"),sep="\t",index=False)
    aggregated_df.to_excel(os.path.join(outdir,"combined_ion_label_quant_aggr.xlsx"))
    logger.info("Done!")

if __name__ == "__main__":

    args = parse_arguments()

    if args.verbose == 0:
        logger.setLevel(logging.WARNING)
        # change logger level here: DEBUG, INFO, WARNING, ERROR, CRITICAL
    elif args.verbose == 1:
        logger.setLevel(logging.INFO)
    elif args.verbose == 2:
        logger.setLevel(logging.DEBUG)

    try:
      main(args.input_file, args.outdir)
    except:
      logger.exception("Something went wrong...")    
      time.sleep(30)
      raise
