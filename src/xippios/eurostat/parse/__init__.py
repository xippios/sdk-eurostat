"""Parsers for Eurostat dissemination API, one module per file kind (sdk-core ADR-0020).

Layer 1's second part (sdk-core ADR-0020 decision 1): a bulk task streams a file to disk with
core's ``download``, and a parser here reads it, without a request. ``sdmx_csv`` reads
SDMX-CSV 1.0, the SDMX 2.1 API's ``format=SDMX-CSV`` answer that ``download_dataset``
writes, plain or gzip-compressed, with ``parse_sdmx_csv(path)``. ``sdmx_structure`` reads
an SDMX-ML 2.1 structure message, the answer of a structure query that the wrappers of
``api.sdmx`` hand it, with ``parse_sdmx_structure(content, endpoint=...)`` (ADR-0001).
"""

from xippios.eurostat.parse.sdmx_csv import parse_sdmx_csv
from xippios.eurostat.parse.sdmx_structure import parse_sdmx_structure

__all__ = ["parse_sdmx_csv", "parse_sdmx_structure"]
