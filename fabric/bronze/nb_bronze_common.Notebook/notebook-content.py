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
# Functions shared by the ingestion notebooks of the bronze layer (D17). It is not run on its own: each source notebook includes it with `%run nb_bronze_common`, so the functions are defined in the session of that notebook and use its default lakehouse.
# 
# - **Input:** none.
# - **Output:** none; it only defines functions.
# 
# For now it holds the logger setup. The download rules of step 4.1 are added next.

# CELL ********************

import logging


def get_logger(name: str) -> logging.Logger:
    """Return a logger that prints every line once, with the time in UTC."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # Fabric already configures the root logger: avoid printing every line twice
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "jupyter_python"
# META }
