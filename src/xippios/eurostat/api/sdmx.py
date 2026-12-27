"""The SDMX 2.1 API's operations: codelist, structure and data queries.

``codeListQuery``, ``dataflowQuery``, ``contentConstraintQuery``, ``categorySchemeQuery``,
``categorisationQuery`` and ``dataQuery``.

Reference: ``docs/upstream/api/sdmx-rest.wadl``, resources under
``dissemination/sdmx/2.1/``. The same operations on the second base, for the ``DS-``
datasets of Comext and Prodcom, are ``docs/upstream/api/comext/sdmx-rest.wadl``, the
main one's but for its ``resources base`` (``comext/dissemination/sdmx/2.1/``):
``data_query`` requests a ``DS-`` flow there, every other on the main base
(``_client.url_for``;
``docs/upstream/user-guide/api-detailed-guidelines/prefixed-datasets.md``), and
``code_list_query`` takes the base as ``base_url``, since no page of the guide says which
base serves a codelist (``_client.codelist_bases`` orders the two for ``list_codes``).

``GET sdmx/2.1/codelist/{agencyID}/{resourceID}`` and the same with ``/{version}``: the
resources ``codelist/{agencyID}/{resourceID}`` and
``codelist/{agencyID}/{resourceID}/{version}``, method ``GET`` with the id
``codeListQuery`` on both, whose query takes ``format``, ``lang``, ``compressed``,
``detail``, ``completestub`` and ``references``. The request's grammar is
``docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/structure-queries.md``:
``format`` "JSON for JSON-stat" (supported for codelists and dataflows only) and ``lang``
``en``, ``fr`` or ``de`` "Used for JSON or TSV response format", ``en`` by default; the
version, a path segment, is "latest" when left out. This wrapper sends ``format=JSON``
always, the one form the package reads a codelist in (decision D1 of
https://github.com/xippios/sdk-eurostat/pull/6), and without a version leaves the segment
out, for the latest: the guide's other sentence, that a query without a version returns
"all existing versions", is not what a JSON-stat answer does, which carries one version
(``docs/upstream/OBSERVED.md``, "A codelist in JSON-stat carries one version"). The answer
is one JSON-stat dimension (``models.Codelist``). ``list_codes`` calls this operation for
what the package carries no copy of, and ``scripts/refresh_reference.py`` for the copies.

``GET sdmx/2.1/dataflow/{agencyID}/{resourceID}/{version}``: the resource
``dataflow/{agencyID}/{resourceID}/{version}``, method ``GET`` with the id ``dataflowQuery``,
which the WADL also gives to ``dataflow``, ``dataflow/{agencyID}`` and
``dataflow/{agencyID}/{resourceID}``, whose query takes ``format``, ``lang``, ``compressed``,
``detail``, ``completestub`` and ``references``. ``GET
sdmx/2.1/contentconstraint/{agencyID}/{resourceID}/{version}``: the resource
``contentconstraint/{agencyID}/{resourceID}/{version}``, method ``GET`` with the id
``contentConstraintQuery``, which the WADL also gives to
``contentconstraint/{agencyID}/{resourceID}``, whose query takes ``compressed``. The grammar
is ``structure-queries.md`` again: "For non versioned artefacts (dataflow, dataconstraints)
the version value "1.0" "*" or "latest" are equivalents"; ``references`` ``children``
"Returns dataflow and data structure, without codelists and concept schemes" and
``descendants`` the same "with codelists and concept schemes"; ``detail``
``referencepartial`` "Same as full with the exception that referenced item schemes should
only include items used by the artefact to be returned", supported for a dataflow with
``references`` ``children`` or ``descendants``. Both wrappers send no ``format``, for the
default, SDMX-ML, the one form that holds a data structure and a constraint
(https://github.com/xippios/sdk-eurostat/issues/105), and answer
``models.SdmxStructure``, read by ``_sdmx_ml.read_structure`` (ADR-0001). An answer in SDMX-ML
is not cached: core's client stores a JSON answer alone (``get_answer``), so a structure is
asked again at each call. Like ``code_list_query`` they take the base as ``base_url``: a
``DS-`` dataset's structure is the Comext base's, and the dataflows of the Comext base,
``resourceID`` ``all``, are the Comext base's too, which ``url_for`` routes by a ``DS-``
code alone. ``get_dataset_structure`` and ``list_dataset_codes`` call them.
``dataflow_query_json`` is the second function on ``dataflowQuery``: it sends
``format=JSON``, "JSON for JSON-stat", and reads the list of dataflows it answers
(``models.DataflowCollection``). ``scripts/refresh_reference.py`` calls it for the Comext
base's ``all``, the list of the DS- datasets, which ``list_dataflows`` serves. Without
``base_url`` it asks the Comext base for a DS- id and the main base for any other
(``_client.url_for``); ``all`` is no DS- code, so the refresh names the Comext base.

``GET sdmx/2.1/categoryscheme/{agencyID}/{resourceID}`` and ``GET
sdmx/2.1/categorisation/{agencyID}/{resourceID}``: the resources of these paths, method
``GET`` with the ids ``categorySchemeQuery`` and ``categorisationQuery``, which the WADL also
gives to each path without ``resourceID``, without both ids and with ``/{version}``. The
first's query takes ``compressed``, ``detail``, ``completestub`` and ``references``, the
second's ``compressed`` alone. They are the guide's "Navigation artefacts"
(``docs/upstream/user-guide/api-getting-started/sdmx2.1.md``), a "Hierarchy of categories" and
the references of "one dataset into a category", and the guide asks for each with
``resourceID`` ``all``. ``category_scheme_query`` and ``categorisation_query`` read them as the
two wrappers above read a structure, and ``scripts/refresh_reference.py`` alone calls them, for
the copies that ``list_categories`` and ``list_categorisations`` serve.

``GET sdmx/2.1/data/{flowRef}/{key}``: the resources ``data/{flowRef}``,
``data/{flowRef}/{key}`` and ``data/{flowRef}/{key}/{providerRef}``, method ``GET`` with the
id ``dataQuery`` on each, whose query takes ``firstNObservations``, ``lastNObservations``,
``detail``, ``format``, ``lang``, ``compressed``, ``label`` and ``returnData``. The
request's grammar is ``docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/data-query.md``:
``data/{resourceID}/{key}?{format}&{startPeriod}&{endPeriod}&{firstNObservations}&``
``{lastNObservations}&{detail}&{compressed}&{returnData}``, where

- the key "defines values of the dimensions in the order of structure", "a dot ('.')
  separated list of dimension filtered values": a dimension left empty is not filtered,
  and "Explicit listing of values for a dimension is done using the plus '+' character"
  (``A.CP_MEUR.B1GQ.BE+LU``); without a key, ``data/{flowRef}``, no dimension is
  filtered, and the whole dataset is answered (``docs/upstream/OBSERVED.md``, "A data
  query without a key answered a whole dataset at once");
- ``providerRef``, the third segment of the path, names the data's provider; the WADL
  gives it the type ``ProviderRefType`` and the guide no word, so it follows a key, never
  an empty one;
- ``startPeriod`` and ``endPeriod`` filter on time (the guide's; the WADL lists
  neither), ``firstNObservations`` is "The maximum number of observations to be returned
  for each of the matching series, starting from the first observation", and
  ``lastNObservations`` the same "counting back from the most recent observation";
- ``detail`` ``dataonly``, ``serieskeysonly`` or ``nodata`` leaves the attributes, the
  observations, or both out, and ``returnData`` ``ALL`` keeps the series without data,
  "Only available for the TSV and SDMX-CSV formats";
- ``lang`` and ``label`` are the WADL's alone: ``lang`` of the type ``langType``, ``en``,
  ``fr`` or ``de`` in the Open API document (``docs/upstream/api/sdmx-rest.yaml``), and
  ``label`` of the type ``labelType``, whose values that document gives the SDMX 3.0 query's
  ``labels``, ``id``, ``name`` and ``both``;
- ``format`` is given "To get responses in other format than SDMX-ML 2.1 Generic, which is
  supported by default": ``SDMX_2.1_STRUCTURED``, ``SDMX-CSV`` "for SDMX-CSV 1.0 flat
  format", ``JSON`` "for JSON-stat" and ``TSV``; ``format=None``, the default, leaves it
  out, for Eurostat's default;
- ``compressed`` gives "responses in .gz compressed format": a gzip file under the
  plain answer's ``Content-Type``, ``application/vnd.sdmx.data+csv;version=1.0.0`` for
  SDMX-CSV, that decompresses to the plain answer byte for byte
  (``tests/fixtures/data_query/``; ``docs/upstream/OBSERVED.md``, "A data query answers
  SDMX-CSV under one media type, compressed or not"). The guide gives it no other value,
  so ``compressed=False``, the default, leaves it out, for the plain answer.

The answer is a file, streamed to disk with core's ``download`` and never held in
memory (sdk-core ADR-0040); ``parse.sdmx_csv`` reads an SDMX-CSV one, and
``parse.json_stat`` a JSON-stat one. A large request is answered
asynchronously or refused with HTTP 413 (``asynchronous-api.md``), which
``_client.classify`` maps.
"""

