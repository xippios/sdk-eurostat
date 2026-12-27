"""Task functions, the public API: the adapters serve ``__all__`` (conventions §2).

``/add-endpoint`` adds them.

``get_data`` answers one Statistics API request (``api.statistics.get_data``) as the
JSON-stat cube it returns. A ``DS-`` dataset, Comext trade or Prodcom production
(``"DS-059358"``), is requested on Eurostat's Comext base,
``https://ec.europa.eu/eurostat/api/comext/dissemination``, by upstream's rule
(``_client.url_for``), every other on the main base; the tasks are the same on both, and
so are their answers' shapes. Release metadata: ``meta.published_at`` is the cube's
``updated``, the dataset's last update with its zone; ``meta.vintage`` is the same
member as upstream printed it (``"2026-10-05T23:00:00+0200"``), Eurostat's only release
identifier for a dataset (``docs/upstream/user-guide/api-introduction.md``: "there is no
versioning or documentation of past versions of the data"; sdk-core ADR-0041 decision
2). An ``updated`` without a zone goes into ``published_at`` as printed with
``published_at_naive`` set, no zone invented (sdk-core ADR-0041 decision 2).
``meta.endpoint`` is the operation's name, ``"getData"``; ``meta.request`` holds what
was sent, a parameter left ``None`` omitted; ``meta.total`` stays ``None``: the answer
counts no records for the request (its ``OBS_COUNT`` annotation counts the whole
dataset's, sdk-core ADR-0034). The cube's ``updated`` is the dataset's last update,
``extension`` carries Eurostat's annotations as sent, and in Python
``result.data.observations()`` reads the cells out one by one with their codes and labels.
Eurostat estimates a query it has not cached in cells: from 500,000 it answers
asynchronously, which the package refuses with ``errors.AsynchronousResponse``, an
``InvalidRequestError``, and does not poll, and over 5,000,000 it refuses the query, which is
core's ``QueryTooLarge``
(``docs/upstream/user-guide/api-detailed-guidelines/asynchronous-api.md``).

``get_data`` checks before its request the codes of each filter whose dimension one
packaged codelist of the dataset's base feeds (``CHECKED_FILTERS``), by core's check of a
packaged list, and names them in ``meta.names``; a cube without a cell, a code the dataset
does not use or a period not yet released, raises ``NotFoundError`` (conventions §5;
sdk-core ADR-0061, decision 6). Every refusal before a request says ``Nothing was sent.``
after its first sentence, and a refusal of an answer names the request that was sent
(conventions §5). Every task sends one request at most but ``list_codes``, which sends two,
``get_dataset_structure``, two for a ``DS-`` dataset, ``list_dataset_codes``, which asks
``list_codes`` for the labels of a ``DS-`` dataset's codes, and ``get_data``, two for a
filtered ``DS-`` query that Eurostat refuses as too large or queues, whose dataflow then names
the filter that is no dimension of the dataset (``docs/upstream/OBSERVED.md``, "The Comext
base judges a query's size before its dimensions"), and each one's description says so
(sdk-core ADR-0061, decision 8).

``list_datasets``, ``list_folders``, ``list_dataflows``, ``list_categories``,
``list_categorisations``, and ``list_codes`` for a packaged codelist in English and without a
version, answer from the packaged lists (``params``) without a request, by sdk-core ADR-0041
decision 1: ``meta.retrieved_at`` is the list's ``fetched``,
``meta.endpoint`` the operation it was fetched from (``catalogue/toc/xml``,
``sdmx/2.1/codelist/ESTAT/<ID>``, or for a list of the Comext base its full URL),
``meta.total`` ``None``. Their release metadata (decision D4 of
https://github.com/xippios/sdk-eurostat/pull/6) comes from ``reference/lists.json``: for
the table of contents, its leaves and its folders alike, ``meta.vintage`` is its
``creationDate`` as printed
(``"20261227T1000"``) and ``meta.published_at`` the same time without a zone,
``published_at_naive`` set (sdk-core ADR-0041 decision 2); for the Comext base's list of
its dataflows ``meta.vintage`` is its ``updated`` as printed
(``"2026-12-03T12:21:11+0100"``) and ``meta.published_at`` the same time with its zone;
for the categories and the categorisations the time that Eurostat prepared the answer,
its ``Prepared``, in the same two forms; for a codelist ``meta.vintage`` is its version
(``"29.0"``) and ``meta.published_at`` its ``LAST_UPDATED`` annotation with the zone Eurostat
prints, or ``None`` for a codelist without one (CXT_EU_FLUX).

``list_codes`` asks Eurostat for any other codelist, for French or German labels and for a
version (``api.sdmx.code_list_query``), on the two bases in the order of
``_client.codelist_bases``, the second only after the first had no such codelist, and a
base whose answer the client's cache holds first, which answers without a request. The
answer's ``meta`` reads as a packaged one's, ``vintage`` the codelist's version and
``published_at`` its ``LAST_UPDATED``; ``endpoint`` is the operation's name,
``"codeListQuery"`` (conventions §2), and ``retrieved_at`` the time of the request.
A codelist that neither base has is ``NotFoundError``, raised after both were asked
(conventions §5; https://github.com/xippios/sdk-eurostat/issues/35).

``get_dataset_structure`` and ``list_dataset_codes`` read a dataset's structure from the
SDMX 2.1 API in SDMX-ML, the one form that holds it (ADR-0001;
https://github.com/xippios/sdk-eurostat/issues/105): on the main base the dataflow with its
descendants, its codelists cut to the codes it uses (``detail=referencepartial``), in one
request; on the Comext base the dataflow with its data structure alone and the dataset's
content constraint, two requests, the labels of its codes from the codelists that
``list_codes`` reads. ``dataset_code`` is sent stripped and in capitals, as Eurostat names its
dataflows, and ``meta.request`` keeps it as given. A label is the name in the language asked,
else in English, as JSON-stat gives a label that Eurostat has not translated
(``docs/upstream/OBSERVED.md``, "A codelist in French or German holds English labels too").
``meta.vintage`` is the dataflow's ``UPDATE_DATA`` as printed, the dataset's last update, and
``meta.published_at`` its reading with Eurostat's zone; ``meta.endpoint`` is
``"dataflowQuery"``, and ``"contentConstraintQuery"`` for the codes of a ``DS-`` dataset;
``meta.retrieved_at`` is the oldest of the answers' times, a packaged codelist's fetch among
them. A dataset that Eurostat does not hold raises ``NotFoundError`` naming the closest codes
of the table of contents.

``list_categories`` and ``list_categorisations`` answer Eurostat's navigation tree as its
SDMX 2.1 API gives it, the category schemes and the categorisations, from the package's
copies (https://github.com/xippios/sdk-eurostat/issues/168): they hold the tree of
pre-defined tables, the saved extractions and the links to the Comext base's datasets,
which the table of contents that ``list_folders`` and ``list_datasets`` read lacks
(``docs/upstream/OBSERVED.md``, "The category schemes hold a tree that the table of contents
lacks" and "The categorisations place datasets where the table of contents does not").

``download_dataset`` is the bulk task, named in ``BULK_TASKS`` and so Python-only: the
adapters skip it, no tool or route returns a file path (sdk-core ADR-0040 decision 4). It
streams one SDMX 2.1 data query (``api.sdmx.data_query``) to the file the caller names and
returns ``Result[Downloaded]``; each parameter of the data query is an argument, its default
Eurostat's own (conventions §2; sdk-core ADR-0060, decision 8): no ``format``, for SDMX-ML 2.1
Generic, and no ``compressed``, for the plain file. ``parse.parse_sdmx_csv`` reads an SDMX-CSV
file and ``parse.parse_json_stat`` a JSON-stat one. Their release metadata comes from the
file, read through the parser: for SDMX-CSV the first row's ``LAST UPDATE`` as printed
(``"05/10/26 23:00:00"``) is ``meta.vintage`` and the same time without a zone
``meta.published_at``, ``published_at_naive`` set, and for JSON-stat the dataset's
``updated``, with its zone (sdk-core ADR-0041 decision 2). A file of another form, which no
parser of the package reads, gives neither, and a note says so (``UNREAD_FORMS``);
``meta.endpoint`` is ``"dataQuery"``.
"""

import os
from collections.abc import Mapping, Sequence
from contextlib import closing
from datetime import datetime
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Any, Literal

from xippios.core import (
    Downloaded,
    InvalidRequestError,
    NotFoundError,
    PackagedCodes,
    QueryTooLarge,
    Result,
    ResultCap,
    ResultMeta,
    ValidationError,
    XippiosError,
    closest,
    matches,
    parse,
    sync,
)
from xippios.core.client import Answer

from xippios.eurostat import api, params
from xippios.eurostat._client import (
    BASE_URL,
    COMEXT_BASE_URL,
    COMEXT_PREFIX,
    SOURCE,
    cached,
    codelist_bases,
)
from xippios.eurostat.api.statistics import ENDPOINT
from xippios.eurostat.errors import AsynchronousResponse
from xippios.eurostat.models import (
    Categorisation,
    Code,
    Codelist,
    ComextDataflow,
    Cube,
    DataFormat,
    Dataset,
    DatasetCode,
    DatasetStructure,
    Detail,
    Folder,
    GeoLevel,
    Label,
    Lang,
    ReturnData,
    SchemeCategory,
    SdmxCodelist,
    SdmxDataflow,
    SdmxDataStructure,
    SdmxDimension,
    SdmxStructure,
)
from xippios.eurostat.parse import parse_sdmx_csv
from xippios.eurostat.parse.json_stat import _read_updated
from xippios.eurostat.parse.sdmx_csv import _last_update_as_printed

