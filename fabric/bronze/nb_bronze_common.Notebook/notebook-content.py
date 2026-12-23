# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "jupyter",
# META     "jupyter_kernel_name": "python3.12"
# META   }
# META }

# MARKDOWN ********************

# # nb_bronze_common
# 
# Functions shared by the ingestion notebooks of the bronze layer (D17). It is not run on its own: each source notebook includes it with `%run nb_bronze_common`, so the functions are defined in the session of that notebook and use its default lakehouse, `lh_bronze`.
# 
# - **Input:** none.
# - **Output:** none; it only defines functions.
# 
# Rules of every download (step 4.1):
# 
# - the original file is saved unchanged in `Files/<source>/<date>/` (D16);
# - a file that already exists is never downloaded again or overwritten;
# - the file is written as `<name>.<run id>.part` and gets its final name only when complete, so a final name always means a complete file; the run id keeps two runs started at the same time from writing into the same temporary file;
# - limited retries with a growing wait, only for network errors that can go away (connection, timeout, HTTP 5xx and 429), and a generic User-Agent; a local error, such as a full disk or a missing permission, fails at once;
# - each complete file gets an entry in `_manifest.json` of its folder (D18): URL, final URL after the redirects, size, SHA-256, `Last-Modified` and download time, in UTC;
# - every run logs where it runs: workspace, default lakehouse and active value set of `vl_literary`, so the log of a deployed notebook proves that it is bound to its own workspace.

# CELL ********************

import hashlib
import http.client
import json
import logging
import os
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import notebookutils

LAKEHOUSE_ROOT = "/lakehouse/default"  # local mount of the default lakehouse in a notebook session
USER_AGENT = "literary-data-platform/0.1 (Python urllib)"  # generic: names the tool, not a person
TIMEOUT_SECONDS = 60
MAX_ATTEMPTS = 3
RETRY_WAIT_SECONDS = 10  # 10 s after the first failure, 20 s after the second
CHUNK_BYTES = 8 * 1024 * 1024  # the file is streamed: never more than 8 MB in memory
MANIFEST_NAME = "_manifest.json"
PART_SUFFIX = ".part"
RUN_ID = uuid.uuid4().hex[:8]  # one per session: names the temporary files of this run


class IncompleteDownload(ConnectionError):
    """The server closed the connection before sending the size it announced."""


def get_logger(name: str) -> logging.Logger:
    """Return a logger that prints every line once."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # Fabric already configures the root logger: avoid printing every line twice
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger


def log_run_context(logger: logging.Logger) -> None:
    """Log the workspace, the default lakehouse and the active value set this run uses."""
    context = notebookutils.runtime.context
    environment = notebookutils.variableLibrary.getLibrary("vl_literary").environment
    logger.info("Run %s in workspace %s, default lakehouse %s of workspace %s, vl_literary.environment = %s",
                RUN_ID, context["currentWorkspaceName"], context["defaultLakehouseName"],
                context["defaultLakehouseWorkspaceName"], environment)


def local_path(relative_path: str) -> str:
    """Path of the local mount for a path relative to the default lakehouse (`Files/...`)."""
    return f"{LAKEHOUSE_ROOT}/{relative_path}"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_date_to_utc(value: str | None) -> str | None:
    """Turn an HTTP date such as `Last-Modified` into ISO 8601 in UTC."""
    if not value:
        return None
    return parsedate_to_datetime(value).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_retryable(error: Exception) -> bool:
    if isinstance(error, urllib.error.HTTPError):
        return error.code >= 500 or error.code == 429  # a 404 or 403 does not go away by retrying
    # Network errors only: URLError (DNS, refused connection), timeouts, connections closed early,
    # truncated HTTP responses. A local OSError (full disk, permission) does not go away by waiting.
    return isinstance(error, (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException))


def with_retries(action, description: str, logger: logging.Logger):
    """Run `action`, trying again up to MAX_ATTEMPTS times when the error can go away."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return action()
        except Exception as error:
            if not _is_retryable(error) or attempt == MAX_ATTEMPTS:
                # The error alone, such as "HTTP Error 404: Not Found", does not say which URL failed.
                logger.error("%s failed (attempt %d of %d), no new attempt: %s",
                             description, attempt, MAX_ATTEMPTS, error)
                raise
            wait = RETRY_WAIT_SECONDS * attempt
            logger.warning("%s failed (attempt %d of %d): %s. New attempt in %d s",
                           description, attempt, MAX_ATTEMPTS, error, wait)
            time.sleep(wait)