import os
import time
from datetime import UTC, datetime
from urllib.parse import quote

import httpx
from xippios.core import Downloaded
from xippios.core.client import Answer

from xippios.eurostat._client import BASE_URL, client, url_for
from xippios.eurostat._sdmx_ml import read_structure
from xippios.eurostat.models import Codelist, DataflowCollection, SdmxStructure

__all__ = [
    "CATEGORISATION_ENDPOINT",
    "CATEGORY_SCHEME_ENDPOINT",
    "CODELIST_ENDPOINT",
    "CONTENT_CONSTRAINT_ENDPOINT",
    "DATAFLOW_ENDPOINT",
    "DATA_ENDPOINT",
    "categorisation_path",
    "categorisation_query",
    "category_scheme_path",
    "category_scheme_query",
    "code_list_query",
    "code_list_url",
    "codelist_path",
    "content_constraint_path",
    "content_constraint_query",
    "data_path",
    "data_query",
    "dataflow_path",
    "dataflow_query",
    "dataflow_query_json",
]

CODELIST_ENDPOINT = "codeListQuery"
"""The codelist operation's name, the WADL's method id."""

DATA_ENDPOINT = "dataQuery"
"""The data operation's name, the WADL's method id."""

DATAFLOW_ENDPOINT = "dataflowQuery"
"""The dataflow operation's name, the WADL's method id."""

