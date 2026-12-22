# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "jupyter",
# META     "jupyter_kernel_name": "python3.12"
# META   },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # nb_refresh_semantic_model
# 
# Refreshes the Direct Lake semantic model `sm_literary`, so that the report shows the gold just loaded (D96, D97). For a Direct Lake model the refresh copies no data: it points every table of the model to the latest version of its Delta table in `wh_gold` (framing). Automatic updates of the model are off (D96), so without this step the report keeps the previous load.
# 
# - **Input:** the semantic model `sm_literary` in the workspace of the run.
# - **Output:** no table. The model is reframed; the notebook logs the request, its status and its duration, and fails when the refresh does not end as completed.
# 
# How it works:
# 
# - the workspace comes from the context of the run, so no name or ID is written in the code; the notebook has no default lakehouse;
# - `refresh_dataset` of semantic link asks for the refresh with the identity the notebook runs with: no connection and no credential (D97); it returns the ID of the request without waiting;
# - the notebook polls `get_refresh_execution_details` until the request ends, for at most `MAX_WAIT_SECONDS`.
# 
# Run by `pl_load_gold` after `load_gold`, only when gold loaded. It changes no data, so it can be rerun at any time.

# CELL ********************

import logging
import time

import notebookutils
import sempy.fabric as fabric

SEMANTIC_MODEL = "sm_literary"
REFRESH_TYPE = "full"  # for Direct Lake only metadata (framing): checked with the duration of the first run (D97)
MAX_WAIT_SECONDS = 600  # below the 15 min timeout of the activity (D87)
POLL_SECONDS = 5
RUNNING = "Unknown"  # status of a request still in progress, as in the enhanced refresh API of Power BI
SUCCEEDED = "Completed"

logger = logging.getLogger("nb_refresh_semantic_model")
logger.setLevel(logging.INFO)
logger.propagate = False  # Fabric already configures the root logger: avoid printing every line twice
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

context = notebookutils.runtime.context
workspace_id = context["currentWorkspaceId"]
logger.info("Workspace %s, semantic model %s, refresh type %s",
            context["currentWorkspaceName"], SEMANTIC_MODEL, REFRESH_TYPE)

started = time.monotonic()
request_id = fabric.refresh_dataset(SEMANTIC_MODEL, workspace=workspace_id, refresh_type=REFRESH_TYPE)
logger.info("Refresh request %s", request_id)

deadline = started + MAX_WAIT_SECONDS
while True:
    time.sleep(POLL_SECONDS)
    details = fabric.get_refresh_execution_details(SEMANTIC_MODEL, request_id, workspace=workspace_id)
    logger.info("Status %s (%s)", details.status, details.extended_status)
    if details.status != RUNNING:
        break
    if time.monotonic() > deadline:
        raise TimeoutError(f"Refresh of {SEMANTIC_MODEL} not finished after {MAX_WAIT_SECONDS} s (request {request_id})")
seconds = round(time.monotonic() - started, 1)

logger.info("Refresh ended with status %s in %.1f s (start %s, end %s, attempts %s)",
            details.status, seconds, details.start_time, details.end_time, details.number_of_attempts)
if details.status != SUCCEEDED:
    raise RuntimeError(f"Refresh of {SEMANTIC_MODEL} ended with status {details.status}: "
                       f"{details.messages.to_string() if details.messages is not None else 'no message'}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
