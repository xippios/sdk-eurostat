"""Eurostat's refusals: the fault model and its parsing, and ``AsynchronousResponse``.

``_client.classify`` maps them onto the family's taxonomy (conventions §5, sdk-core ADR-0031); this
module reads them, and holds the one failure mode of the package's own,
``AsynchronousResponse``, Eurostat's distinct and documented answer to a query that it will
treat asynchronously (``asynchronous-api.md``). The shapes, from the user guide
(``docs/upstream/user-guide/api-detailed-guidelines/api-statistics.md``, "Error messages
returned in case of invalid queries", "The geoLevel parameter" and "Asynchronous response
in case of big extractions"; ``asynchronous-api.md`` beside it and ``api-faq.md``, "Case 2:
Invalid query", for the SOAP fault) and from the answers recorded under
``tests/fixtures/get_data/`` on both bases, where Eurostat answers otherwise than the guide
documents (``docs/upstream/OBSERVED.md``, "The refusal of `geo` with `geoLevel` comes as an
array", "The asynchronous answer comes as an `error` array" and "The Comext base judges a
query's size before its dimensions"):

- ``{"error": [{"status": 404, "id": 100, "label": "ERR_NOT_FOUND_4: ..."}]}``, an array
  of faults: recorded for an unknown dataset (HTTP 404, ``unknown_dataset.json``, and
  ``DS-000000_unknown_dataset.json`` on the Comext base), an unknown dimension (HTTP 400, id
  150, ``unknown_dimension.json``, and ``DS-059358_AT_10411200_geo.json`` on the Comext
  base) and ``geo`` together with ``geoLevel`` (HTTP 400, id 400,
  ``geo_with_geo_level.json``).
- ``{"error": [{"status": 413, "id": 413, "label": "EXTRACTION_TOO_BIG: ..."}]}``, the
  same array at HTTP 413: an extraction over Eurostat's limit, "estimated 151971120 rows,
  max authorised is 5000000", which the Comext base answers before it checks the
  dimensions, to a filter on a dimension the dataset lacks too
  (``DS-059358_unknown_dimension_too_big.json``).
- ``{"error": {"status": "400", "label": "'geo' parameter and 'geoLevel' parameter ..."}}``,
  one fault as an object, its status as text and without an id: how the user guide
  documents the answer to ``geo`` with ``geoLevel``, which the service answers with the
  array above, and both shapes are read.
- ``{"error": [{"status": 413, "id": 413, "label": "ASYNCHRONOUS_RESPONSE. Your request
  will be treated asynchronously. Please try again later."}]}``, the same array at HTTP
  413: the Statistics API's answer to a request the service will treat asynchronously,
  DS-059341's to a CN8 code the dataset does not serve
  (``DS-059341_AT_DE_15071090_cn8_on_hs_flow.json``); its label, not its id or status,
  tells it from ``EXTRACTION_TOO_BIG``.
- ``{"warning": {"status": 413, "label": "ASYNCHRONOUS_RESPONSE. ..."}}``: the
  asynchronous answer as the user guide documents it, at an HTTP status the guide does
  not name, read beside the ``error`` array above, in which Eurostat answers. The SDMX
  API's asynchronous answer, an XML envelope, is read too (``_client.classify``).
- ``<S:Fault>`` with ``<faultcode>413</faultcode>`` and a ``<faultstring>`` such as
  ``EXTRACTION_TOO_BIG: The requested extraction is too big, ...``: the SOAP fault the
  guide documents for an SDMX request over the maximum extraction, as the Comext base
  answers one (``tests/fixtures/data_query/DS-045409_too_big_413.json``); read
  in case the Statistics API sends it too.
- ``<S:Fault>`` with ``<faultcode>100</faultcode>`` and the ``<faultstring>``
  ``ERR_NOT_FOUND_4: APRO_MK_XXXX (DATA_FLOW:ESTAT,*) is not available for
  dissemination.``, at HTTP 404 under ``application/xml``: the SDMX 2.1 API's answer to a
  structure query for a dataflow it does not hold
  (``tests/fixtures/dataflow_query/unknown_dataset.json``), fault 100 of the fault table in
  the SOAP form (``docs/upstream/OBSERVED.md``, "A structure query answers an unknown
  dataflow with a SOAP fault").
- ``<S:Fault>`` with ``<faultcode>150</faultcode>`` and the ``<faultstring>``
  ``INVALID_QUERY_DIMENSION_VALUE: ... GEO=EU27.``, at HTTP 400: the SDMX 2.1 API's answer
  to a data query whose code the dataset does not hold, as the FAQ shows it
  (``api-faq.md``, "Case 2: Invalid query"); not recorded.

A SOAP fault's ``faultcode`` and ``faultstring`` are taken with regular expressions on the
body text, which ``classify`` reads for any answer it judges, a page of no shape the API
sends among them: a refusal is read before any parser, and the package parses a structure
message alone, the answer of a structure query (ADR-0001).

The fault table's codes (``id``): 100 no results found (HTTP 400, "The result from the
query is empty", or HTTP 404, "The requested resource is not available"), 140 syntax
error and 150 semantic error (HTTP 400), 500 internal server error (HTTP 500).
"""

