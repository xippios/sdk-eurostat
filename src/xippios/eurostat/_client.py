"""The package's one configured ``AsyncClient`` and its error mapping (conventions §6).

Eurostat serves its datasets from two base URLs: ``BASE_URL``, the main one, and
``COMEXT_BASE_URL`` for the Comext and Prodcom datasets, whose codes start with ``DS-``
(``docs/upstream/user-guide/api-detailed-guidelines/prefixed-datasets.md``; the
Comext base's WADLs under ``docs/upstream/api/comext/`` are the main base's but for
``resources base``). The one client serves both: it is built on ``BASE_URL``, and
``url_for`` gives a wrapper the absolute URL on ``COMEXT_BASE_URL`` for a ``DS-`` code,
which the client sends as it is. One pace, one cache and one ``classify`` therefore hold
for both bases (conventions §6, sdk-core ADR-0037), and the main base's requests and cache keys
are those of a client with one base.

``classify`` maps the Statistics API's documented refusals, and the SDMX 2.1 data API's
answers in another form than the one asked for, onto the family's taxonomy once (sdk-core
ADR-0031); ``errors`` reads them. Both bases answer in the same shapes: a filter on a
dimension the dataset lacks is a semantic error on both, and the Comext base judges a query
too large before it reads the dimensions (``docs/upstream/OBSERVED.md``, "The Comext base
judges a query's size before its dimensions"), which ``tasks.get_data`` reads after the
refusal. Answers of HTTP 200 are
cached in core's ``MemoryCache`` with its default lifetime of five minutes for every path, up to
``CACHE_MAX_BYTES`` a body and 64 MiB of bodies in all, an expired answer dropped (sdk-core
ADR-0040 decision 3), so a larger cube is returned and fetched again the next time; a file
streamed to disk with ``download`` never touches the cache.
"""

import re

import httpx
from xippios.core import (
    AsyncClient,
    ClientConfig,
    EnvVar,
    InvalidRequestError,
    NotFoundError,
    QueryTooLarge,
    RateLimit,
    XippiosError,
    request_description,
)
from xippios.core.client import MemoryCache, cache_key

from xippios.eurostat._version import __version__
from xippios.eurostat.errors import (
    AGAIN_LATER,
    NARROW_HINT,
    NO_RESULTS,
    AsynchronousResponse,
    Fault,
    asynchronous_fault,
    error_faults,
    fault_payload,
    soap_fault,
    soap_faultstring,
)

