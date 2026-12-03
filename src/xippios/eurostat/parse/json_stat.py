"""``parse_json_stat``: a JSON-stat 2.0 dataset file, plain or gzip-compressed, as cubes.

The file kind ``json-stat``: the SDMX 2.1 API's answer to ``format=JSON``, "JSON for
JSON-stat" (the user guide's ``sdmx2-1/data-query.md``), as ``download_dataset`` writes it
with ``format=DataFormat.JSON``. It is one JSON document, the dataset that the Statistics
API answers too, which ``models.Cube`` mirrors, so the file is read whole, never row by row
as an SDMX-CSV file is: a caller who wants a large dataset row by row downloads it as
SDMX-CSV. ``parse_json_stat`` returns it as conventions §2 types a parser, a list, of one
``Cube``. A file that starts with gzip's magic bytes is decompressed as it is read, by the
standard library's ``gzip``; its name says nothing. The module exports that one parser
(conventions §2); ``_read_updated``, the package's own, gives the dataset's ``updated`` as
Eurostat printed it and as read, ``download_dataset``'s ``meta.vintage`` and
``meta.published_at``, from one read of the file and without the cube, since ``Cube`` reads
it into a time and keeps no text beside it.
"""

import gzip
import json
import os
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any

from xippios.core import ValidationError, parse

from xippios.eurostat._client import SOURCE
from xippios.eurostat.models import Cube

__all__ = ["FILE_KIND", "parse_json_stat"]

FILE_KIND = "json-stat"
"""The file kind, named in a parse error."""

GZIP_MAGIC = b"\x1f\x8b"
"""The first two bytes of a gzip file (RFC 1952)."""


def _refuse(path: Path, reason: str) -> ValidationError:
    """A refusal worded as ``parse_sdmx_csv`` words its own: ``"eurostat: <file> <reason>"``."""
    return ValidationError(f"{SOURCE}: {path.name} {reason}", raw="", source=SOURCE)


def _document(path: Path) -> Any:
    """The file's JSON document, decompressed first where it is a gzip file.

    Raises:
        ValidationError: The file is a cut or damaged gzip file, or no UTF-8 JSON.
    """
    data = path.read_bytes()
    if data.startswith(GZIP_MAGIC):
        try:
            data = gzip.decompress(data)
        except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
            raise _refuse(path, f"is not a whole gzip file: {exc}") from None
    try:
        return json.loads(data)
    except UnicodeDecodeError as exc:
        raise _refuse(path, f"is not UTF-8 text: {exc.reason}") from None
    except json.JSONDecodeError as exc:
        raise _refuse(path, f"is not JSON: {exc.msg}, line {exc.lineno}") from None


def parse_json_stat(path: str | os.PathLike[str]) -> list[Cube]:
    """Read a JSON-stat 2.0 dataset file whole, as a list of one ``Cube``.

    Plain or gzip-compressed, told by the file's first two bytes, not by its name. The list
    is conventions §2's form of a parser; the file holds one dataset.

    Args:
        path: The file, e.g. ``result.data.path`` of ``download_dataset`` with
            ``format=DataFormat.JSON``, or ``"apro_mk_cola.json.gz"``.

    Raises:
        ValidationError: The file is no JSON-stat dataset as ``Cube`` reads it, no JSON or
            not UTF-8, or a gzip file cut short or damaged.
    """
    return [parse(Cube, _document(Path(path)), source=SOURCE, endpoint=FILE_KIND)]


def _read_updated(path: str | os.PathLike[str]) -> tuple[str | None, datetime | None]:
    """The dataset's ``updated`` as Eurostat printed it and as read, from one read of the file.

    The text, e.g. ``"2026-10-05T23:00:00+0200"``, is ``meta.vintage`` of
    ``download_dataset``, the release as upstream states it, and the time, with the zone it
    prints, its ``meta.published_at`` (conventions §4). The file is read whole once, as JSON
    is, and the dataset is not validated: ``parse_json_stat`` does that.

    Returns:
        ``(printed, read)``; ``(None, None)`` for a document without ``updated``.

    Raises:
        ValidationError: As ``parse_json_stat`` raises it for a file that is no JSON, or an
            ``updated`` that is no ISO 8601 time, naming the file and never the text.
    """
    file = Path(path)
    document = _document(file)
    printed = document.get("updated") if isinstance(document, dict) else None
    if not isinstance(printed, str):
        return None, None
    try:
        return printed, datetime.fromisoformat(printed)
    except ValueError:
        raise _refuse(file, "has an updated that is not an ISO 8601 time") from None