CONTENT_CONSTRAINT_ENDPOINT = "contentConstraintQuery"
"""The content constraint operation's name, the WADL's method id."""

CATEGORY_SCHEME_ENDPOINT = "categorySchemeQuery"
"""The category scheme operation's name, the WADL's method id."""

CATEGORISATION_ENDPOINT = "categorisationQuery"
"""The categorisation operation's name, the WADL's method id."""


def codelist_path(agency_id: str, resource_id: str, version: str | None = None) -> str:
    """The path of one codelist under either base URL, e.g. ``"sdmx/2.1/codelist/ESTAT/GEO"``.

    A packaged codelist's ``endpoint``; with a version, its segment follows, e.g.
    ``"sdmx/2.1/codelist/ESTAT/GEO/29.0"``. An empty id or version, and one that is a dot
    segment (``"."``, ``".."``), is a caller's to refuse: the path would be another one's.
    """
    path = f"sdmx/2.1/codelist/{quote(agency_id, safe='')}/{quote(resource_id, safe='')}"
    return path if version is None else f"{path}/{quote(version, safe='')}"


def code_list_url(
    agency_id: str,
    resource_id: str,
    *,
    version: str | None = None,
    lang: str | None = None,
    base_url: str = BASE_URL,
) -> httpx.URL:
    """The URL that ``code_list_query`` sends for the same arguments, its query included.

    E.g. ``https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/codelist/ESTAT/GEO?format=JSON``:
    the key under which the client's cache holds the answer, which ``list_codes`` reads to
    ask first a base whose answer the cache holds, without a request.
    """
    path = codelist_path(agency_id, resource_id, version)
    return httpx.URL(f"{base_url}/{path}", params=_codelist_params(lang))


def _codelist_params(lang: str | None) -> dict[str, str]:
    params: dict[str, str] = {"format": "JSON"}
    if lang is not None:
        params["lang"] = lang
    return params