__all__ = [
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

MCP_INSTRUCTIONS = (
    "Eurostat dissemination API via xippios. "
    "Tools are read-only. "
    "eurostat_list_datasets finds a dataset's code in the table of contents, by a word of "
    "its code, title or folders, eurostat_list_folders the folders themselves, and "
    "eurostat_list_dataflows the Comext base's trade and production datasets, whose codes "
    "start with DS-; "
    "eurostat_get_dataset_structure gives a dataset's dimensions, in key order, with their "
    "codelists, and eurostat_list_dataset_codes the codes it holds, the values its filters "
    "take; eurostat_list_codes lists the codes of any of Eurostat's codelists whole; "
    "eurostat_list_categories and eurostat_list_categorisations hold Eurostat's navigation "
    "tree with what the table of contents lacks: the tree of pre-defined tables, saved "
    "extractions and links to Comext."
)
"""The server's instructions, which core's ``ToolSet.from_tasks`` reads from this module
(sdk-core ADR-0063, decision 7)."""

NOTHING_SENT = "Nothing was sent."
"""The sentence after the first of every refusal before a request (conventions §5)."""

BULK_TASKS: frozenset[str] = frozenset({"download_dataset"})
"""Tasks the adapters skip (sdk-core ADR-0040 decision 4): ``download_dataset``, which
writes a file and is Python-only. Core's ``build_server`` and ``router_from_tasks`` read
it from this module and leave its names out, so ``mcp.py`` and ``http.py`` pass
``__all__`` whole."""

RESERVED_PARAMETERS = frozenset(
    {"format", "lang", "sincetimeperiod", "untiltimeperiod", "lasttimeperiod", "geolevel"}
)
"""The Statistics API's own parameters, lower-cased: not dimension filters. ``format`` is
fixed to ``JSON``; the others are ``get_data``'s own arguments."""

TIME_FILTERS = frozenset({"time", "time_period"})
"""The filters that address the TIME_PERIOD dimension, lower-cased: "Both "time" and
"time_period" parameters are accepted in the URL to address the TIME_PERIOD dimension"
(api-statistics.md, "The Time parameter")."""

MCP_CAPS: Mapping[str, ResultCap] = {
    "list_datasets": ResultCap(
        paged=True,
        note=(
            "pass search, a part of the code, the title or the folders (apro_mk, milk, Milk "
            "and milk products), to see the rest"
        ),
    ),
    "list_folders": ResultCap(
        paged=True,
        note=(
            "pass search, a part of the code, of the title or of the code of the folder above "
            "(apro_mk, milk), to see the rest"
        ),
    ),
    "list_dataflows": ResultCap(
        paged=True,
        note="pass search, a part of the id or of the label (DS-, trade), to see the rest",
    ),
    "list_categories": ResultCap(
        paged=True,
        note=(
            "pass search, a part of the scheme's id, of the category's or of its label (agric, "
            "apro_mk, milk), to see the rest"
        ),
    ),
    "list_categorisations": ResultCap(
        paged=True,
        note=(
            "pass search, a part of a dataset's code, of the category's id or of a link's "
            "title (apro_mk_cola, t_apro_mk, DS-045409), to see the rest"
        ),
    ),
    "list_codes": ResultCap(
        max_rows=1000,
        paged=True,
        note="pass search, a part of the code or of the label (AT, austria), to see the rest",
    ),
    "list_dataset_codes": ResultCap(
        max_rows=1000,
        note=(
            "pass dimension, one of the dataset's dimensions (geo, product), or search, a "
            "part of the code or of the label (AT, 1201), to see the rest"
        ),
    ),
}
"""MCP result caps of their own, by task function name (conventions §8, sdk-core ADR-0038).

``get_data`` returns a cube, not a list, and ``get_dataset_structure`` one record, and both
keep the default cap. The list tasks' caps add the note that names ``search``, and for
``list_datasets`` the folders it reads too. ``list_dataflows`` keeps the family's 200 rows
or 64 KB, which its eleven dataflows stay far below. ``list_datasets`` keeps them too: no
agent needs the whole table of contents at once (over 10,000 leaves, 632 bytes a
row on average as compact JSON with a leaf's short description, folder and source, and 647 on
the first page, so the bytes cut that page at 100 rows, as measured on the packaged lists,
which a refresh moves), and a search of a word or a folder narrows it to what it looks for.
``list_folders`` keeps them as well: a folder takes 81 bytes on average, so the rows cut its
nearly 2,000 folders, and a search of a folder's code answers it with those right under it.
``list_categories`` and ``list_categorisations`` keep them too, 196 bytes a
category and 305 a categorisation on average, so the rows cut the over 2,000
categories and the over 11,000 categorisations, and a search of a dataset's code answers its
places whole.
``list_codes`` takes up to 1,000 rows within the family's 64 KB (sdk-core ADR-0038 decision
4): a code of the main base's codelists takes about 35 to 85 bytes as compact JSON, on average
by codelist, so a codelist comes whole up to the byte bound, every packaged one but GEO's
thousands, the two PRODCOM product lists, whose labels are long, and CXT_NC's tens of
thousands, which are cut with the note; UNIT's 776 codes, the most of those that come whole,
are about 58 KB.

The caps of ``list_datasets``, ``list_folders``, ``list_dataflows``, ``list_categories``,
``list_categorisations`` and ``list_codes`` are
paged, ``ResultCap(paged=True)``, so their tools take ``offset`` and a cut answer's note names
the offset to continue with: the next page runs the task again and sends nothing, since the
six tasks read packaged tables (sdk-core ADR-0047, as amended), and a codelist that
``list_codes`` asked Eurostat for comes from the client's cache, which holds bodies up to
``_client.CACHE_MAX_BYTES`` for five minutes (sdk-core ADR-0061, decision 9). A codelist that
only the second base of the two asked has costs the first base's refusal once: the next page
asks first the base whose answer the cache holds, and sends nothing.

``list_dataset_codes`` takes the 1,000 rows of ``list_codes`` and is not paged: it reads
Eurostat's structure in SDMX-ML, which the client does not cache, so a second page would send
its requests again (ADR-0001). Its note names ``dimension`` and ``search``, which narrow a
trade dataset's tens of thousands of product codes to a part that comes whole.
"""


GET_DATA_ARGUMENTS = (
    "format is always JSON, and lang, since_time_period, until_time_period, "
    "last_time_period and geo_level are arguments of get_data"
)
"""Where ``get_data`` sets the API's own parameters, for the refusal of one as a filter."""


UNKNOWN_FILTER_CODE = (
    "Eurostat answers a code that matches nothing with an empty cube, so the package refuses "
    "a code that the one packaged codelist of its dimension lacks; list_codes (over MCP, the "
    "tool eurostat_list_codes) lists its codes."
)
"""Why ``get_data`` refuses a filter's code before its request: the reason of its
``UnknownCode``."""


def _fed_by_one_codelist(base_url: str) -> dict[str, str]:
    """Each dimension that exactly one packaged codelist of ``base_url`` feeds, to its id."""
    fed: dict[str, list[str]] = {}
    for codelist, origin in params.CODELISTS.items():
        if origin.base_url == base_url:
            fed.setdefault(origin.param, []).append(codelist)
    return {param: codelists[0] for param, codelists in fed.items() if len(codelists) == 1}


CHECKED_FILTERS: Mapping[str, Mapping[str, str]] = {
    base_url: _fed_by_one_codelist(base_url) for base_url in (BASE_URL, COMEXT_BASE_URL)
}
"""The filters ``get_data`` checks before its request, by the base that serves the dataset:
each dimension that exactly one packaged codelist of that base feeds, the codelist's
``param``, to the codelist (conventions §5; the maintainer's decision of 2026-11-27 on
https://github.com/xippios/sdk-eurostat/issues/82). On the main base the twelve codelists,
one for each dimension; on the Comext base ``reporter``, ``flow`` and ``indicators``.
``product``, which CXT_PRODCOM2_SOLD, CXT_PRODCOM2_TOTAL and CXT_NC feed, and ``partner``,
the ``param`` of no packaged list, are sent unchecked, and so is a key of one base on a
dataset of the other, whose codes may be another coding system's, as ``freq`` of a ``DS-``
dataset takes CXT_FREQ, which is not packaged ("A code sent under a coding system the
packaged list does not hold goes unchecked", conventions §5)."""


@cache
def _codelist_codes(codelist: str) -> PackagedCodes:
    """The codes of the packaged ``codelist``, by id, for core's check of a filter.

    Compared without case, since the Statistics API takes a filter so ("DIMENSION_CODE and
    VALUE are case-insensitive", api-statistics.md), and so sent as the caller gave them
    (conventions §5); a refusal names the codelist by its id, which ``list_codes`` takes.
    """
    return params.packaged(codelist.lower()).codes(
        "code", "label", fold_case=True, list_name=codelist, source=SOURCE
    )


def _filters(
    filters: Mapping[str, str | Sequence[str]] | None, checked: Mapping[str, str]
) -> dict[str, str | list[str]]:
    """The filters as sent: one code or a list of codes per dimension; refusals first.

    A key that ``checked`` names, compared without case, has its codes checked against
    the codelist it maps to, by core's check of a packaged list; the keys are read in the
    caller's order, and the first problem found is refused (sdk-core ADR-0061, decision 7).

    Raises:
        InvalidRequestError: A filter names one of the API's own parameters, or gives an
            empty list of codes, which would send no filter for that dimension.
        UnknownCode: A checked filter's code that its codelist lacks.
    """
    sent: dict[str, str | list[str]] = {}
    for code, values in (filters or {}).items():
        if code.lower() in RESERVED_PARAMETERS:
            raise InvalidRequestError(
                f"filters[{code!r}]: {code} is a parameter of the Statistics API, not a "
                f"dimension; {GET_DATA_ARGUMENTS}. {NOTHING_SENT}",
                source=SOURCE,
            )
        listed = values if isinstance(values, str) else list(values)
        if not listed:
            raise InvalidRequestError(
                f"filters[{code!r}] lists no code: give one code or several, or leave "
                f"the dimension out to get all of its codes. {NOTHING_SENT}",
                source=SOURCE,
            )
        codelist = checked.get(code.lower())
        if codelist is not None:
            _codelist_codes(codelist).check(code, listed, reason=UNKNOWN_FILTER_CODE)
        sent[code] = listed
    return sent


def _names(
    sent: Mapping[str, str | list[str]], checked: Mapping[str, str]
) -> dict[str, dict[str, str]]:
    """``meta.names``: each checked filter's codes as the caller gave them, to their labels.

    The labels of the packaged codelist, runs of white space collapsed as a refusal shows
    them (sdk-core ADR-0067, decision 2); a filter that is not checked names no code.
    """
    names: dict[str, dict[str, str]] = {}
    for key, values in sent.items():
        codelist = checked.get(key.lower())
        if codelist is not None:
            codes = _codelist_codes(codelist)
            listed = [values] if isinstance(values, str) else values
            names[key] = {code: " ".join(str(codes.name_of(code)).split()) for code in listed}
    return names


NO_DATA = (
    "A code that the dataset does not use, or a period that Eurostat has not released, "
    "answers so, and the cube of a call without that filter lists the codes of each dimension."
)
"""What closes the refusal of a cube without a cell, after the call it names."""


def _no_data(request: Mapping[str, Any]) -> NotFoundError:
    """The refusal of a cube without a cell, naming the call as sent but its ``lang``.

    Raised after the request, so it says that the request was sent (conventions §5).
    """
    call = ", ".join(
        f"{name}={value!r}"
        for name, value in request.items()
        if name != "lang" and value is not None
    )
    return NotFoundError(
        f"Eurostat holds no data for get_data({call}): the request was sent, and its cube "
        f"has no cell with a value or a status. {NO_DATA}",
        source=SOURCE,
    )


def _and(names: Sequence[str]) -> str:
    """``names`` as a sentence lists them: ``"freq, reporter, product and indicators"``."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


async def _no_dimension(
    dataset_code: str,
    sent: Mapping[str, str | list[str]],
    call: str,
    refusal: QueryTooLarge | AsynchronousResponse,
) -> InvalidRequestError | None:
    """The refusal of the first filter that names no dimension of a ``DS-`` dataset, or ``None``.

    Eurostat judges a ``DS-`` query too large before it reads the dimensions, so a filter on
    a dimension the dataset lacks is refused as too large or queued, its name unsaid
    (``docs/upstream/OBSERVED.md``, "The Comext base judges a query's size before its
    dimensions"; https://github.com/xippios/sdk-eurostat/issues/44). The dataset's dataflow,
    one request, names its dimensions; a filter's name is compared with them without case,
    as the Statistics API reads it, and a time filter addresses the time dimension. ``None``,
    and Eurostat's refusal stands, where no filter could name none, where every filter names
    one, and where the dataflow cannot be read.
    """
    named = [key for key in sent if key.lower() not in TIME_FILTERS]
    if not named:
        return None
    try:
        _, _, data_structure = await _dataflow(_flow_id(dataset_code), call)
    except XippiosError:
        return None
    dimensions = _ordered(data_structure)
    ids = [item.id for item in dimensions if not item.time_dimension]
    known = {id_.lower() for id_ in ids}
    unknown = next((key for key in named if key.lower() not in known), None)
    if unknown is None:
        return None
    listed = _and(ids)
    if any(item.time_dimension for item in dimensions):
        listed += ", and time filters its periods"
    how = (
        "refused it as too large"
        if isinstance(refusal, QueryTooLarge)
        else "would answer it asynchronously"
    )
    return InvalidRequestError(
        f"{dataset_code} has no dimension {unknown!r}, which {call} filters on: its dimensions "
        f"are {listed}. The query was sent, and Eurostat {how} without naming the filter; its "
        "dataflow was then asked of Eurostat to learn its dimensions.",
        source=SOURCE,
    )


def _member[E: StrEnum](enum: type[E], value: str, name: str) -> E:
    """``value`` as a member of ``enum``; a plain string is accepted, an unknown one refused.

    Raises:
        InvalidRequestError: ``value`` is none of the enumeration's values.
    """
    try:
        return enum(value)
    except ValueError:
        allowed = ", ".join(repr(member.value) for member in enum)
        raise InvalidRequestError(
            f"{name}={value!r} is not one of {allowed}. {NOTHING_SENT}", source=SOURCE
        ) from None


def _check_time_parameters(
    sent: Mapping[str, str | list[str]],
    since_time_period: str | None,
    until_time_period: str | None,
    last_time_period: int | None,
) -> None:
    """Refuse a combination of time parameters the Statistics API does not accept.

    "Using more than one Time parameter in the same query is not accepted. The only
    exception is using both sinceTimePeriod and untilTimePeriod." (api-statistics.md,
    "The Time parameter"). The Time parameters are a ``time`` or ``time_period`` filter,
    ``sinceTimePeriod``, ``untilTimePeriod`` and ``lastTimePeriod``; one alone, or exactly
    since with until, passes. Refused before any request (sdk-core ADR-0007).

    Raises:
        InvalidRequestError: Two or more of them, other than since with until; the
            message names the parameters given and the one exception.
    """
    given = [f"filters[{code!r}]" for code in sent if code.lower() in TIME_FILTERS]
    given += [
        name
        for name, value in (
            ("since_time_period", since_time_period),
            ("until_time_period", until_time_period),
            ("last_time_period", last_time_period),
        )
        if value is not None
    ]
    if len(given) > 1 and given != ["since_time_period", "until_time_period"]:
        raise InvalidRequestError(
            f"{', '.join(given)}: the Statistics API does not accept more than one time "
            "parameter in a query; the one exception is since_time_period with "
            f"until_time_period. {NOTHING_SENT}",
            source=SOURCE,
        )


async def get_data_async(
    dataset_code: str,
    *,
    filters: Mapping[str, str | Sequence[str]] | None = None,
    lang: Lang = Lang.EN,
    since_time_period: str | None = None,
    until_time_period: str | None = None,
    last_time_period: int | None = None,
    geo_level: GeoLevel | None = None,
) -> Result[Cube]:
    """Get one Eurostat dataset, or a slice of it, as a JSON-stat 2.0 cube.

    One request to the Statistics API, on the Comext base for a ``DS-`` dataset (Comext
    trade, Prodcom), else the main base; a filtered ``DS-`` query refused as too large or
    queued asks for its dimensions too, so eight at most with the client's retries. The
    cube lists the dimensions in order (``id``, ``size``), each one's codes with positions
    and labels (``dimension``), and the cells with a value or a status (``value``,
    ``status``) by cell index, row-major over ``size``. A value is a number, or Eurostat's
    text where a Prodcom indicator is a unit or a flag (``"KG"``, ``":E"``). Keep slices
    small. A filter's code that its codelist lacks is refused before sending, a ``DS-``
    filter on no dimension after it. An unknown dataset, and a cube without a cell, raise
    ``NotFoundError``. A query Eurostat refuses or queues raises ``InvalidRequestError``,
    one over its limit ``QueryTooLarge``, each naming how to narrow it.

    Args:
        dataset_code: The dataset's online data code, upstream's ``datasetCode``, e.g.
            ``"apro_mk_cola"`` (cows' milk collection and dairy products, annual),
            ``"apro_cpnh1"`` (crop production), ``"ef_m_farmleg"`` (farm indicators by
            legal status) or ``"DS-059358"`` (Prodcom: sold production, exports and
            imports, on the Comext base).
        filters: Dimension code to one code or a list of codes, each sent as
            ``DIMENSION_CODE=VALUE``; any dimension of the dataset, codes as in the
            cube's ``dimension``, case-insensitive, e.g. ``{"geo": "AT", "time":
            ["2022", "2023"]}``, ``{"geo": "AT", "milkitem": "PRD"}`` or, for
            DS-059358, ``{"reporter": "AT", "product": "10411200"}`` (fish and marine
            oils, NACE 10.41); ``time`` (or ``time_period``) filters periods and is a
            time parameter. ``None`` asks for every code of every dimension. The codes of
            a dimension that one packaged codelist of the dataset's base feeds are checked
            against it before sending, ``geo``, ``unit`` or ``milkitem`` on the main base,
            ``reporter``, ``flow`` or ``indicators`` on the Comext base, as
            ``list_codes`` lists them; ``product``, which three codelists feed, and
            ``partner`` are sent unchecked. Eurostat keeps two lists of countries: GEO,
            the codelist of ``geo``, writes Greece ``EL`` and the United Kingdom ``UK``,
            and CXT_FREE_ISO, the codelist of ``reporter`` and ``partner`` on the Comext
            base, writes them ``GR`` and ``GB``; a code of the other list is refused for
            ``geo`` and ``reporter``. A code that the dataset does not use answers a cube
            without a cell, ``NotFoundError``, and so may a period not yet released.
        lang: Language of the labels: ``"EN"`` (the default), ``"FR"`` or ``"DE"``.
        since_time_period: The first time period, included, e.g. ``"2022"``; combines
            with ``until_time_period`` and with no other time parameter, any other
            combination refused before sending.
        until_time_period: The last time period, included, e.g. ``"2023"``; combines
            with ``since_time_period`` and with no other time parameter.
        last_time_period: The number of most recent time periods, e.g. ``2``; alone,
            without another time parameter.
        geo_level: Selects geo codes by level instead of a ``geo`` filter:
            ``"aggregate"``, ``"country"``, ``"nuts1"``, ``"nuts2"``, ``"nuts3"`` or
            ``"city"``; never together with ``filters["geo"]``, which Eurostat refuses.
    """
    comext = dataset_code.startswith(COMEXT_PREFIX)
    checked = CHECKED_FILTERS[COMEXT_BASE_URL if comext else BASE_URL]
    sent = _filters(filters, checked)
    _check_time_parameters(sent, since_time_period, until_time_period, last_time_period)
    lang = _member(Lang, lang, "lang")
    if geo_level is not None:
        geo_level = _member(GeoLevel, geo_level, "geo_level")
    request: dict[str, Any] = {
        "dataset_code": dataset_code,
        "filters": sent or None,
        "lang": lang.value,
        "since_time_period": since_time_period,
        "until_time_period": until_time_period,
        "last_time_period": last_time_period,
        "geo_level": None if geo_level is None else geo_level.value,
    }
    try:
        answer = await api.statistics.get_data(
            dataset_code,
            lang=lang,
            filters=sent,
            since_time_period=since_time_period,
            until_time_period=until_time_period,
            last_time_period=last_time_period,
            geo_level=geo_level,
        )
    except (QueryTooLarge, AsynchronousResponse) as refusal:
        if not comext:
            raise
        unknown = await _no_dimension(dataset_code, sent, _call("get_data", request), refusal)
        if unknown is None:
            raise
        raise unknown from refusal
    cube = answer.payload.cube
    if next(cube.observations(), None) is None:
        raise _no_data(request)
    updated = cube.updated
    meta = ResultMeta(
        source=SOURCE,
        endpoint=ENDPOINT,
        retrieved_at=answer.retrieved_at,
        published_at=updated,
        published_at_naive=updated is not None and updated.tzinfo is None,
        vintage=answer.payload.updated,
        request=request,
        names=_names(sent, checked),
    )
    return Result(data=cube, meta=meta)


get_data = sync(get_data_async)


def _release_time(text: str | None, form: str | None = None) -> datetime | None:
    """A release time as printed, parsed: ``form`` for ``strptime``, else ISO 8601.

    ``None`` when there is no text.
    """
    if text is None:
        return None
    return datetime.strptime(text, form) if form else datetime.fromisoformat(text)


CREATION_DATE = "%Y%m%dT%H%M"
"""How the TOC prints its ``creationDate``: ``"20261027T1000"``, no zone."""


def _toc_meta(name: str, search: str | None) -> ResultMeta:
    """``meta`` of a list cut from the table of contents, its leaves or its folders.

    Its ``creationDate`` as printed is the ``vintage``, and the same time without a zone
    ``published_at`` (sdk-core ADR-0041 decision 2).
    """
    created = params.list_info()[name].creation_date
    return params.packaged(name).meta(
        SOURCE,
        request={"search": search},
        vintage=created,
        published_at=_release_time(created, CREATION_DATE),
        published_at_naive=created is not None,
    )


async def list_datasets_async(*, search: str | None = None) -> Result[list[Dataset]]:
    """Find Eurostat datasets and tables by code, title or folder.

    Answers from the package's copy of Eurostat's table of contents, without a request:
    every dataset and pre-defined table of the navigation tree, over 10,000 leaves. A leaf
    has its ``code``, what ``get_data`` takes, ``type``, English ``title``, folders
    (``path``) and the nearest one's code (``folder``), last data update and structure
    change, periods, number of values, explanation (``metadata_html``), the institution
    that Eurostat names for its data (``source``) and, on most tables, a
    ``short_description``, plain text or HTML. The copy takes no filter, so the package
    filters after the fetch, by ``search``. The Comext base's DS- datasets, which the table
    of contents lacks, are ``list_dataflows``'s. ``meta.vintage`` is the table of contents'
    ``creationDate`` and ``meta.retrieved_at`` the copy's fetch: a dataset added since is
    missing until a refresh.

    Args:
        search: Text to look for, ignoring case, in a leaf's code, English title or
            ``path``, the folders above it, e.g. ``"apro_mk"``, ``"milk"`` or ``"Milk and
            milk products"`` for the leaves below that folder; give one, since the whole
            table is far more than one answer shows. ``None`` keeps every leaf.
    """
    found = [
        leaf for leaf in params.datasets() if matches(search, leaf.code, leaf.title, leaf.path)
    ]
    return Result(data=found, meta=_toc_meta(params.TOC, search))


list_datasets = sync(list_datasets_async)


async def list_folders_async(*, search: str | None = None) -> Result[list[Folder]]:
    """Find the folders of Eurostat's table of contents by code, title or folder above.

    Answers from the package's copy of the table of contents, the one ``list_datasets``
    reads, without a request: every folder of the navigation tree, in its order, with its
    ``code``, English ``title`` and ``parent``, the code of the folder above it, ``None`` at
    the top. ``list_datasets`` names each leaf's folder by its code (``folder``), and its
    ``search`` takes a folder's title for the leaves below it. A folder that Eurostat lists
    at several places is one record per place. The copy takes no filter, so the package
    filters after the fetch, by ``search``. ``meta.vintage`` is the table of contents'
    ``creationDate`` and ``meta.retrieved_at`` the copy's fetch.

    Args:
        search: Text to look for, ignoring case, in a folder's ``code``, English ``title`` or
            ``parent``, e.g. ``"Milk and milk products"``, or ``"apro_mk"`` for that folder
            and those right under it. ``None`` keeps every folder.
    """
    found = [
        folder
        for folder in params.folders()
        if matches(search, folder.code, folder.title, folder.parent)
    ]
    return Result(data=found, meta=_toc_meta(params.FOLDERS, search))


list_folders = sync(list_folders_async)


def _printed_meta(name: str, search: str | None, printed: str | None) -> ResultMeta:
    """``meta`` of the packaged list ``name``, whose release Eurostat prints in ISO 8601.

    ``printed`` is that time as printed, from the index: the ``vintage``, and as read the
    ``published_at`` (sdk-core ADR-0041 decision 2).
    """
    published = _release_time(printed)
    return params.packaged(name).meta(
        SOURCE,
        request={"search": search},
        vintage=printed,
        published_at=published,
        published_at_naive=published is not None and published.tzinfo is None,
    )


async def list_dataflows_async(*, search: str | None = None) -> Result[list[ComextDataflow]]:
    """Find the Comext base's datasets, Comext trade and Prodcom production, by id or label.

    Answers from the package's copy of the Comext base's list of its dataflows, without a
    request: its datasets, whose codes start with ``DS-``, which the table of contents that
    ``list_datasets`` reads does not hold. Each has its ``id``, what ``get_data`` takes,
    ``label``, ``dissemination_object_type``, the times of its last data update and
    structure change with Eurostat's zone (``update_data``, ``update_structure``) and its
    explanation (``esms_html``). The copy takes no filter, so the package filters after the
    fetch, by ``search``. ``meta.vintage`` is the list's ``updated`` and
    ``meta.retrieved_at`` the copy's fetch: a dataset added since is missing until a
    refresh.

    Args:
        search: Text to look for, ignoring case, in a dataflow's ``id`` or ``label``, e.g.
            ``"DS-"`` or ``"trade"``. ``None`` keeps every dataflow.
    """
    updated = params.list_info()[params.COMEXT_DATAFLOWS].updated
    found = [flow for flow in params.dataflows() if matches(search, flow.id, flow.label)]
    return Result(data=found, meta=_printed_meta(params.COMEXT_DATAFLOWS, search, updated))


list_dataflows = sync(list_dataflows_async)


async def list_categories_async(*, search: str | None = None) -> Result[list[SchemeCategory]]:
    """Find the categories of Eurostat's navigation tree, those ``list_folders`` lacks too.

    Answers from the package's copy of the category schemes of Eurostat's SDMX 2.1 API,
    without a request: the sections that ``list_folders`` answers, and a second tree of
    pre-defined tables, ``dissemination_perspective_id`` ``"T"``, which the table of contents
    does not hold. A row is a scheme or a category, with its scheme, its ``category``, the ids
    from the top of the scheme down to it, as ``list_categorisations`` names it, its English
    ``label`` and the page that explains it (``esms_html``). The copy takes no filter, so the
    package filters after the fetch, by ``search``. ``meta.vintage`` is the time that Eurostat
    prepared the answer and ``meta.retrieved_at`` the copy's fetch: a category added since is
    missing until a refresh.

    Args:
        search: Text to look for, ignoring case, in a row's ``category_scheme``, ``category``,
            ``id`` or ``label``, e.g. ``"apro_anip"`` for that category and those below it, or
            ``"t_agric"`` for one scheme. ``None`` keeps every row.
    """
    found = [
        row
        for row in params.categories()
        if matches(search, row.category_scheme, row.category, row.id, row.label)
    ]
    prepared = params.list_info()[params.CATEGORIES].prepared
    return Result(data=found, meta=_printed_meta(params.CATEGORIES, search, prepared))


list_categories = sync(list_categories_async)


async def list_categorisations_async(*, search: str | None = None) -> Result[list[Categorisation]]:
    """Find where a dataset, a table, an extraction or a link stands in the navigation tree.

    Answers from the package's copy of the categorisations of Eurostat's SDMX 2.1 API, without
    a request, with the places that ``list_datasets`` lacks: the tree of pre-defined tables,
    saved extractions of a dataset (``"EXTRACTION"``) and links to the Comext base's datasets
    (``"EXTERNAL_LINK"``). A row has its ``source``, a dataset's code in capitals, its
    ``category``, as ``list_categories`` names it, and whether this is its primary place. The
    copy takes no filter, so the package filters after the fetch, by ``search``.
    ``meta.vintage`` is the time that Eurostat prepared the answer and ``meta.retrieved_at``
    the copy's fetch: a place added since is missing until a refresh.

    Args:
        search: Text to look for, ignoring case, in a row's ``source``, ``external_code``,
            ``category_scheme``, ``category`` or ``label``, e.g. ``"apro_mk_cola"`` for the
            places of one dataset, or ``"t_apro_mk"`` for what stands in one category. Give
            one, since the whole list is far more than one answer shows; ``None`` keeps every
            row.
    """
    found = [
        row
        for row in params.categorisations()
        if matches(
            search, row.source, row.external_code, row.category_scheme, row.category, row.label
        )
    ]
    prepared = params.list_info()[params.CATEGORISATIONS].prepared
    return Result(data=found, meta=_printed_meta(params.CATEGORISATIONS, search, prepared))


list_categorisations = sync(list_categorisations_async)


CODES_OF_A_DATASET = (
    "For a dimension whose codelist you do not know, list_dataset_codes (over MCP, the tool "
    "eurostat_list_dataset_codes) lists the codes a dataset holds, with their labels."
)
"""What closes the refusal of a codelist that Eurostat does not hold."""

EVERY_CODELIST = "ALL"
"""Eurostat's wildcard for every codelist of an agency, in capitals as an id is sent: "The
keyword 'all' can be used as a wildcard with the agencyID or resourceID parameter"
(``sdmx2-1/structure-queries.md``)."""

LATEST = "latest"
"""Eurostat's keyword for a codelist's newest version, its default
(``sdmx2-1/structure-queries.md``)."""

DOT_SEGMENTS = frozenset({".", ".."})
"""Texts a URL resolves away as a path segment before sending."""


def _packaged_codelists() -> dict[str, params.ListInfo]:
    """The packaged codelists' records in ``reference/lists.json``, by the codelist's id."""
    return {
        info.id: info
        for info in params.list_info().values()
        if info.kind == "codelist" and info.id is not None
    }


def _packaged_codelist(
    info: params.ListInfo,
    search: str | None,
    request: Mapping[str, Any],
) -> Result[list[Code]]:
    """The codes of the packaged codelist ``info`` names that ``search`` keeps, with meta.

    sdk-core ADR-0041 decision 1: the packaged file's ``meta``, its version as ``vintage``
    and its ``LAST_UPDATED`` as ``published_at``, with the zone Eurostat prints; ``None``
    when the codelist carries no ``LAST_UPDATED`` (CXT_EU_FLUX).
    """
    packaged = params.packaged(info.name)
    found = [entry for entry in params.codes(info.name) if matches(search, entry.code, entry.label)]
    published = _release_time(info.last_updated)
    meta = packaged.meta(
        SOURCE,
        request=request,
        vintage=info.version,
        published_at=published,
        published_at_naive=published is not None and published.tzinfo is None,
    )
    return Result(data=found, meta=meta)


def _check_codelist(resource_id: str, codelist: str, version: str | None) -> None:
    """Refuse a codelist or a version whose path would ask for something else.

    An empty text and a dot segment leave the path of every codelist of the agency, as the
    wildcard ``all`` asks for it, or of every version.

    Raises:
        InvalidRequestError: ``codelist`` or ``version`` is one of these.
    """
    nothing = {"", EVERY_CODELIST, *DOT_SEGMENTS}
    if resource_id in nothing:
        raise InvalidRequestError(
            f"codelist={codelist!r} names no codelist: give the id of one, e.g. 'geo' or "
            f"'na_item'. {NOTHING_SENT}",
            source=SOURCE,
        )
    if version is not None and version.strip().upper() in nothing:
        raise InvalidRequestError(
            f"version={version!r} names no version: give one, e.g. '29.0', or {LATEST!r} for "
            f"Eurostat's newest. {NOTHING_SENT}",
            source=SOURCE,
        )


def _no_codelist(resource_id: str, codelist: str, lang: Lang, version: str | None) -> NotFoundError:
    """The refusal of a codelist that neither base has as asked.

    Raised after both bases were asked, so it says so (conventions §5). For a packaged id it
    names the package's copy and how to get it, and for any other the closest packaged ones.
    """
    asked = {"codelist": codelist}
    if lang is not Lang.EN:
        asked["lang"] = lang.value
    if version is not None:
        asked["version"] = version
    packaged = _packaged_codelists()
    if resource_id in packaged:
        left_out = " and ".join(name for name in asked if name != "codelist")
        hint = (
            f"The package carries {resource_id} {packaged[resource_id].version} with English "
            f"labels: leave {left_out} out for its copy"
        )
        if version is not None and version.strip().lower() != LATEST:
            hint += f", or give version={LATEST!r} for Eurostat's newest"
        hint += "."
    else:
        names = {id_: info.label or id_ for id_, info in packaged.items()}
        close = ", ".join(f"{id_} ({label})" for id_, label in closest(resource_id, names))
        hints = [f"Did you mean {close}?"] if close else []
        if version is not None:
            hints.append("Leave version out for a codelist's latest version.")
        hint = " ".join([*hints, CODES_OF_A_DATASET])
    call = ", ".join(f"{name}={value!r}" for name, value in asked.items())
    return NotFoundError(
        f"Eurostat holds no codelist for list_codes({call}): its main base and its Comext base "
        f"were asked, and neither has it. {hint}",
        source=SOURCE,
    )


def _asked_bases(resource_id: str, *, lang: Lang, version: str | None) -> list[str]:
    """The bases in the order in which ``list_codes`` asks them for a codelist.

    ``_client.codelist_bases``'s order, a base whose answer the client's cache holds first, so
    that a codelist of the second base comes again without a request, a page after the first
    among them (conventions §8; sdk-core ADR-0061, decision 9).
    """
    bases = list(codelist_bases(resource_id))
    held = [
        base_url
        for base_url in bases
        if cached(
            api.sdmx.code_list_url(
                params.AGENCY,
                resource_id,
                version=version,
                lang=lang.value.lower(),
                base_url=base_url,
            )
        )
    ]
    return [*held, *(base_url for base_url in bases if base_url not in held)]


async def _live_codelist(
    resource_id: str, *, lang: Lang, version: str | None
) -> tuple[str, Answer[Codelist]] | None:
    """The codelist as Eurostat serves it now, with the base that answered; ``None`` for none.

    One request, and a second on the other base where the first says that it has no such
    codelist; any other refusal stands. A base whose answer the cache holds is asked first,
    and answers without a request.
    """
    for base_url in _asked_bases(resource_id, lang=lang, version=version):
        try:
            answer = await api.sdmx.code_list_query(
                params.AGENCY,
                resource_id,
                version=version,
                lang=lang.value.lower(),
                base_url=base_url,
            )
        except NotFoundError:
            continue
        return base_url, answer
    return None


async def list_codes_async(
    codelist: str,
    *,
    search: str | None = None,
    lang: Lang = Lang.EN,
    version: str | None = None,
) -> Result[list[Code]]:
    """List the codes of one Eurostat codelist, the values a dimension filter takes.

    Any of Eurostat's codelists by its id. The package carries eighteen with English labels
    and answers them without a request; ``meta.retrieved_at`` is when its copy was fetched.
    Any other codelist, French or German labels and a ``version`` are asked of Eurostat
    (``codeListQuery``) and kept for five minutes: one request, and a second where the first
    of Eurostat's two bases has no such codelist, so eight at most with the client's retries.
    A codelist holds every code Eurostat defines in it, more than any one dataset uses: GEO
    has thousands. A dimension's filter takes its codes, e.g. ``get_data("apro_mk_cola",
    filters={"geo": "AT"})``. A codelist that Eurostat does not hold raises
    ``NotFoundError`` naming the closest packaged ones. ``meta.vintage`` is the codelist's
    version (``"29.0"``) and ``meta.published_at`` its last update, or ``None`` where it
    names none.

    Args:
        codelist: The codelist's id, case-insensitive, mostly the dimension's own name, e.g.
            ``"na_item"`` or ``"nace_r2"``. Packaged of the main base: ``"freq"``,
            ``"geo"``, ``"unit"``, ``"crops"``, ``"strucpro"``, ``"milkitem"``,
            ``"dairyprod"``, ``"statinfo"``, ``"leg_form"``, ``"farmtype"``,
            ``"so_eur"`` and ``"uaarea"``; of the Comext base ``"cxt_prodcom2_sold"``,
            the ``product`` codes of DS-059358 (sold production, exports and imports),
            ``"cxt_prodcom2_total"``, those of DS-059359 (total production),
            ``"cxt_indicators"``, the ``indicators`` codes of both, ``"cxt_nc"``, the
            ``product`` codes of DS-045409 and DS-059341, ``"cxt_free_iso"``, their
            ``reporter`` and ``partner`` codes and the Prodcom datasets' reporters, and
            ``"cxt_eu_flux"``, their ``flow`` codes.
        search: Text to look for in the code or the label, ignoring case, e.g.
            ``"austria"``, ``"AT"``, ``"wheat"`` or ``"fertilisers"``; ``None`` lists
            every code.
        lang: Language of the labels: ``"EN"`` (the default), ``"FR"`` or ``"DE"``; a label
            that Eurostat has not translated comes in English.
        version: One version of the codelist, e.g. ``"3.0"``, which may hold codes that a
            later one dropped, or ``"latest"``, Eurostat's own default, which asks Eurostat
            for the newest even where the package carries a copy. None, the default, answers
            the package's copy of a packaged codelist in English, fetched at
            ``meta.retrieved_at``, without a request (sdk-core ADR-0041, decision 1), and
            asks Eurostat for the newest of any other.
    """
    lang = _member(Lang, lang, "lang")
    resource_id = codelist.strip().upper()
    request = {"codelist": codelist, "search": search, "lang": lang.value, "version": version}
    packaged = _packaged_codelists().get(resource_id)
    if packaged is not None and lang is Lang.EN and version is None:
        return _packaged_codelist(packaged, search, request)
    _check_codelist(resource_id, codelist, version)
    live = await _live_codelist(resource_id, lang=lang, version=version)
    if live is None:
        raise _no_codelist(resource_id, codelist, lang, version)
    _, answer = live
    published = answer.payload.last_updated
    meta = ResultMeta(
        source=SOURCE,
        endpoint=api.sdmx.CODELIST_ENDPOINT,
        retrieved_at=answer.retrieved_at,
        published_at=published,
        published_at_naive=published is not None and published.tzinfo is None,
        vintage=answer.payload.extension.version,
        request=request,
    )
    found = [entry for entry in answer.payload.codes() if matches(search, entry.code, entry.label)]
    return Result(data=found, meta=meta)


list_codes = sync(list_codes_async)


DATAFLOW_VERSION = "1.0"
"""The version of every dataflow and content constraint of Eurostat's: "For non versioned
artefacts (dataflow, dataconstraints) the version value "1.0" "*" or "latest" are
equivalents" (``sdmx2-1/structure-queries.md``)."""