import json
import re
from typing import Any

import httpx
from pydantic import ValidationError as PydanticValidationError
from xippios.core import InvalidRequestError, UpstreamModel

__all__ = [
    "AGAIN_LATER",
    "ASYNCHRONOUS_LABEL",
    "NARROW_HINT",
    "NO_RESULTS",
    "AsynchronousResponse",
    "Fault",
    "asynchronous_fault",
    "error_faults",
    "fault_payload",
    "soap_fault",
    "soap_faultstring",
    "warning_fault",
]

ASYNCHRONOUS_LABEL = "ASYNCHRONOUS_RESPONSE"
"""How the label of the asynchronous answer begins (api-statistics.md), in the documented
``warning`` and in the recorded ``error`` array alike."""

NO_RESULTS = 100
"""The fault code of "No results found" (the fault table)."""

NARROW_HINT = "narrow the query with fewer codes per dimension or a shorter period"
"""What a refusal of a too-large request tells the caller to do, in no task's terms:
``classify`` serves every task, whose parameters differ. It names no other task:
``download_dataset`` goes through the SDMX 2.1 data API, whose thresholds bind it as well
(``asynchronous-api.md``: asynchronous from 500,000 cells, refused over 5,000,000), and it
is Python-only, no tool an agent could be pointed to (conventions §8). The user guide's
advice for large extractions, the bulk download facility ("Fair use of the service"), is
another service this package does not wrap."""

AGAIN_LATER = (
    "the Statistics API prepares the answer meanwhile and does not say when it is ready: "
    "send the same request again later"
)
"""The Statistics API's own route for an asynchronous answer (``api-statistics.md``, its
last line: "the request must be made again to check its status")."""

_JSON_FAULT = re.compile(rb'\A\s*\{\s*"(?:error|warning)"')
"""A body that opens with an ``error`` or ``warning`` member; a JSON-stat answer opens
with ``version``, so a large cube is never decoded twice."""


class AsynchronousResponse(InvalidRequestError):
    """Eurostat will answer the query asynchronously, which this package does not poll.

    Eurostat queues an extraction it estimates between 500,000 and 5,000,000 cells, and any
    extraction of a caller over its fair-use thresholds (``asynchronous-api.md``, "Fair use
    of the service"). The Statistics API answers ``ASYNCHRONOUS_RESPONSE``, its upstream
    name, and the SDMX 2.1 API an XML envelope that queues the query. ``classify`` raises
    it for both, its message saying to send the same request again later or to narrow it;
    it is an ``InvalidRequestError``, as every refusal of the query is, so that an earlier
    ``except InvalidRequestError`` catches it, and a caller who waits and sends again
    catches it alone.
    """


_FAULTSTRING = re.compile(r"<faultstring>(.*?)</faultstring>", re.DOTALL)
_FAULTCODE = re.compile(r"<faultcode>\s*(\d+)\s*</faultcode>")
_SOAP_FAULT = re.compile(r"<(?:\w+:)?Fault[\s>]")


