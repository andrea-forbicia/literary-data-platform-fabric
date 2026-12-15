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
# - **Input:** the public URLs of the Open Library dumps (`docs/dataset.md`).
# - **Output:** the original files and a manifest in the Files area of the default lakehouse, `lh_bronze`, one folder per source and date.
# 
# The download is not implemented yet (phase 4). For now the notebook only logs the context it runs in: workspace, default lakehouse and the active value set of `vl_literary`. Steps 3.6 and 3.7 use this log to check that a notebook deployed to a workspace is bound to the lakehouse of that same workspace and reads the value set of that workspace.

# CELL ********************

import logging

import notebookutils

logger = logging.getLogger("nb_bronze_openlibrary")
logger.setLevel(logging.INFO)
logger.propagate = False  # Fabric already configures the root logger: avoid printing every line twice
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)

# Log only the workspace and lakehouse entries of the runtime context.
context = notebookutils.runtime.context
for key in sorted(context):
    if "workspace" in key.lower() or "lakehouse" in key.lower():
        logger.info("%s = %s", key, context[key])

# Log the value of the active value set of the variable library (D15): default, dev or main.
variables = notebookutils.variableLibrary.getLibrary("vl_literary")
logger.info("vl_literary.environment = %s", variables.environment)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