MAIN_REFERENCES = "descendants"
"""What the main base's dataflow query asks for beside the dataflow: its data structure,
codelists and concept scheme ("Returns dataflow and data structure, as for children, with
codelists and concept schemes", ``structure-queries.md``)."""

MAIN_DETAIL = "referencepartial"
"""The main base's codelists cut to the codes the dataset uses ("if a dataflow has been
constrained, then the codelists referenced by the DSD referenced by the dataflow should only
contain the codes referenced by the content constraint", ``structure-queries.md``), which the
main base honours: apro_mk_cola's GEO comes with its 45 codes, ``isPartial="true"``."""

COMEXT_REFERENCES = "children"
"""What the Comext base's dataflow query asks for beside the dataflow: its data structure
alone, "without codelists and concept schemes" (``structure-queries.md``). A trade dataset's
codelists with its descendants would be tens of MB, CXT_NC's tens of thousands of codes
among them, so its codes come from its content constraint and their labels from the codelists
that ``list_codes`` reads (ADR-0001, decision 3)."""

FIND_A_DATASET = (
    "list_datasets (over MCP, the tool eurostat_list_datasets) finds a dataset's code by a word "
    "of its title, and list_dataflows (eurostat_list_dataflows) a DS- dataset's of Comext or "
    "Prodcom."
)
"""What closes the refusal of a dataset that Eurostat does not hold."""