async def code_list_query(
    agency_id: str,
    resource_id: str,
    *,
    version: str | None = None,
    lang: str | None = None,
    base_url: str = BASE_URL,
) -> Answer[Codelist]:
    """Call ``codeListQuery``: one version of one codelist as JSON-stat, the latest by default.

    The codelist ``GEO`` holds the label of a country. The Statistics API's lookup of one,
    ``getCountryLabelResponse``, has no wrapper, since Eurostat refuses it
    (``docs/upstream/OBSERVED.md``, "The lookup of a country's label is no longer
    supported").

    Args:
        agency_id: ``agencyID``, the maintaining agency, e.g. ``"ESTAT"``.
        resource_id: ``resourceID``, the codelist's id, e.g. ``"GEO"``.
        version: ``version``, e.g. ``"29.0"``, or the guide's keyword ``"latest"``;
            ``None`` leaves the segment out, for the latest.
        lang: ``lang``, the labels' language, e.g. ``"en"``; ``None`` leaves it out
            (upstream: ``en``).
        base_url: The base that serves the codelist: ``_client.BASE_URL``, the default,
            or ``_client.COMEXT_BASE_URL`` for a codelist of the Comext and Prodcom
            datasets.

    Returns:
        Core's ``Answer``: the parsed ``Codelist`` as ``payload``, and ``retrieved_at``,
        timezone-aware UTC, on a cache hit the time the entry was stored, else the time
        the answer arrived.

    Raises:
        NotFoundError: Eurostat answers HTTP 404: with a fault, it says that the base has
            no such codelist, and by assumption that it has none in this version; without
            one, core maps the status (``error_from_response``), an answer that is not
            recorded.
        XippiosError: The taxonomy error for another refusal.
        ValidationError: The answer is not a JSON-stat dimension.
    """
    return await client.get_answer(
        f"{base_url}/{codelist_path(agency_id, resource_id, version)}",
        params=_codelist_params(lang),
        parse=Codelist,
        endpoint=CODELIST_ENDPOINT,
    )


def _structure_path(
    resource: str, agency_id: str, resource_id: str, version: str | None = None
) -> str:
    path = f"sdmx/2.1/{resource}/{quote(agency_id, safe='')}/{quote(resource_id, safe='')}"
    return path if version is None else f"{path}/{quote(version, safe='')}"


def dataflow_path(agency_id: str, resource_id: str, version: str | None = None) -> str:
    """The path of a dataflow under either base URL, e.g. ``"sdmx/2.1/dataflow/ESTAT/all"``.

    With a version, its segment follows, e.g. ``"sdmx/2.1/dataflow/ESTAT/APRO_MK_COLA/1.0"``;
    the guide's wildcard ``all`` as ``resource_id`` names every dataflow of the agency. An
    empty id or version, and one that is a dot segment, is a caller's to refuse.
    """
    return _structure_path("dataflow", agency_id, resource_id, version)


async def _structure(url: str, params: dict[str, str], endpoint: str) -> Answer[SdmxStructure]:
    """The SDMX-ML structure message at ``url``, parsed, with the time it arrived.

    Sent through the client's one request path, its pace, retries and ``classify``; its
    ``retrieved_at`` is a cache hit's stored time, of which none occurs, since nothing stores
    an answer in SDMX-ML, else the time the answer arrived, read before the parse.
    """
    response = await client.request("GET", url, params=params or None)
    stored_at = response.extensions.get("xippios_cache_stored_at")
    arrived = time.time() if stored_at is None else stored_at
    payload = read_structure(response.content, endpoint=endpoint)
    return Answer(payload, datetime.fromtimestamp(arrived, UTC))


async def dataflow_query(
    agency_id: str,
    resource_id: str,
    *,
    version: str | None = None,
    references: str | None = None,
    detail: str | None = None,
    base_url: str = BASE_URL,
) -> Answer[SdmxStructure]:
    """Call ``dataflowQuery``: a dataflow in SDMX-ML, with the structures it references.

    With ``references="descendants"`` it holds a dataset's data structure and concept scheme.
    The two operations that answer one of them alone, ``dataStructureQuery`` and
    ``conceptSchemeQuery``, have no wrapper, since each repeats what stands here
    (``docs/upstream/OBSERVED.md``, "A data structure query repeats the dataflow's data
    structure" and "A concept scheme query repeats the dataflow's concept scheme").

    Args:
        agency_id: ``agencyID``, e.g. ``"ESTAT"``.
        resource_id: ``resourceID``, the dataflow's id, e.g. ``"APRO_MK_COLA"``, or the
            guide's wildcard ``"all"``.
        version: ``version``, ``"1.0"`` for each of Eurostat's dataflows; ``None`` leaves
            the segment out.
        references: ``references``, e.g. ``"descendants"`` for the data structure, its
            codelists and concept schemes, or ``"children"`` for the data structure
            alone; ``None`` leaves it out (upstream: ``none``).
        detail: ``detail``, e.g. ``"referencepartial"`` for the codelists cut to the
            codes the dataflow uses; ``None`` leaves it out (upstream: ``full``).
        base_url: The base that serves the dataflow: ``_client.BASE_URL``, the default,
            or ``_client.COMEXT_BASE_URL`` for a ``DS-`` dataset.

    Returns:
        Core's ``Answer``: the parsed ``SdmxStructure`` as ``payload``, and
        ``retrieved_at``, timezone-aware UTC, the time the answer arrived.

    Raises:
        NotFoundError: Eurostat says that the base has no such dataflow (HTTP 404 with a
            SOAP fault, recorded for an unknown dataset).
        XippiosError: The taxonomy error for another refusal.
        ValidationError: The answer is no SDMX-ML structure message, or declares a
            document type, which ``_sdmx_ml.read_structure`` refuses.
    """
    params: dict[str, str] = {}
    if references is not None:
        params["references"] = references
    if detail is not None:
        params["detail"] = detail
    path = dataflow_path(agency_id, resource_id, version)
    return await _structure(f"{base_url}/{path}", params, DATAFLOW_ENDPOINT)