class Fault(UpstreamModel):
    """One fault of an ``error`` or ``warning`` member.

    Attributes:
        status: The HTTP status the fault states, e.g. ``404``; upstream writes it as a
            number or as text (``"400"``), read as a number; ``None`` when absent.
        id: Eurostat's fault code, e.g. ``150`` (semantic error); ``None`` when the
            fault carries none, as in the documented single-object form.
        label: Upstream's text, e.g. ``"ERR_NOT_FOUND_4: NO_SUCH_DATASET
            (DATA_FLOW:ALL,1.0) is not available for dissemination."``.
    """

    status: int | None = None
    id: int | None = None
    label: str

    def describe(self) -> str:
        """The fault as one line: ``"fault 150: INVALID_QUERY_DIMENSION: ..."``."""
        return self.label if self.id is None else f"fault {self.id}: {self.label}"


def fault_payload(response: httpx.Response) -> dict[str, Any] | None:
    """The decoded body when it is an ``error`` or ``warning`` object, else ``None``.

    Only a body that opens with one of the two members is decoded; a cube, a body that
    is not JSON and a JSON value that is not an object give ``None``.
    """
    try:
        content = response.content
    except httpx.ResponseNotRead:
        return None
    if _JSON_FAULT.match(content[:256]) is None:
        return None
    try:
        payload = json.loads(content)
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def _fault(item: object) -> Fault | None:
    try:
        return Fault.model_validate(item)
    except PydanticValidationError:
        return None


def error_faults(payload: dict[str, Any]) -> list[Fault]:
    """The faults of the payload's ``error`` member, an array or one object; ``[]`` if none.

    An item that is not a fault (no ``label``) is left out.
    """
    error = payload.get("error")
    items = error if isinstance(error, list) else [error] if isinstance(error, dict) else []
    return [fault for fault in map(_fault, items) if fault is not None]


def warning_fault(payload: dict[str, Any]) -> Fault | None:
    """The payload's ``warning`` member as a fault, or ``None``."""
    warning = payload.get("warning")
    return _fault(warning) if isinstance(warning, dict) else None


def asynchronous_fault(payload: dict[str, Any]) -> Fault | None:
    """The fault saying the service will treat the request asynchronously, else ``None``.

    The ``warning`` member, as the user guide documents the answer, when its status is 413
    or its label starts ``ASYNCHRONOUS_LABEL``; else the first fault of the ``error``
    member whose label starts so, the shape Eurostat answers in (an ``error`` array at
    HTTP 413, id 413; ``docs/upstream/OBSERVED.md``, "The asynchronous answer comes as an
    `error` array"). The label, not the id or the status, tells it from
    ``EXTRACTION_TOO_BIG``, which shares them.
    """
    warning = warning_fault(payload)
    if warning is not None and (
        warning.status == 413 or warning.label.startswith(ASYNCHRONOUS_LABEL)
    ):
        return warning
    return next(
        (fault for fault in error_faults(payload) if fault.label.startswith(ASYNCHRONOUS_LABEL)),
        None,
    )


def soap_faultstring(response: httpx.Response) -> str | None:
    """The ``faultstring`` of a SOAP fault body, whitespace collapsed, or ``None``."""
    try:
        text = response.text
    except (httpx.ResponseNotRead, UnicodeDecodeError):
        return None
    match = _FAULTSTRING.search(text)
    return " ".join(match.group(1).split()) if match else None


def soap_fault(response: httpx.Response) -> Fault | None:
    """The SOAP fault of a body as one ``Fault``, or ``None`` for a body that holds none.

    Its ``faultcode``, a number in each fault Eurostat sends, is the fault's ``id`` and its
    ``faultstring``, whitespace collapsed, the ``label``; a body without a ``Fault`` element
    or without a ``faultstring`` gives ``None``. The SOAP form states no HTTP status, so
    ``status`` stays ``None``.
    """
    try:
        text = response.text
    except (httpx.ResponseNotRead, UnicodeDecodeError):
        return None
    label = soap_faultstring(response)
    if label is None or _SOAP_FAULT.search(text) is None:
        return None
    code = _FAULTCODE.search(text)
    return Fault(id=int(code.group(1)) if code else None, label=label)