COMEXT_COUNTS = (
    "The numbers of codes are those of the dataset's content constraint "
    "(contentConstraintQuery), the codes it holds; the dataflow is asked with "
    "references=children, which leaves out the concept scheme, so no dimension has a label."
)
"""The note of ``get_dataset_structure`` on a ``DS-`` dataset."""

COMEXT_LABELS = (
    "The codes are those of the dataset's content constraint, and their labels those of the "
    "codelists that list_codes reads: the package's copy in English, Eurostat's newest "
    "version in French or German; a code that the codelist lacks has no label."
)
"""The note of ``list_dataset_codes`` on a ``DS-`` dataset."""

NO_PERIODS = (
    "The dataflow asked of the main base, with detail=referencepartial, lists no periods; "
    "its content constraint (contentConstraintQuery) would, a request more that this tool "
    "does not send: get_dataset_structure gives the first and last period."
)
"""The note of ``list_dataset_codes`` on the main base's time dimension."""


def _flow_id(dataset_code: str) -> str:
    """The dataflow's id as sent, ``dataset_code`` stripped and in capitals.

    Raises:
        InvalidRequestError: ``dataset_code`` is empty, a dot segment or the wildcard
            ``all``, whose path names no one dataflow.
    """
    flow = dataset_code.strip().upper()
    if flow in {"", EVERY_CODELIST, *DOT_SEGMENTS}:
        raise InvalidRequestError(
            f"dataset_code={dataset_code!r} names no dataset: give the code of one, e.g. "
            f"'apro_mk_cola' or 'DS-059358'. {NOTHING_SENT}",
            source=SOURCE,
        )
    return flow