SOURCE = "eurostat"
BASE_URL = "https://ec.europa.eu/eurostat/api/dissemination"
"""The main base URL, the client's: every dataset but the ``DS-`` ones."""
COMEXT_BASE_URL = "https://ec.europa.eu/eurostat/api/comext/dissemination"
"""The base URL of the Comext and Prodcom datasets: "For these datasets, the
<api_base_uri> is: https://ec.europa.eu/eurostat/api/comext/dissemination"
(``prefixed-datasets.md``). It serves the main base's services, the Statistics API and
the SDMX 2.1 API among them, at the same paths; not ``catalogue/toc/xml``, which it
answers with HTTP 404 (``docs/upstream/OBSERVED.md``, "The Comext base answers the table
of contents with HTTP 404")."""
COMEXT_PREFIX = "DS-"
"""How the code of a Comext or Prodcom dataset begins, as upstream writes it: "Comext and
Prodcom datasets (DS- prefixed dataset code, i.e DS-057555) are separated"
(``prefixed-datasets.md``)."""
COMEXT_CODELIST_PREFIX = "CXT_"
"""How the id of a codelist of the Comext base begins: each codelist that the data structures
of its datasets name for a dimension, CXT_FREQ among them, which the main base does not serve
(``docs/upstream/OBSERVED.md``, "The Comext base's datasets take these codelists" and "The
main base does not serve the Comext base's CXT_FREQ"), and none of the main base's that the
package carries."""
CACHE_MAX_BYTES = 16 * 1024 * 1024
"""The largest body the cache stores, 16 MiB, twice core's bound: CXT_NC, the products of
Comext's trade datasets, is about 6 MB with English labels, and in French, whose labels are
longer, it may pass core's 8 MiB. ``list_codes`` is paged over MCP, and each page after the
first has to come from the cache (conventions §8; sdk-core ADR-0061 decision 9)."""
SDMX_DATA_PATHS = tuple(
    f"{httpx.URL(base).path}/sdmx/2.1/data/" for base in (BASE_URL, COMEXT_BASE_URL)
)
"""Where the SDMX 2.1 API's data queries go (``api.sdmx.data_query``) on either base, as a
request path begins."""
SDMX_CSV = "application/vnd.sdmx.data+csv"
"""The media type of an SDMX-CSV answer, plain or ``compressed=true``, with
``version=1.0.0`` as its parameter (``docs/upstream/OBSERVED.md``, "A data query answers
SDMX-CSV under one media type, compressed or not")."""
JSON = "application/json"
"""The media type of a JSON-stat answer, as the Statistics API's are recorded
(``tests/fixtures/get_data/``), and one of the data query's media types in the WADL
(``docs/upstream/api/sdmx-rest.wadl``)."""
GENERIC = "SDMX-ML 2.1 Generic"
"""The form of a data query's answer without ``format``: "To get responses in other format than
SDMX-ML 2.1 Generic, which is supported by default" (``sdmx2-1/data-query.md``)."""
DATA_MEDIA_TYPES: dict[str | None, str] = {
    None: "application/vnd.sdmx.genericdata+xml",
    "SDMX_2.1_STRUCTURED": "application/vnd.sdmx.structurespecificdata+xml",
    "SDMX-CSV": SDMX_CSV,
    "JSON": JSON,
    "TSV": "text/tab-separated-values",
}
"""The media type of a data query's answer by the ``format`` it asked for, ``None`` for
Eurostat's default, ``GENERIC``: each form of the guide's ``format`` under the one media type
that the WADL lists for it among ``dataQuery``'s representations
(``docs/upstream/api/sdmx-rest.wadl``), SDMX-CSV's and JSON's as recorded. The three forms that
are not recorded are read under the WADL's word."""
ENV_VARS: tuple[EnvVar, ...] = ()
"""The variables the package reads, for a host (conventions §7; sdk-core ADR-0026, amendment
2026-11-18, point c): none, since the API is open. An ``EnvVar`` names a variable and reads
none; a variable the source reads joins the list."""
EXTRACTION_LIMIT = 5_000_000
"""The most cells Eurostat extracts for one query it has not cached, "if above 5 000 000
cells, a client request error is returned" (``asynchronous-api.md``): the limit of a
``QueryTooLarge`` whose refusal states none, as each recorded one states it, "max
authorised is 5000000"."""
TOO_LARGE_NARROW = (
    f"Eurostat estimates an extraction in cells and refuses one over its limit: {NARROW_HINT}."
)
"""What closes the refusal of a query too large, after core's count and limit."""
SDMX_AGAIN_LATER = (
    "the SDMX API prepares the file meanwhile and answers the same request with it once it is "
    "ready, and it queues a query of any size while a caller is over its fair-use thresholds, "
    "so send the same request again later"
)
"""The route for a queued data query, before ``NARROW_HINT``: the same request sent again
later is answered with the file (``docs/upstream/OBSERVED.md``, "A queued data query sent
again later is answered with the file"), and Eurostat queues any extraction of a caller over
the thresholds of its fair use, whatever its size (``asynchronous-api.md``, "Fair use of the
service"), where narrowing it changes nothing."""
URL_REFUSED = (
    "Eurostat's network refuses a URL over a length that its user guide does not state: send "
    "fewer codes in one request, or leave a dimension unfiltered and keep the codes wanted "
    "from the answer"
)
"""What closes the refusal of a page at HTTP 400, after the length of the URL sent. The FAQ
names a URL over what Eurostat's network appliance takes as the main cause of its "Invalid
request" page, and advises to leave such a dimension unfiltered (``api-faq.md``, "Case 1 :
Invalid request"); the limit lies between the two lengths of ``docs/upstream/OBSERVED.md``,
"A URL too long is answered with a page of Eurostat's network"."""
NETWORK_PAGE = "text/html"
"""The media type of the page of Eurostat's network that refuses a URL too long, which no
answer of its API takes."""
NETWORK_REFUSAL = "invalid_request"
"""What the page of Eurostat's network names, "Request Error (invalid_request)", as the FAQ's
picture of it is named (``api-faq.md``, "Case 1 : Invalid request")."""
READ_TIMEOUT = 120.0
"""Seconds the client waits for the next bytes of an answer, twice core's 60: the user guide
says that a large cube "can take up to one minute" (``api.md``, "Dimension metadata : index
and label"), the family's whole read timeout, so a slow answer would be cut off at it
(https://github.com/xippios/sdk-eurostat/issues/48)."""
_ESTIMATED = re.compile(r"estimated (\d+) rows")
_AUTHORISED = re.compile(r"max authorised is (\d+)")
# A self-imposed pace: upstream documents no rate in numbers, only a fair-use rule
# without one (sdk-core ADR-0033 decision 1; asynchronous-api.md, "Fair use of the service").
RATE_LIMIT = RateLimit(per_minute=30, burst=1)


