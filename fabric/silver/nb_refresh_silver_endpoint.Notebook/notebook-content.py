# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "jupyter",
# META     "jupyter_kernel_name": "python3.12"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "f8061942-c7ba-459b-8153-01f8b0ce19ea",
# META       "default_lakehouse_name": "lh_silver",
# META       "default_lakehouse_workspace_id": "16835d1c-c0af-4ac3-acbd-8338d6304cf7",
# META       "known_lakehouses": [
# META         {
# META           "id": "f8061942-c7ba-459b-8153-01f8b0ce19ea"
# META         }
# META       ]
# META     }
# META   }
# META }

# MARKDOWN ********************

# # nb_refresh_silver_endpoint
# 
# Refreshes the metadata of the SQL analytics endpoint of the default lakehouse, `lh_silver`, so that `usp_load_gold` reads the last version of every silver table (D86). The endpoint syncs the Delta tables asynchronously: without this step, gold could load a version written before the last run of the silver notebooks, with no error.
# 
# - **Input:** the default lakehouse of the notebook, `lh_silver`, and its SQL analytics endpoint, found with the Fabric REST API.
# - **Output:** no table. The REST call refreshes the endpoint; the notebook logs the result of every table and fails when a table did not sync or when no table is returned.
# 
# How it works:
# 
# - the IDs of the workspace and of the lakehouse come from the context of the run, so no name or ID is written in the code;
# - the call runs with the identity the notebook runs with, through the REST client of semantic link: no connection and no credential (D86);
# - the refresh can be a long-running operation (HTTP 202): the notebook then polls the operation until it ends, for at most `MAX_WAIT_SECONDS`, and reads its result.
# 
# Run by `pl_load_gold` after the checks and before `load_gold`. It changes no data, so it can be rerun at any time.

# CELL ********************

import logging
import time
from collections import Counter
from urllib.parse import urlparse

import notebookutils
import sempy.fabric as fabric

MAX_WAIT_SECONDS = 600  # below the 15 min timeout of the activity (D87)
DEFAULT_POLL_SECONDS = 10

logger = logging.getLogger("nb_refresh_silver_endpoint")
logger.setLevel(logging.INFO)
logger.propagate = False  # Fabric already configures the root logger: avoid printing every line twice
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)


def check_status(response, expected: tuple[int, ...]) -> None:
    """Fail with the method, the URL and the body when the HTTP status is not the expected one."""
    if response.status_code not in expected:
        raise RuntimeError(f"{response.request.method} {response.url}: HTTP {response.status_code} {response.text[:500]}")


def relative(url: str) -> str:
    """Path and query of an absolute URL, as the REST client expects them."""
    parts = urlparse(url)
    return f"{parts.path}?{parts.query}" if parts.query else parts.path


def wait_for_operation(client, response):
    """Poll a long-running operation (HTTP 202) until it ends, and return the response with its result."""
    operation_url = response.headers["Location"]
    deadline = time.monotonic() + MAX_WAIT_SECONDS
    while True:
        time.sleep(int(response.headers.get("Retry-After", DEFAULT_POLL_SECONDS)))
        response = client.get(relative(operation_url))
        check_status(response, (200,))
        status = response.json().get("status")
        logger.info("Refresh operation: %s", status)
        if status == "Succeeded":
            break
        if status in ("Failed", "Undefined"):
            raise RuntimeError(f"Refresh of the SQL analytics endpoint ended with status {status}: {response.text[:500]}")
        if time.monotonic() > deadline:
            raise TimeoutError(f"Refresh of the SQL analytics endpoint not finished after {MAX_WAIT_SECONDS} s")
    result = client.get(relative(operation_url) + "/result")
    check_status(result, (200,))
    return result

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }

# CELL ********************

context = notebookutils.runtime.context
workspace_id = context["currentWorkspaceId"]
lakehouse_id = context["defaultLakehouseId"]
logger.info("Workspace %s, default lakehouse %s (%s)",
            context["currentWorkspaceName"], context["defaultLakehouseName"], lakehouse_id)

client = fabric.FabricRestClient()

lakehouse = client.get(f"/v1/workspaces/{workspace_id}/lakehouses/{lakehouse_id}")
check_status(lakehouse, (200,))
endpoint_id = lakehouse.json()["properties"]["sqlEndpointProperties"]["id"]
logger.info("SQL analytics endpoint %s", endpoint_id)

started = time.monotonic()
response = client.post(f"/v1/workspaces/{workspace_id}/sqlEndpoints/{endpoint_id}/refreshMetadata", json={})
check_status(response, (200, 202))
if response.status_code == 202:
    response = wait_for_operation(client, response)
seconds = round(time.monotonic() - started, 1)

tables = response.json().get("value", [])
for table in tables:
    logger.info("%s: %s, last successful sync %s",
                table.get("tableName"), table.get("status"), table.get("lastSuccessfulSyncDateTime"))
logger.info("Refresh done in %.1f s, tables by status: %s", seconds, dict(Counter(t.get("status") for t in tables)))

if not tables:
    # lh_silver always has tables: an empty list means the sync of the endpoint cannot be confirmed,
    # and gold must not load from a stale endpoint (D86, review of phase 9).
    raise RuntimeError("The refresh of the SQL analytics endpoint returned no table")
failed = [t for t in tables if t.get("status") == "Failure"]
if failed:
    raise RuntimeError(f"{len(failed)} tables did not sync: {[(t.get('tableName'), t.get('error')) for t in failed]}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
