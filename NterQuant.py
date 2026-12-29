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
This is the main entry point of the MassSpec project NterQuant.

Usage:
`python3 this_script.py -h` for details.

Inputs (a mix of both is fine):
- raw experiment files (*.tsv), e.g. examples/combined_ion_label_quant.tsv
- previously saved state files (*.ntq) written by a previous run

Outputs (in --outdir):
- one formatted Excel workbook with the fused results
- one .ntq state file per new experiment (disable with --no-state)

If no input is given on the command line (and none in config.yaml), a GUI is
opened to select the inputs.

Requirements:
- python3 (tested with v3.12)
- pandas (tested with v2.2.3)
- numpy (tested with v2.1.3)
"""

import sys

from nterquant.cli import main

if __name__ == "__main__":
    sys.exit(main())