def url_for(code: str, path: str) -> str:
    """What a wrapper requests for an operation on one dataset: its path, or a Comext URL.

    Upstream's rule (``prefixed-datasets.md``): the Comext and Prodcom datasets, "DS-
    prefixed dataset code", are served on ``COMEXT_BASE_URL``, every other dataset on
    ``BASE_URL``. A code that starts with ``COMEXT_PREFIX`` gets the absolute URL
    ``COMEXT_BASE_URL + path``, which the client sends as it is (an absolute URL
    overrides its base URL), on its one pace, cache and ``classify``; any other code gets
    ``path`` unchanged, which the client joins onto ``BASE_URL`` as before. The prefix is
    matched as upstream writes it, in capitals, and the code is never folded: it is sent
    as given, inside ``path``.

    Args:
        code: The dataset's code, a ``datasetCode`` or a ``flowRef``, e.g. ``"DS-059358"``
            (Prodcom, sold production, exports and imports) or ``"apro_mk_cola"``.
        path: The operation's path under either base, from its first slash, its query
            included where the wrapper builds one, e.g.
            ``"/statistics/1.0/data/DS-059358"``.

    Returns:
        ``path`` for the main base, e.g. ``"/statistics/1.0/data/apro_mk_cola"``, or the
        Comext base's URL, e.g.
        ``"https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-059358"``.
    """
    return f"{COMEXT_BASE_URL}{path}" if code.startswith(COMEXT_PREFIX) else path


def codelist_bases(resource_id: str) -> tuple[str, str]:
    """The two base URLs in the order in which ``list_codes`` asks them for a codelist.

    No page of the user guide says which base serves a codelist. An id that starts with
    ``COMEXT_CODELIST_PREFIX`` is asked on ``COMEXT_BASE_URL`` first and any other on
    ``BASE_URL``, as each packaged codelist was fetched (``params.CODELISTS``); the other
    base follows for a codelist that the rule misses.

    Args:
        resource_id: The codelist's id in capitals, e.g. ``"NA_ITEM"`` or ``"CXT_FREQ"``.
    """
    if resource_id.startswith(COMEXT_CODELIST_PREFIX):
        return COMEXT_BASE_URL, BASE_URL
    return BASE_URL, COMEXT_BASE_URL


def _media_type(response: httpx.Response) -> str:
    """The answer's media type without its parameters, or ``"no content type"``."""
    media = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    return media or "no content type"


def _not_asked(response: httpx.Response) -> tuple[str, str] | None:
    """The form asked for and the media type of a 2xx data query answer in another, else ``None``.

    A data query on either base (``SDMX_DATA_PATHS``), its form the request's ``format``,
    ``GENERIC`` where it sends none (``DATA_MEDIA_TYPES``). Read from the request and the
    headers alone: a download hands ``classify`` no body (sdk-core ADR-0040, decision
    1).
    """
    request = response.request
    if not response.is_success or not request.url.path.startswith(SDMX_DATA_PATHS):
        return None
    asked = request.url.params.get("format")
    media = _media_type(response)
    if media == DATA_MEDIA_TYPES.get(asked):
        return None
    return GENERIC if asked is None else asked, media


def _network_page(response: httpx.Response) -> bool:
    """Whether a 400 is the page of Eurostat's network that refuses a request, no API's answer.

    HTML that names ``NETWORK_REFUSAL``, as recorded for a URL too long; any other 400
    without a fault is left to core.
    """
    if response.status_code != 400 or _media_type(response) != NETWORK_PAGE:
        return False
    try:
        return NETWORK_REFUSAL in response.text
    except (httpx.ResponseNotRead, UnicodeDecodeError):
        return False


def _too_large(response: httpx.Response, text: str) -> QueryTooLarge:
    """Eurostat's refusal of an extraction as too large, as core's ``QueryTooLarge``.

    The count and the limit are read from upstream's text where it states them, as each
    recorded refusal does ("estimated 13344840 rows, max authorised is 5000000"); a text
    without a count gives ``None``, and one without a limit the user guide's
    ``EXTRACTION_LIMIT`` (conventions §5).
    """
    estimated = _ESTIMATED.search(text)
    authorised = _AUTHORISED.search(text)
    return QueryTooLarge(
        int(estimated.group(1)) if estimated else None,
        limit=int(authorised.group(1)) if authorised else EXTRACTION_LIMIT,
        narrow=TOO_LARGE_NARROW,
        request=request_description(response),
        source=SOURCE,
    )


