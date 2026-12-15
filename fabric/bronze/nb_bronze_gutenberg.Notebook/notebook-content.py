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

# # nb_bronze_gutenberg
# 
# Downloads the Project Gutenberg catalogue from the PGLAF mirror and saves it unchanged in the bronze layer.
# 
# - **Input:** `pg_catalog.csv.gz` at the URL `gutenberg_catalog_url` of the variable library `vl_literary` (`docs/dataset.md`).
# - **Output:** `Files/gutenberg/<date>/pg_catalog.csv.gz` and its `_manifest.json` in the default lakehouse, `lh_bronze`. The date is the `Last-Modified` of the file, in UTC (D20).
# 
# The download rules are in `nb_bronze_common` (step 4.1). A rerun with an unchanged catalogue downloads nothing.

# CELL ********************

%run nb_bronze_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

import notebookutils

logger = get_logger("nb_bronze_gutenberg")  # defined in nb_bronze_common
log_run_context(logger)

variables = notebookutils.variableLibrary.getLibrary("vl_literary")
catalog_url = variables.gutenberg_catalog_url
source_folder = variables.bronze_gutenberg_path  # Files/gutenberg (D16)

# The date folder is the publication date of the catalogue, not the date of the run (D20).
headers = head(catalog_url, logger)
if headers["last_modified_utc"] is None:
    raise ValueError(f"{catalog_url} has no Last-Modified header: the date folder cannot be chosen")
folder = f"{source_folder}/{headers['last_modified_utc'][:10]}"
file_name = catalog_url.rsplit("/", 1)[-1]

downloaded = download_to_bronze(catalog_url, folder, file_name, logger)  # assigned: the notebook would print True or False

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
