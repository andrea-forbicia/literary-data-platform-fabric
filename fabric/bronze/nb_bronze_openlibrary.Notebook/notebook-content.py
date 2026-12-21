# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "jupyter",
# META     "jupyter_kernel_name": "python3.12"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "bb9d3104-605c-4280-919e-b398ee8309ec",
# META       "default_lakehouse_name": "lh_bronze",
# META       "default_lakehouse_workspace_id": "16835d1c-c0af-4ac3-acbd-8338d6304cf7",
# META       "known_lakehouses": [
# META         {
# META           "id": "bb9d3104-605c-4280-919e-b398ee8309ec"
# META         }
# META       ]
# META     }
# META   }
# META }

# MARKDOWN ********************

# # nb_bronze_openlibrary
# 
# Downloads the Open Library monthly dumps and saves them unchanged in the bronze layer.
# 
# - **Input:** the dumps named in `openlibrary_dump_names` of the variable library `vl_literary`, at the URL `openlibrary_dump_url_template` (`docs/dataset.md`).
# - **Output:** `Files/openlibrary/<date>/ol_dump_<name>_<date>.txt.gz` and the `_manifest.json` of the folder, in the default lakehouse, `lh_bronze`.
# 
# - **Exit value:** `true` when the run downloaded at least one new dump file, `false` when every file was already in bronze. `pl_load_all` reads it to run staging and silver of Open Library only for a new dump (D85).
# 
# The `_latest` URL of a dump redirects to a dated file on archive.org: the date of the dump and the original file name are read from that redirect, and the dated URL is the one downloaded, so all the files of a run come from the same monthly dump. The download rules are in `nb_bronze_common` (step 4.1). The full set is about 5 GB (D19).

# CELL ********************

%run nb_bronze_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

import re

import notebookutils

logger = get_logger("nb_bronze_openlibrary")  # defined in nb_bronze_common
log_run_context(logger)

variables = notebookutils.variableLibrary.getLibrary("vl_literary")
url_template = variables.openlibrary_dump_url_template
dump_names = [name.strip() for name in variables.openlibrary_dump_names.split(",") if name.strip()]
source_folder = variables.bronze_openlibrary_path  # Files/openlibrary (D16)

# Example of a dated URL: https://ia800603.us.archive.org/1/items/ol_dump_2026-11-30/ol_dump_works_2026-11-30.txt.gz
DATED_FILE = re.compile(r"/(ol_dump_[a-z_-]+_(\d{4}-\d{2}-\d{2})\.txt\.gz)$")

new_files = 0
for name in dump_names:
    latest_url = url_template.replace("{name}", name)
    dated_url = head(latest_url, logger)["final_url"]
    match = DATED_FILE.search(dated_url)
    if match is None:
        raise ValueError(f"{latest_url} redirects to {dated_url}: no dated file name, the date folder cannot be chosen")
    file_name, dump_date = match.groups()
    logger.info("%s -> %s", latest_url, dated_url)
    if download_to_bronze(dated_url, f"{source_folder}/{dump_date}", file_name, logger):
        new_files += 1

logger.info("New dump files downloaded: %d of %d", new_files, len(dump_names))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# MARKDOWN ********************

# Exit value read by the If Condition activity of `pl_load_all` (D85). It must be the last cell: `exit` ends the run.

# CELL ********************

notebookutils.notebook.exit("true" if new_files > 0 else "false")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