async def dataflow_query_json(
    agency_id: str,
    resource_id: str,
    *,
    version: str | None = None,
    lang: str | None = None,
    base_url: str | None = None,
) -> Answer[DataflowCollection]:
    """Call ``dataflowQuery`` with ``format=JSON``: a list of dataflows in JSON-stat.

    Args:
        agency_id: ``agencyID``, the maintaining agency, e.g. ``"ESTAT"``.
        resource_id: ``resourceID``, a dataflow's id, e.g. ``"DS-045409"``, or the guide's
            keyword ``"all"`` for every dataflow of the agency on the base.
        version: ``version``, e.g. ``"1.0"``; ``None`` leaves the segment out.
        lang: ``lang``, the labels' language, e.g. ``"en"``; ``None`` leaves it out
            (upstream: ``en``).
        base_url: The base to ask, ``_client.BASE_URL`` or ``_client.COMEXT_BASE_URL``;
            ``None`` asks the Comext base for a DS- id and the main base for any other
            (``_client.url_for``).

    Returns:
        Core's ``Answer``: the parsed ``DataflowCollection`` as ``payload``, and
        ``retrieved_at``, timezone-aware UTC, on a cache hit the time the entry was
        stored, else the time the answer arrived.

    Raises:
        NotFoundError: Eurostat answers HTTP 404, as it does for a dataflow that the base
            does not serve; the form of that refusal in JSON is not recorded.
        XippiosError: The taxonomy error for another refusal.
        ValidationError: The answer is not a list of dataflows.
    """
    params: dict[str, str] = {"format": "JSON"}
    if lang is not None:
        params["lang"] = lang
    path = dataflow_path(agency_id, resource_id, version)
    return await client.get_answer(
        url_for(resource_id, f"/{path}") if base_url is None else f"{base_url}/{path}",
        params=params,
        parse=DataflowCollection,
        endpoint=DATAFLOW_ENDPOINT,
    )


def content_constraint_path(agency_id: str, resource_id: str, version: str | None = None) -> str:
    """The path of a content constraint, e.g. ``"sdmx/2.1/contentconstraint/ESTAT/DS-059358"``.

    With a version, its segment follows, e.g.
    ``"sdmx/2.1/contentconstraint/ESTAT/DS-059358/1.0"``. An empty id or version, and one that
    is a dot segment, is a caller's to refuse.
    """
    return _structure_path("contentconstraint", agency_id, resource_id, version)


async def content_constraint_query(
    agency_id: str,
    resource_id: str,
    *,
    version: str | None = None,
    base_url: str = BASE_URL,
) -> Answer[SdmxStructure]:
    """Call ``contentConstraintQuery``: a dataset's content constraint in SDMX-ML.

    Args:
        agency_id: ``agencyID``, e.g. ``"ESTAT"``.
        resource_id: ``resourceID``, the constraint's id, the dataset's, e.g.
            ``"DS-059358"``.
        version: ``version``, ``"1.0"`` for each of Eurostat's constraints; ``None``
            leaves the segment out.
        base_url: The base that serves the constraint: ``_client.BASE_URL``, the default,
            or ``_client.COMEXT_BASE_URL`` for a ``DS-`` dataset.

    Returns:
        Core's ``Answer``: the parsed ``SdmxStructure``, its ``constraints`` holding the
        constraint, as ``payload``, and ``retrieved_at``, the time the answer arrived.

    Raises:
        XippiosError: The taxonomy error for a refusal.
        ValidationError: The answer is no SDMX-ML structure message, or declares a
            document type.
    """
    path = content_constraint_path(agency_id, resource_id, version)
    return await _structure(f"{base_url}/{path}", {}, CONTENT_CONSTRAINT_ENDPOINT)