def _comext(flow: str) -> bool:
    """Whether the dataset is served on the Comext base, by upstream's rule."""
    return flow.startswith(COMEXT_PREFIX)


def _call(task: str, request: Mapping[str, Any]) -> str:
    """The call as given, its ``None`` and English arguments left out, for a refusal."""
    arguments = ", ".join(
        f"{name}={value!r}"
        for name, value in request.items()
        if value is not None and (name, value) != ("lang", Lang.EN.value)
    )
    return f"{task}({arguments})"


def _no_dataset(flow: str, call: str) -> NotFoundError:
    """The refusal of a dataset that Eurostat does not hold, raised after its request."""
    codes = (
        *(leaf.code for leaf in params.datasets()),
        *(flow.id for flow in params.dataflows()),
    )
    leaves = {code.upper(): code for code in codes}
    close = ", ".join(dict.fromkeys(code for _, code in closest(flow, leaves)))
    hint = f"Did you mean {close}? " if close else ""
    return NotFoundError(
        f"Eurostat holds no dataset for {call}: the request was sent, and Eurostat answered "
        f"that {flow} is not available. {hint}{FIND_A_DATASET}",
        source=SOURCE,
    )


async def _dataflow(
    flow: str, call: str
) -> tuple[Answer[SdmxStructure], SdmxDataflow, SdmxDataStructure]:
    """The dataset's dataflow and data structure: one request on its base.

    On the main base with its codelists cut to the codes it uses and its concept scheme,
    on the Comext base without them.

    Raises:
        NotFoundError: Eurostat holds no such dataset.
        ValidationError: The answer holds no dataflow of that id, or not its data structure.
    """
    try:
        if _comext(flow):
            answer = await api.sdmx.dataflow_query(
                params.AGENCY,
                flow,
                version=DATAFLOW_VERSION,
                references=COMEXT_REFERENCES,
                base_url=COMEXT_BASE_URL,
            )
        else:
            answer = await api.sdmx.dataflow_query(
                params.AGENCY,
                flow,
                version=DATAFLOW_VERSION,
                references=MAIN_REFERENCES,
                detail=MAIN_DETAIL,
            )
    except NotFoundError:
        raise _no_dataset(flow, call) from None
    structure = answer.payload
    dataflow = next((item for item in structure.dataflows if item.id.upper() == flow), None)
    ref = None if dataflow is None else dataflow.structure
    data_structure = next(
        (
            item
            for item in structure.data_structures
            if ref is None or (item.id == ref.id and ref.version in (None, item.version))
        ),
        None,
    )
    if dataflow is None or data_structure is None:
        missing = "dataflow" if dataflow is None else "data structure of the dataflow"
        raise ValidationError(
            f"{SOURCE} {api.sdmx.DATAFLOW_ENDPOINT}: the answer holds no {missing} {flow}",
            raw=structure,
            source=SOURCE,
        )
    return answer, dataflow, data_structure