def classify(response: httpx.Response) -> XippiosError | None:
    """The Statistics API's documented refusals and the SDMX data API's, mapped once.

    Upstream's error shapes go here once (sdk-core ADR-0031).

    Both bases answer in the same shapes, so one mapping serves both; a message names
    the request by core's ``request_description``, its method and path, which tells the
    bases apart, never its host or query (conventions §5).

    - A 2xx answer to an SDMX 2.1 data query (``sdmx/2.1/data/`` on either base) whose
      ``Content-Type`` is not that of the form its ``format`` asked for, or of SDMX-ML 2.1
      Generic without one (``DATA_MEDIA_TYPES``): ``AsynchronousResponse`` saying to send
      the same request again later, or to narrow the query (decision B3 of
      https://github.com/xippios/sdk-eurostat/pull/7;
      https://github.com/xippios/sdk-eurostat/issues/45). A request the service will treat
      asynchronously is answered with an XML envelope that queues it, status ``SUBMITTED``
      (``asynchronous-api.md``,
      "Step 1: Initial request"), which this package does not poll
      (https://github.com/xippios/sdk-eurostat/pull/12); the guide names no HTTP status for
      it, so any 2xx is read. Recorded on the Comext base for ``DS-045409``: HTTP 200,
      ``application/xml``, the SOAP envelope with ``SUBMITTED``
      (``tests/fixtures/data_query/DS-045409_asynchronous.json`` and
      ``tests/fixtures/data_query/DS-045409_queued.json``). Judged by the headers alone,
      since a download's body goes to the file unread.
    - The Statistics API's asynchronous answer, at any HTTP status, 413 included: a
      ``warning`` whose status is 413 or whose label starts ``ASYNCHRONOUS_RESPONSE``, as
      the user guide documents it, or a fault of an ``error`` member whose label starts
      so, the shape Eurostat answers in: an ``error`` array at HTTP 413 with id 413,
      DS-059341's answer to a CN8 code the dataset does not serve
      (``tests/fixtures/get_data/DS-059341_AT_DE_15071090_cn8_on_hs_flow.json``). The
      service will treat the request asynchronously, which this package does not poll
      (https://github.com/xippios/sdk-eurostat/pull/12): ``AsynchronousResponse`` saying to
      send the request again later, the Statistics API's own route, or to narrow it.
      Checked before the HTTP 413 refusal below, which an ``EXTRACTION_TOO_BIG`` label
      takes.
    - HTTP 404 with an ``error`` member, or else with a SOAP fault, on any path:
      ``NotFoundError`` with upstream's label or ``faultstring`` (recorded for an unknown
      dataset and for an unknown codelist, fault 100, and for a structure query on a
      dataflow that Eurostat does not hold, fault 100 in the SOAP form,
      ``tests/fixtures/dataflow_query/unknown_dataset.json``;
      ``docs/upstream/OBSERVED.md``, "A structure query answers an unknown dataflow with a
      SOAP fault"). A codelist query that Eurostat answered so would read as the base
      saying that it has no such codelist, and ``list_codes`` asks the other base. A 404
      without either is no shape Eurostat documents or was recorded sending, so it stays
      core's, ``NotFoundError`` by its status, on any path (sdk-core ADR-0031, decision 2).
    - HTTP 400 with an ``error`` member, or else with a SOAP fault, whose faults are all
      100, "No results found: The result from the query is empty" (the fault table):
      ``NotFoundError``, upstream signalling absence (conventions §5). Documented, not
      recorded.
    - HTTP 400 with any other ``error`` member, an array or one object, or SOAP fault:
      ``InvalidRequestError`` with upstream's label (recorded for an unknown dimension,
      fault 150, on both bases, and for ``geo`` with ``geoLevel``; the fault table's 140
      alike), the SOAP fault 150 that the FAQ shows for a data query whose code the dataset
      does not hold among them (``api-faq.md``, "Case 2: Invalid query"), which core's
      status mapping would make an ``UpstreamError``.
    - HTTP 400 with no fault, HTML that names ``invalid_request``: the page of Eurostat's
      network that refuses a URL too long (``api-faq.md``, "Case 1 : Invalid request"), as
      ``InvalidRequestError`` that names the length of the URL sent, never the URL
      (recorded for demo_r_gind3 with 2,504 ``geo`` codes,
      ``tests/fixtures/get_data/demo_r_gind3_2504_geo.json``; ``docs/upstream/OBSERVED.md``,
      "A URL too long is answered with a page of Eurostat's network"). A 400 of any other
      shape stays core's.
    - HTTP 413 otherwise: core's ``QueryTooLarge`` (conventions §5), its count and its
      limit read from upstream's text, the labels of an ``error`` member or else the
      ``faultstring`` of a SOAP fault, and naming how to narrow the query. On the Comext
      base: the Statistics API's ``error`` array with id 413, ``EXTRACTION_TOO_BIG``, which
      it answers before it checks the dimensions, to a filter on a dimension the dataset
      lacks too (``tests/fixtures/get_data/DS-059358_unknown_dimension_too_big.json``), and
      the SOAP fault ``EXTRACTION_TOO_BIG`` the user guide documents for the SDMX APIs (an
      extraction over 5,000,000 cells;
      ``tests/fixtures/data_query/DS-045409_too_big_413.json``).

    Everything else falls through to core's status mapping, a 5xx included, so that it
    is retried. An unknown code (``geo=XX``) is no error here: the service answers HTTP 200
    with an empty cube (``tests/fixtures/get_data/unknown_code.json``), and ``get_data``
    refuses the code before sending where one packaged codelist feeds its dimension, and a
    cube without a cell after the request.
    """
    where = request_description(response)
    other = _not_asked(response)
    if other is not None:
        named, media = other
        return AsynchronousResponse(
            f"Eurostat answered {where} with {media}, not {named}: a data "
            "query the SDMX API will treat asynchronously is answered with an XML envelope "
            "that queues it, and this package does not poll asynchronous answers: "
            f"{SDMX_AGAIN_LATER}, or {NARROW_HINT}.",
            source=SOURCE,
        )
    status = response.status_code
    payload = fault_payload(response)
    faults: list[Fault] = []
    if payload is not None:
        queued = asynchronous_fault(payload)
        if queued is not None:
            return AsynchronousResponse(
                f"Eurostat will answer {where} asynchronously "
                f"({queued.label}), and this package does not poll asynchronous answers: "
                f"{AGAIN_LATER}, or {NARROW_HINT}.",
                source=SOURCE,
            )
        faults = error_faults(payload)
    if not faults and status in (400, 404):
        soap = soap_fault(response)
        faults = [] if soap is None else [soap]
    if faults and status in (400, 404):
        described = "; ".join(fault.describe() for fault in faults)
        if status == 404 or all(fault.id == NO_RESULTS for fault in faults):
            return NotFoundError(
                f"Eurostat answered {where} with HTTP {status} ({described}).",
                source=SOURCE,
            )
        return InvalidRequestError(
            f"Eurostat refused the query {where} with HTTP 400 ({described}).",
            source=SOURCE,
        )
    if _network_page(response):
        return InvalidRequestError(
            f"Eurostat answered {where} with HTTP 400 and a page that is no answer of its API "
            f"({NETWORK_PAGE}): the URL sent was {len(str(response.request.url)):,} characters "
            f"long, and {URL_REFUSED}.",
            source=SOURCE,
        )
    if status == 413:
        text = "; ".join(item.label for item in faults) or soap_faultstring(response) or ""
        return _too_large(response, text)
    return None