def category_scheme_path(agency_id: str, resource_id: str, version: str | None = None) -> str:
    """The path of a category scheme, e.g. ``"sdmx/2.1/categoryscheme/ESTAT/all"``.

    With a version, its segment follows. The guide's wildcard ``all`` as ``resource_id`` names
    every scheme of the agency. An empty id or version, and one that is a dot segment, is a
    caller's to refuse.
    """
    return _structure_path("categoryscheme", agency_id, resource_id, version)


async def category_scheme_query(
    agency_id: str,
    resource_id: str,
    *,
    version: str | None = None,
    references: str | None = None,
    detail: str | None = None,
    base_url: str = BASE_URL,
) -> Answer[SdmxStructure]:
    """Call ``categorySchemeQuery``: category schemes in SDMX-ML, each with its categories.

    Args:
        agency_id: ``agencyID``, e.g. ``"ESTAT"``.
        resource_id: ``resourceID``, the guide's wildcard ``"all"`` for every scheme of the
            agency, or a scheme's id, e.g. ``"agric"``.
        version: ``version``, ``"1.0"`` for each of Eurostat's schemes; ``None`` leaves the
            segment out.
        references: ``references``, e.g. ``"none"``; ``None`` leaves it out (upstream:
            ``none``).
        detail: ``detail``, e.g. ``"allstubs"`` for the schemes without their categories;
            ``None`` leaves it out (upstream: ``full``).
        base_url: The base to ask, ``_client.BASE_URL``, the default, or
            ``_client.COMEXT_BASE_URL``.

    Returns:
        Core's ``Answer``: the parsed ``SdmxStructure``, its ``category_schemes`` holding the
        schemes, as ``payload``, and ``retrieved_at``, the time the answer arrived.

    Raises:
        XippiosError: The taxonomy error for a refusal.
        ValidationError: The answer is no SDMX-ML structure message, or declares a
            document type.
    """
    params: dict[str, str] = {}
    if references is not None:
        params["references"] = references
    if detail is not None:
        params["detail"] = detail
    path = category_scheme_path(agency_id, resource_id, version)
    return await _structure(f"{base_url}/{path}", params, CATEGORY_SCHEME_ENDPOINT)


def categorisation_path(agency_id: str, resource_id: str, version: str | None = None) -> str:
    """The path of a categorisation, e.g. ``"sdmx/2.1/categorisation/ESTAT/all"``.

    With a version, its segment follows. The guide's wildcard ``all`` as ``resource_id`` names
    every categorisation of the agency. An empty id or version, and one that is a dot segment,
    is a caller's to refuse.
    """
    return _structure_path("categorisation", agency_id, resource_id, version)


async def categorisation_query(
    agency_id: str,
    resource_id: str,
    *,
    version: str | None = None,
    base_url: str = BASE_URL,
) -> Answer[SdmxStructure]:
    """Call ``categorisationQuery``: categorisations in SDMX-ML, datasets placed in categories.

    Args:
        agency_id: ``agencyID``, e.g. ``"ESTAT"``.
        resource_id: ``resourceID``, the guide's wildcard ``"all"`` for every categorisation
            of the agency, an answer of about 24 MB, or a categorisation's id.
        version: ``version``, ``"1.0"`` for each of Eurostat's categorisations; ``None``
            leaves the segment out.
        base_url: The base to ask, ``_client.BASE_URL``, the default, or
            ``_client.COMEXT_BASE_URL``.

    Returns:
        Core's ``Answer``: the parsed ``SdmxStructure``, its ``categorisations`` holding the
        places, as ``payload``, and ``retrieved_at``, the time the answer arrived.

    Raises:
        XippiosError: The taxonomy error for a refusal.
        ValidationError: The answer is no SDMX-ML structure message, or declares a
            document type.
    """
    path = categorisation_path(agency_id, resource_id, version)
    return await _structure(f"{base_url}/{path}", {}, CATEGORISATION_ENDPOINT)