async def _constraint(flow: str) -> tuple[Answer[SdmxStructure], Mapping[str, list[str]]]:
    """The values that a ``DS-`` dataset holds by dimension: one request.

    Raises:
        ValidationError: The answer holds no content constraint of that id.
    """
    answer = await api.sdmx.content_constraint_query(
        params.AGENCY, flow, version=DATAFLOW_VERSION, base_url=COMEXT_BASE_URL
    )
    found = next((item for item in answer.payload.constraints if item.id.upper() == flow), None)
    if found is None:
        raise ValidationError(
            f"{SOURCE} {api.sdmx.CONTENT_CONSTRAINT_ENDPOINT}: the answer holds no content "
            f"constraint {flow}",
            raw=answer.payload,
            source=SOURCE,
        )
    return answer, found.key_values


def _label(names: Mapping[str, str], lang: Lang) -> str | None:
    """The name in ``lang``, else in English, as JSON-stat gives an untranslated label."""
    return names.get(lang.value.lower()) or names.get(Lang.EN.value.lower())


def _ordered(data_structure: SdmxDataStructure) -> list[SdmxDimension]:
    return sorted(data_structure.dimensions, key=lambda dimension: dimension.position)


def _codelist(structure: SdmxStructure, dimension: SdmxDimension) -> SdmxCodelist | None:
    """The codelist of ``dimension`` that the answer holds, by its id and version."""
    ref = dimension.codelist
    if ref is None:
        return None
    return next(
        (
            item
            for item in structure.codelists
            if item.id == ref.id and ref.version in (None, item.version)
        ),
        None,
    )


def _release(dataflow: SdmxDataflow) -> tuple[str | None, datetime | None]:
    """``UPDATE_DATA`` as printed, the dataset's release, and read.

    Raises:
        ValidationError: ``UPDATE_DATA`` is no ISO 8601 time, which the error names, never
            the text.
    """
    printed = dataflow.annotation("UPDATE_DATA")
    try:
        return printed, _release_time(printed)
    except ValueError:
        raise ValidationError(
            f"{SOURCE} {api.sdmx.DATAFLOW_ENDPOINT}: UPDATE_DATA is no ISO 8601 time",
            raw=dataflow,
            source=SOURCE,
        ) from None


async def get_dataset_structure_async(
    dataset_code: str, *, lang: Lang = Lang.EN
) -> Result[DatasetStructure]:
    """Describe one Eurostat dataset: its title, last updates, size, periods and dimensions.

    Read from Eurostat's SDMX 2.1 structure (``dataflowQuery``): one request, two for a
    ``DS-`` dataset of Comext or Prodcom, whose codes come from its content constraint
    (``contentConstraintQuery``), so eight at most with the client's retries; not cached.
    The dimensions come in key order, each with its label, its codelist, which
    ``list_codes`` lists whole, and how many of its codes the dataset holds, which
    ``list_dataset_codes`` lists; the time dimension comes last. ``meta.vintage`` is the
    dataset's last update as printed (``"2026-11-05T11:00:00+0100"``) and
    ``meta.published_at`` the same time. A dataset that Eurostat does not hold raises
    ``NotFoundError``.

    Args:
        dataset_code: The dataset's code, case-insensitive, as ``list_datasets`` or
            ``list_dataflows`` gives it, e.g. ``"apro_mk_cola"`` (cows' milk collection and
            dairy products, annual), or ``"DS-045409"`` (EU trade by CN8 code).
        lang: Language of the labels: ``"EN"`` (the default), ``"FR"`` or ``"DE"``; a label
            that Eurostat has not translated comes in English.
    """
    lang = _member(Lang, lang, "lang")
    flow = _flow_id(dataset_code)
    request = {"dataset_code": dataset_code, "lang": lang.value}
    answer, dataflow, data_structure = await _dataflow(
        flow, _call("get_dataset_structure", request)
    )
    retrieved = answer.retrieved_at
    notes: list[str] = []
    if _comext(flow):
        constraint, values = await _constraint(flow)
        retrieved = min(retrieved, constraint.retrieved_at)
        counts = {dimension: len(codes) for dimension, codes in values.items()}
        notes.append(COMEXT_COUNTS)
    else:
        counts = {
            dimension.id: len(codelist.codes)
            for dimension in data_structure.dimensions
            if (codelist := _codelist(answer.payload, dimension)) is not None
        }
    concepts = {
        concept.id: concept.name
        for scheme in reversed(answer.payload.concept_schemes)
        for concept in scheme.concepts
    }
    dimensions = [
        {
            "id": dimension.id,
            "position": dimension.position,
            "label": _label(concepts.get(dimension.id, {}), lang),
            "codelist": None if dimension.codelist is None else dimension.codelist.id,
            "codelist_version": None if dimension.codelist is None else dimension.codelist.version,
            "code_count": counts.get(dimension.id),
        }
        for dimension in _ordered(data_structure)
    ]
    printed, published = _release(dataflow)
    record = parse(
        DatasetStructure,
        {
            "id": dataflow.id,
            "label": _label(dataflow.name, lang),
            "update_data": printed,
            "update_structure": dataflow.annotation("UPDATE_STRUCTURE"),
            "obs_count": dataflow.annotation("OBS_COUNT"),
            "obs_period_overall_oldest": dataflow.annotation("OBS_PERIOD_OVERALL_OLDEST"),
            "obs_period_overall_latest": dataflow.annotation("OBS_PERIOD_OVERALL_LATEST"),
            "dimensions": dimensions,
        },
        source=SOURCE,
        endpoint=api.sdmx.DATAFLOW_ENDPOINT,
    )
    meta = ResultMeta(
        source=SOURCE,
        endpoint=api.sdmx.DATAFLOW_ENDPOINT,
        retrieved_at=retrieved,
        published_at=published,
        published_at_naive=published is not None and published.tzinfo is None,
        vintage=printed,
        request=request,
        notes=notes,
    )
    return Result(data=record, meta=meta)


