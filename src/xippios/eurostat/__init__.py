"""Public API: ``__version__`` and the task functions re-exported here (conventions §2).

Upstream: Eurostat dissemination API. ``parse.parse_sdmx_csv`` and ``parse.parse_json_stat``
read the files the bulk task ``download_dataset`` writes, SDMX-CSV and JSON-stat.
"""

from xippios.eurostat._version import __version__
from xippios.eurostat.tasks import (
    download_dataset,
    get_data,
    get_dataset_structure,
    list_categories,
    list_categorisations,
    list_codes,
    list_dataflows,
    list_dataset_codes,
    list_datasets,
    list_folders,
)

__all__ = [
    "__version__",
    "download_dataset",
    "get_data",
    "get_dataset_structure",
    "list_categories",
    "list_categorisations",
    "list_codes",
    "list_dataflows",
    "list_dataset_codes",
    "list_datasets",
    "list_folders",
]