def data_path(flow_ref: str, key: str = "", provider_ref: str | None = None) -> str:
    """The path of a data query under either base URL, its key segment as upstream takes it.

    E.g. ``"sdmx/2.1/data/apro_mk_cola/A...THS_T.AT"``: the key keeps its dots and plus
    signs, everything else in it percent-encoded; an empty key gives ``data/{flowRef}``
    without a key segment, e.g. ``"sdmx/2.1/data/ef_m_farmleg"``. A provider follows the
    key as a segment of its own, its commas and plus signs kept, e.g.
    ``"sdmx/2.1/data/apro_mk_cola/A...THS_T.AT/ESTAT"``. A key that is a dot segment
    (``"."``, ``".."``), and a provider after an empty key or one that is empty or a dot
    segment, is a caller's to refuse: a URL resolves it away or reads another path.
    """
    path = f"sdmx/2.1/data/{quote(flow_ref, safe='')}"
    if key:
        path = f"{path}/{quote(key, safe='.+')}"
    return path if provider_ref is None else f"{path}/{quote(provider_ref, safe=',+')}"


async def data_query(
    flow_ref: str,
    dest: str | os.PathLike[str],
    *,
    key: str = "",
    provider_ref: str | None = None,
    start_period: str | None = None,
    end_period: str | None = None,
    first_n_observations: int | None = None,
    last_n_observations: int | None = None,
    detail: str | None = None,
    return_data: str | None = None,
    lang: str | None = None,
    label: str | None = None,
    format: str | None = None,
    compressed: bool = False,
) -> Downloaded:
    """Call ``dataQuery``: stream a dataset, or a slice of it, in the form asked to ``dest``.

    Args:
        flow_ref: ``flowRef`` (the guide's ``resourceID``), the dataset's code, e.g.
            ``"apro_mk_cola"``, or a Comext or Prodcom code, requested on the Comext
            base, e.g. ``"DS-059358"``.
        dest: The file to write, in a directory that exists, e.g.
            ``tmp_path / "apro_mk_cola.csv.gz"``.
        key: ``key``, the dimension values in structure order, dot-separated, ``+``
            between codes, e.g. ``"A...THS_T.AT"``; ``""`` sends none, for every code of
            every dimension.
        provider_ref: ``providerRef``, the path's segment after the key, e.g.
            ``"ESTAT"``; ``None`` leaves it out.
        start_period: ``startPeriod``, e.g. ``"2022"``; ``None`` leaves it out.
        end_period: ``endPeriod``, e.g. ``"2023"``; ``None`` leaves it out.
        first_n_observations: ``firstNObservations``, e.g. ``1``; ``None`` leaves it out.
        last_n_observations: ``lastNObservations``, e.g. ``2``; ``None`` leaves it out.
        detail: ``detail``, e.g. ``"serieskeysonly"``; ``None`` leaves it out (upstream:
            ``full``).
        return_data: ``returnData``, e.g. ``"ALL"``; ``None`` leaves it out (upstream:
            ``DATA_ONLY``).
        lang: ``lang``, e.g. ``"fr"``; ``None`` leaves it out (upstream: ``en``).
        label: ``label``, e.g. ``"both"``; ``None`` leaves it out.
        format: ``format``, e.g. ``"SDMX-CSV"`` or ``"JSON"`` for JSON-stat; ``None``, the
            default, leaves it out (upstream: SDMX-ML 2.1 Generic).
        compressed: ``compressed=true`` when set, which asks for the answer as a gzip
            file; left out by default (upstream: uncompressed).

    Returns:
        The file written, with its size, content type, file name and when it was
        complete.

    Raises:
        InvalidRequestError: ``dest`` is a directory, or its directory does not exist;
            core's ``download`` refuses it before anything is sent.
        XippiosError: The taxonomy error for a refusal, an asynchronous answer among
            them and ``QueryTooLarge`` for an extraction too big (``_client.classify``);
            ``dest`` is left untouched.
    """
    sent = {
        "format": format,
        "startPeriod": start_period,
        "endPeriod": end_period,
        "firstNObservations": first_n_observations,
        "lastNObservations": last_n_observations,
        "detail": detail,
        "returnData": return_data,
        "lang": lang,
        "label": label,
        "compressed": "true" if compressed else None,
    }
    params = {name: value for name, value in sent.items() if value is not None}
    path = f"/{data_path(flow_ref, key, provider_ref)}"
    return await client.download(url_for(flow_ref, path), dest, params=params)