get_dataset_structure = sync(get_dataset_structure_async)


def _chosen(
    dimensions: list[SdmxDimension], dimension: str | None, flow: str, call: str
) -> list[SdmxDimension]:
    """The dimensions ``dimension`` names, compared without case, or all of them.

    ``"time"`` names the time dimension, as the Statistics API takes it.

    Raises:
        InvalidRequestError: The dataset has no such dimension; raised after the dataflow
            was asked, before any other request.
    """
    if dimension is None:
        return dimensions
    wanted = dimension.strip().lower()
    found = [
        item
        for item in dimensions
        if item.id.lower() == wanted or (item.time_dimension and wanted in TIME_FILTERS)
    ]
    if not found:
        listed = ", ".join(item.id for item in dimensions)
        raise InvalidRequestError(
            f"{flow} has no dimension {dimension!r}, which {call} asks for: its dimensions are "
            f"{listed}. Its dataflow was asked of Eurostat to learn them, and nothing more.",
            source=SOURCE,
        )
    return found


async def list_dataset_codes_async(
    dataset_code: str,
    *,
    dimension: str | None = None,
    search: str | None = None,
    lang: Lang = Lang.EN,
) -> Result[list[DatasetCode]]:
    """List the codes that one Eurostat dataset holds, one row each with its dimension and label.

    The values its filters take, fewer than its codelists hold. Read from Eurostat's SDMX 2.1
    structure (``dataflowQuery``), one request on the main base. A ``DS-`` dataset of Comext
    or Prodcom takes two, its codes and periods from its content constraint
    (``contentConstraintQuery``), and their labels come from ``list_codes``: two requests
    more at most for each codelist that the package carries no copy of in the language
    asked, CXT_FREQ among them, so twelve for a trade dataset in French, 48 with the
    client's retries; not cached. The package applies ``dimension`` and ``search`` after
    the fetch, and asks for the dataflow and the constraint whatever ``dimension`` names.
    ``"time"`` lists no period on the main base, whose dataflow holds none, and
    ``get_dataset_structure`` gives the first and last. ``meta.vintage`` is the dataset's
    last update as printed.

    Args:
        dataset_code: The dataset's code, case-insensitive, e.g. ``"apro_mk_cola"`` or
            ``"DS-045409"`` (EU trade by CN8 code).
        dimension: One dimension's id, case-insensitive, as ``get_dataset_structure``
            lists them, e.g. ``"geo"`` or ``"product"``, ``"time"`` for the periods;
            ``None`` lists every dimension's codes.
        search: Text to look for in the code or the label, ignoring case, e.g.
            ``"austria"`` or ``"1201"``; ``None`` keeps every code.
        lang: Language of the labels: ``"EN"`` (the default), ``"FR"`` or ``"DE"``; a label
            that Eurostat has not translated comes in English.
    """
    lang = _member(Lang, lang, "lang")
    flow = _flow_id(dataset_code)
    request = {"dataset_code": dataset_code, "dimension": dimension, "search": search}
    request["lang"] = lang.value
    call = _call("list_dataset_codes", request)
    answer, dataflow, data_structure = await _dataflow(flow, call)
    chosen = _chosen(_ordered(data_structure), dimension, flow, call)
    retrieved = answer.retrieved_at
    rows: list[DatasetCode] = []
    if _comext(flow):
        constraint, values = await _constraint(flow)
        retrieved = min(retrieved, constraint.retrieved_at)
        labels: dict[str, dict[str, str | None]] = {}
        for item in chosen:
            if item.codelist is not None and item.codelist.id not in labels:
                codes = await list_codes_async(item.codelist.id, lang=lang)
                retrieved = min(retrieved, codes.meta.retrieved_at)
                labels[item.codelist.id] = {code.code: code.label for code in codes.data}
        for item in chosen:
            named = {} if item.codelist is None else labels[item.codelist.id]
            rows.extend(
                DatasetCode(dimension=item.id, code=code, label=named.get(code))
                for code in values.get(item.id, [])
            )
        endpoint = api.sdmx.CONTENT_CONSTRAINT_ENDPOINT
        notes = [COMEXT_LABELS]
    else:
        for item in chosen:
            codelist = _codelist(answer.payload, item)
            rows.extend(
                DatasetCode(dimension=item.id, code=code.id, label=_label(code.name, lang))
                for code in ([] if codelist is None else codelist.codes)
            )
        endpoint = api.sdmx.DATAFLOW_ENDPOINT
        notes = [NO_PERIODS] if any(item.time_dimension for item in chosen) else []
    printed, published = _release(dataflow)
    meta = ResultMeta(
        source=SOURCE,
        endpoint=endpoint,
        retrieved_at=retrieved,
        published_at=published,
        published_at_naive=published is not None and published.tzinfo is None,
        vintage=printed,
        request=request,
        notes=notes,
    )
    found = [row for row in rows if matches(search, row.code, row.label)]
    return Result(data=found, meta=meta)


list_dataset_codes = sync(list_dataset_codes_async)


UNREAD_FORMS: Mapping[DataFormat | None, str] = {
    None: "SDMX-ML 2.1 Generic, Eurostat's default form",
    DataFormat.SDMX_2_1_STRUCTURED: "SDMX-ML 2.1 Structure Specific Data",
    DataFormat.TSV: "TSV",
}
"""The forms of a download that no parser of the package reads, by the name the note gives
them: ``download_dataset`` writes them as Eurostat sends them and reads no release from them
(conventions §4), so its ``meta.vintage`` and ``meta.published_at`` are ``None``."""


def _release_note(form: DataFormat | None) -> str:
    """The note of a download in a form that the package reads no release from."""
    return (
        f"The release is read from an SDMX-CSV or JSON-stat file alone, and this file is "
        f"{UNREAD_FORMS[form]}, written as Eurostat sent it: meta.vintage and "
        "meta.published_at are None."
    )


def _file_release(
    path: Path, form: Literal[DataFormat.SDMX_CSV, DataFormat.JSON]
) -> tuple[str | None, datetime | None]:
    """The file's release as printed and as read, through the parser module of its form.

    SDMX-CSV's first row's ``LAST UPDATE``, a naive time, read with the header and that row
    alone, or JSON-stat's ``updated``, with Eurostat's zone, read with ``_read_updated`` from
    the document, which JSON holds whole once; ``(None, None)`` for an SDMX-CSV file
    without a row and a JSON-stat one without ``updated``.

    Raises:
        ValidationError: The file is not of its form as its module reads it: for SDMX-CSV
            its header or first row, a ``LAST UPDATE`` printed in another form among them,
            for JSON-stat a file that is no JSON or an ``updated`` that is no ISO 8601 time.
    """
    if form is DataFormat.JSON:
        return _read_updated(path)
    with closing(parse_sdmx_csv(path)) as rows:
        first = next(rows, None)
    if first is None:
        return None, None
    return _last_update_as_printed(path), first.last_update


async def _download(
    flow_ref: str,
    target: Path,
    request: Mapping[str, Any],
    *,
    key: str,
    provider_ref: str | None = None,
    start_period: str | None,
    end_period: str | None,
    first_n_observations: int | None = None,
    last_n_observations: int | None = None,
    detail: Detail | None = None,
    return_data: ReturnData | None = None,
    lang: Lang | None = None,
    label: Label | None = None,
    form: DataFormat | None = None,
    compressed: bool = False,
) -> Result[Downloaded]:
    """Stream one data query to ``target``, with its meta.

    The release is read from an SDMX-CSV or JSON-stat file through the parser of its form
    (``_file_release``): ``vintage`` as printed and ``published_at`` as read (sdk-core
    ADR-0041 decision 2); a file of another form gives neither, and a note says why.
    ``request`` is ``meta.request`` as given.

    Raises:
        ValidationError: The file cannot be read for its release, as ``_file_release``
            says for each form: for SDMX-CSV its header or first row, for JSON-stat the
            document or its ``updated``; a JSON document that is no JSON-stat dataset is
            not refused. The file stays at ``target``.
    """
    downloaded = await api.sdmx.data_query(
        flow_ref,
        target,
        key=key,
        provider_ref=provider_ref,
        start_period=start_period,
        end_period=end_period,
        first_n_observations=first_n_observations,
        last_n_observations=last_n_observations,
        detail=None if detail is None else detail.value,
        return_data=None if return_data is None else return_data.value,
        lang=None if lang is None else lang.value.lower(),
        label=None if label is None else label.value,
        format=None if form is None else form.value,
        compressed=compressed,
    )
    notes: list[str] = []
    if form is DataFormat.SDMX_CSV or form is DataFormat.JSON:
        vintage, published = _file_release(downloaded.path, form)
    else:
        vintage, published = None, None
        notes.append(_release_note(form))
    meta = ResultMeta(
        source=SOURCE,
        endpoint=api.sdmx.DATA_ENDPOINT,
        retrieved_at=downloaded.retrieved_at,
        published_at=published,
        published_at_naive=published is not None and published.tzinfo is None,
        vintage=vintage,
        request=dict(request),
        notes=notes,
    )
    return Result(data=downloaded, meta=meta)