config = ClientConfig(
    source=SOURCE,
    version=__version__,
    base_url=BASE_URL,
    read_timeout=READ_TIMEOUT,
    rate_limit=RATE_LIMIT,
    classify=classify,
    cache=MemoryCache(),
    cache_max_bytes=CACHE_MAX_BYTES,
)

# A source with a documented hourly or daily quota installs a QuotaPolicy of its own on
# config (conventions §6, sdk-core ADR-0037); core's README shows how.

client = AsyncClient(config)


def cached(url: httpx.URL) -> bool:
    """Whether the client's cache holds an answer to a GET of ``url``, served without a request.

    ``list_codes`` asks such a base first (conventions §8; sdk-core ADR-0061, decision 9). An
    expired answer is held no longer (sdk-core ADR-0040, decision 3).
    """
    return config.cache is not None and config.cache.get(cache_key("GET", url)) is not None


__all__ = [
    "BASE_URL",
    "CACHE_MAX_BYTES",
    "COMEXT_BASE_URL",
    "COMEXT_CODELIST_PREFIX",
    "COMEXT_PREFIX",
    "DATA_MEDIA_TYPES",
    "ENV_VARS",
    "EXTRACTION_LIMIT",
    "GENERIC",
    "JSON",
    "RATE_LIMIT",
    "READ_TIMEOUT",
    "SDMX_CSV",
    "SDMX_DATA_PATHS",
    "SOURCE",
    "cached",
    "classify",
    "client",
    "codelist_bases",
    "config",
    "url_for",
]