def _open(url: str, method: str = "GET"):
    request = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS)  # follows the redirects


def head(url: str, logger: logging.Logger) -> dict:
    """Read the final URL after the redirects and the headers of a file, without downloading it."""
    def action():
        with _open(url, "HEAD") as response:
            size = response.headers.get("Content-Length")
            return {
                "final_url": response.geturl(),
                "last_modified_utc": http_date_to_utc(response.headers.get("Last-Modified")),
                "size_bytes": int(size) if size else None,
            }
    return with_retries(action, f"HEAD {url}", logger)


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(folder: str) -> list[dict]:
    path = local_path(f"{folder}/{MANIFEST_NAME}")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as file:
        return json.load(file)["files"]


def add_to_manifest(folder: str, entry: dict) -> None:
    """Add or replace the entry of one file; the manifest is also written as .part, then renamed."""
    entries = [e for e in read_manifest(folder) if e["file_name"] != entry["file_name"]]
    entries.append(entry)
    path = local_path(f"{folder}/{MANIFEST_NAME}")
    part_path = f"{path}.{RUN_ID}{PART_SUFFIX}"
    with open(part_path, "w", encoding="utf-8") as file:
        json.dump({"files": sorted(entries, key=lambda e: e["file_name"])}, file, indent=2)
    os.replace(part_path, path)


def _download_once(url: str, part_path: str) -> dict:
    """One attempt: stream the file into part_path, computing size and SHA-256 on the way."""
    digest = hashlib.sha256()
    size = 0
    with _open(url) as response, open(part_path, "wb") as file:  # "wb" drops what a failed attempt of this run wrote
        expected = response.headers.get("Content-Length")
        for chunk in iter(lambda: response.read(CHUNK_BYTES), b""):
            file.write(chunk)
            digest.update(chunk)
            size += len(chunk)
        if expected is not None and size != int(expected):
            raise IncompleteDownload(f"received {size} bytes of {expected}")
        return {
            "final_url": response.geturl(),
            "last_modified_utc": http_date_to_utc(response.headers.get("Last-Modified")),
            "size_bytes": size,
            "sha256": digest.hexdigest(),
        }


def download_to_bronze(url: str, folder: str, file_name: str, logger: logging.Logger) -> bool:
    """Save the file at `url` as `folder/file_name` unless it is already there.

    Returns True when the file was downloaded, False when it already existed.
    The duration in the manifest includes the waits between attempts.
    """
    final_path = local_path(f"{folder}/{file_name}")
    if os.path.exists(final_path):
        if not any(e["file_name"] == file_name for e in read_manifest(folder)):
            # The run stopped between the rename and the manifest: the file is complete
            # (it has its final name), so its entry is rebuilt instead of downloading it again.
            logger.warning("%s/%s has no manifest entry: recording it from the local file", folder, file_name)
            remote = head(url, logger)
            local_size = os.path.getsize(final_path)
            if remote["size_bytes"] != local_size:
                # The source has changed since the download: its headers do not describe the local file.
                logger.warning("%s/%s: %d bytes on disk, %s at the source: final URL and Last-Modified not recorded",
                               folder, file_name, local_size, remote["size_bytes"])
                remote = {"final_url": None, "last_modified_utc": None}
            add_to_manifest(folder, {
                "file_name": file_name,
                "url": url,
                "final_url": remote["final_url"],
                "last_modified_utc": remote["last_modified_utc"],
                "size_bytes": local_size,
                "sha256": sha256_of(final_path),
                "downloaded_at_utc": None,
                "recorded_at_utc": utc_now(),
            })
        logger.info("Skipped %s/%s: already downloaded", folder, file_name)
        return False

    os.makedirs(os.path.dirname(final_path), exist_ok=True)
    part_path = f"{final_path}.{RUN_ID}{PART_SUFFIX}"  # a .part of a run that died is left there, never reused
    started = time.monotonic()
    downloaded_at = utc_now()
    entry = with_retries(lambda: _download_once(url, part_path), f"Download of {url}", logger)
    os.replace(part_path, final_path)  # the final name only for a complete file
    seconds = round(time.monotonic() - started, 1)
    add_to_manifest(folder, {
        "file_name": file_name,
        "url": url,
        **entry,
        "downloaded_at_utc": downloaded_at,
        "recorded_at_utc": utc_now(),
        "duration_seconds": seconds,
    })
    logger.info("Downloaded %s/%s: %d bytes in %.1f s, sha256 %s",
                folder, file_name, entry["size_bytes"], seconds, entry["sha256"])
    return True

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