async def download_dataset_async(
    flow_ref: str,
    key: str = "",
    *,
    provider_ref: str | None = None,
    start_period: str | None = None,
    end_period: str | None = None,
    first_n_observations: int | None = None,
    last_n_observations: int | None = None,
    detail: Detail | None = None,
    return_data: ReturnData | None = None,
    lang: Lang | None = None,
    label: Label | None = None,
    format: DataFormat | None = None,
    compressed: bool = False,
    dest: str | os.PathLike[str],
) -> Result[Downloaded]:
    """Download a Eurostat dataset, or a slice of it, as a file in the form asked.

    Python only, no MCP tool or HTTP route (a bulk task). One request to the SDMX 2.1 API
    (``sdmx/2.1/data/{flowRef}/{key}``), on Eurostat's Comext base for a ``DS-`` dataset
    (Comext trade, Prodcom production, e.g. ``"DS-059358"``) and on the main base for any
    other, streamed to ``dest``, never held in memory or cached; the file holds the answer
    as Eurostat sends it, whatever ``dest``'s name. Each setting left out sends nothing, for
    Eurostat's own default: without ``format`` SDMX-ML 2.1 Generic, its default form, and
    without ``compressed`` the plain file. ``parse_sdmx_csv(result.data.path)`` from
    ``xippios.eurostat.parse`` reads a file of ``format="SDMX-CSV"`` row by row and
    ``parse_json_stat`` one of ``format="JSON"`` whole; the package reads no other form.
    The release is read from the written file in those two forms: an SDMX-CSV file's header
    and first row alone, a JSON-stat file whole, once, as JSON is read, for its
    ``updated``. ``result.data`` is core's ``Downloaded``: the path, its size, the content
    type and Eurostat's file name (``"estat_apro_mk_cola_filtered_en.csv.gz"``). For
    SDMX-CSV ``meta.vintage`` is the first row's ``LAST UPDATE`` as printed
    (``"05/10/26 23:00:00"``, day first) and ``meta.published_at`` the same time, which
    Eurostat prints without a zone (``meta.published_at_naive``), both ``None`` when the
    file holds no row; for JSON-stat they are the dataset's ``updated``, with its zone; for
    any other form both are ``None``, and a note says why. ``key``
    is Eurostat's own: the dataset's dimensions but time, in structure order,
    dot-separated, empty for every code of a dimension, ``+`` between codes, as
    ``get_dataset_structure`` lists them, and ``list_dataset_codes`` the codes each
    takes; it is sent as given, never looked up. A
    Comext trade dataset is not served whole, only filtered (the user guide's Comext
    page; Prodcom's datasets are the exception). A query Eurostat would answer
    asynchronously raises ``errors.AsynchronousResponse``, an ``InvalidRequestError``, which
    says to send the same request again later, when Eurostat answers it with the file it
    prepared meanwhile (``docs/upstream/OBSERVED.md``, "A queued data query sent again later
    is answered with the file"), or to narrow it; one it refuses as too large raises
    ``QueryTooLarge`` (the user guide names 500,000 and 5,000,000 cells for a query it has
    not cached), naming how to narrow it, and a code that the dataset's structure does not
    allow in ``key`` ``InvalidRequestError`` with Eurostat's fault; each leaves ``dest``
    untouched. A file that the task cannot read for its release raises ``ValidationError``
    and stays at ``dest``: an SDMX-CSV file whose header or first row is not SDMX-CSV, a
    ``LAST UPDATE`` printed in another form among them, or a JSON-stat file that is no UTF-8
    JSON, a gzip file cut short among them, or whose ``updated`` is no ISO 8601 time; no
    file of another form is read. A JSON
    document that is no JSON-stat dataset is read for its ``updated`` alone and not
    refused, while ``parse_json_stat`` refuses it. ``dest`` must name a file in a
    directory that exists: a directory, or a missing one, is refused before any request,
    and so are a ``provider_ref`` without a ``key`` and a value outside its value set.

    Args:
        flow_ref: The dataset's online data code, upstream's ``flowRef``, e.g.
            ``"apro_mk_cola"`` (cows' milk collection and dairy products, annual),
            ``"ef_m_farmleg"`` (farm indicators by legal status) or ``"DS-059358"``
            (Prodcom: sold production, exports and imports).
        key: Eurostat's series key, e.g. ``"A...THS_T.AT"`` for apro_mk_cola (freq A,
            every milkitem and dairyprod, unit THS_T, geo AT), ``"A.PRD.D1110D.THS_T.AT+DE"``
            (two geo codes) or ``"A.AT.10411200."`` for DS-059358 (freq A, reporter AT,
            product 10411200, every indicator); ``""``, the default, downloads every code
            of every dimension, the whole dataset.
        provider_ref: The data's provider, Eurostat's ``providerRef``, sent as a path
            segment after ``key``, which it needs, e.g. ``"ESTAT"``. ``None`` sends none.
        start_period: The first period, included, as the dataset prints it, e.g.
            ``"2022"`` or ``"2026-08"``; Eurostat's ``startPeriod``. ``None`` starts at the
            first.
        end_period: The last period, included, e.g. ``"2023"``; Eurostat's
            ``endPeriod``. ``None`` runs to the latest.
        first_n_observations: The oldest observations of each series, e.g. ``1``;
            Eurostat's ``firstNObservations``. ``None`` keeps them all.
        last_n_observations: The most recent observations of each series, e.g. ``2``;
            Eurostat's ``lastNObservations``. ``None`` keeps them all.
        detail: What of each series the file holds: ``"full"``, everything,
            ``"dataonly"``, no attributes, ``"serieskeysonly"``, the series' keys alone, or
            ``"nodata"``, the series' attributes without observations; the last two give
            an SDMX-CSV file without ``TIME_PERIOD`` and ``OBS_VALUE``, which
            ``parse_sdmx_csv`` reads. Eurostat's ``detail``; ``None`` sends none, for
            Eurostat's ``full``.
        return_data: ``"ALL"`` keeps the series that have no data, ``"DATA_ONLY"`` leaves
            them out; Eurostat's ``returnData``, for SDMX-CSV and TSV. ``None`` sends none,
            for Eurostat's ``DATA_ONLY``.
        lang: The language of the labels: ``"EN"``, ``"FR"`` or ``"DE"``, sent in lower
            case; Eurostat's ``lang``. ``None`` sends none, for Eurostat's English.
        label: What a cell of a dimension or attribute holds: ``"id"``, the code,
            ``"name"``, its name, or ``"both"``; Eurostat's ``label``, for SDMX-CSV.
            ``None`` sends none, for the codes.
        format: The file's form, Eurostat's ``format``: ``"SDMX_2.1_STRUCTURED"``, SDMX-ML
            2.1 Structure Specific Data, ``"SDMX-CSV"``, which ``parse_sdmx_csv`` reads,
            ``"JSON"``, JSON-stat, which ``parse_json_stat`` reads, or ``"TSV"``. ``None``,
            the default, sends none, for Eurostat's SDMX-ML 2.1 Generic, "which is supported
            by default" (``sdmx2-1/data-query.md``).
        compressed: ``True`` asks for the file gzip-compressed (``compressed=true``), in
            any form, as the user guide documents the parameter for the data query without
            naming a form; ``False``, the default, sends nothing, for Eurostat's plain file.
        dest: The file to write, e.g. ``"apro_mk_cola.xml"`` or
            ``Path("data") / "ef_m_farmleg.csv"``, in a directory that exists; a file there
            is replaced once the download is complete.
    """
    if key in DOT_SEGMENTS:
        raise InvalidRequestError(
            f"key={key!r} wildcards every dimension, which a URL cannot carry as a path "
            f'segment: pass key="" for every code of every dimension. {NOTHING_SENT}',
            source=SOURCE,
        )
    if provider_ref is not None and (not key or provider_ref in {"", *DOT_SEGMENTS}):
        raise InvalidRequestError(
            f"provider_ref={provider_ref!r} with key={key!r}: providerRef is the path's "
            "segment after the key, so it takes a key, one position per dimension, empty for "
            f"every code of one, and a provider that is no dot segment. {NOTHING_SENT}",
            source=SOURCE,
        )
    form = None if format is None else _member(DataFormat, format, "format")
    detail = None if detail is None else _member(Detail, detail, "detail")
    return_data = None if return_data is None else _member(ReturnData, return_data, "return_data")
    lang = None if lang is None else _member(Lang, lang, "lang")
    label = None if label is None else _member(Label, label, "label")
    request = {
        "flow_ref": flow_ref,
        "key": key,
        "provider_ref": provider_ref,
        "start_period": start_period,
        "end_period": end_period,
        "first_n_observations": first_n_observations,
        "last_n_observations": last_n_observations,
        "detail": None if detail is None else detail.value,
        "return_data": None if return_data is None else return_data.value,
        "lang": None if lang is None else lang.value,
        "label": None if label is None else label.value,
        "format": None if form is None else form.value,
        "compressed": compressed,
    }
    return await _download(
        flow_ref,
        Path(dest),
        request,
        key=key,
        provider_ref=provider_ref,
        start_period=start_period,
        end_period=end_period,
        first_n_observations=first_n_observations,
        last_n_observations=last_n_observations,
        detail=detail,
        return_data=return_data,
        lang=lang,
        label=label,
        form=form,
        compressed=compressed,
    )


download_dataset = sync(download_dataset_async)
