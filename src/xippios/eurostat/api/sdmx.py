"""The SDMX 2.1 API's operations: ``codeListQuery`` (one codelist) and ``dataQuery`` (data).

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

``GET sdmx/2.1/data/{flowRef}/{key}``: the resources ``data/{flowRef}`` and
``data/{flowRef}/{key}``, method ``GET`` with the id ``dataQuery`` on both, whose query
takes ``firstNObservations``, ``lastNObservations``, ``detail``, ``format``, ``lang``,
``compressed``, ``label`` and ``returnData``. The request's grammar is
``docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/data-query.md``:
``data/{resourceID}/{key}?{format}&{startPeriod}&{endPeriod}&{firstNObservations}&``
``{lastNObservations}&{detail}&{compressed}&{returnData}``, where

- the key "defines values of the dimensions in the order of structure", "a dot ('.')
  separated list of dimension filtered values": a dimension left empty is not filtered,
  and "Explicit listing of values for a dimension is done using the plus '+' character"
  (``A.CP_MEUR.B1GQ.BE+LU``); without a key, ``data/{flowRef}``, no dimension is
  filtered, and the whole dataset is answered (``docs/upstream/OBSERVED.md``, "A data
  query without a key answered a whole dataset at once");
- ``startPeriod`` and ``endPeriod`` filter on time (the guide's; the WADL lists
  neither), and ``lastNObservations`` is "The maximum number of observations to be
  returned for each of the matching series, counting back from the most recent
  observation";
- ``format`` ``SDMX-CSV`` is "SDMX-CSV 1.0 flat format", sent always, since the package
  reads no SDMX-ML (https://github.com/xippios/sdk-eurostat/pull/7);
- ``compressed`` gives "responses in .gz compressed format": a gzip file under the
  plain answer's ``Content-Type``, ``application/vnd.sdmx.data+csv;version=1.0.0``,
  that decompresses to the plain answer byte for byte (``tests/fixtures/data_query/``;
  ``docs/upstream/OBSERVED.md``, "A data query answers SDMX-CSV under one media type,
  compressed or not").

The answer is a file, streamed to disk with core's ``download`` and never held in
memory (sdk-core ADR-0040); ``parse.sdmx_csv`` reads it. A large request is answered
asynchronously or refused with HTTP 413 (``asynchronous-api.md``), which
``_client.classify`` maps.
"""

import os
from urllib.parse import quote

from xippios.core import Downloaded
from xippios.core.client import Answer

from xippios.eurostat._client import BASE_URL, client, url_for
from xippios.eurostat.models import Codelist

__all__ = [
    "CODELIST_ENDPOINT",
    "DATA_ENDPOINT",
    "DATA_FORMAT",
    "code_list_query",
    "codelist_path",
    "data_path",
    "data_query",
]

CODELIST_ENDPOINT = "codeListQuery"
"""The codelist operation's name, the WADL's method id."""

DATA_ENDPOINT = "dataQuery"
"""The data operation's name, the WADL's method id."""

DATA_FORMAT = "SDMX-CSV"
"""The ``format`` ``data_query`` sends: "SDMX-CSV for SDMX-CSV 1.0 flat format"."""


def codelist_path(agency_id: str, resource_id: str, version: str | None = None) -> str:
    """The path of one codelist under either base URL, e.g. ``"sdmx/2.1/codelist/ESTAT/GEO"``.

    A packaged codelist's ``endpoint``; with a version, its segment follows, e.g.
    ``"sdmx/2.1/codelist/ESTAT/GEO/29.0"``. An empty id or version, and one that is a dot
    segment (``"."``, ``".."``), is a caller's to refuse: the path would be another one's.
    """
    path = f"sdmx/2.1/codelist/{quote(agency_id, safe='')}/{quote(resource_id, safe='')}"
    return path if version is None else f"{path}/{quote(version, safe='')}"


async def code_list_query(
    agency_id: str,
    resource_id: str,
    *,
    version: str | None = None,
    lang: str | None = None,
    base_url: str = BASE_URL,
) -> Answer[Codelist]:
    """Call ``codeListQuery``: one version of one codelist as JSON-stat, the latest by default.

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
        NotFoundError: Eurostat says that the base has no such codelist (HTTP 404 with a
            fault), and by assumption that it has none in this version, an answer that is
            not recorded.
        XippiosError: The taxonomy error for another refusal.
        ValidationError: The answer is not a JSON-stat dimension.
    """
    params: dict[str, str] = {"format": "JSON"}
    if lang is not None:
        params["lang"] = lang
    return await client.get_answer(
        f"{base_url}/{codelist_path(agency_id, resource_id, version)}",
        params=params,
        parse=Codelist,
        endpoint=CODELIST_ENDPOINT,
    )


def data_path(flow_ref: str, key: str = "") -> str:
    """The path of a data query under either base URL, its key segment as upstream takes it.

    E.g. ``"sdmx/2.1/data/apro_mk_cola/A...THS_T.AT"``: the key keeps its dots and plus
    signs, everything else in it percent-encoded; an empty key gives ``data/{flowRef}``
    without a key segment, e.g. ``"sdmx/2.1/data/ef_m_farmleg"``. A key that is a dot
    segment (``"."``, ``".."``) is a caller's to refuse: a URL resolves it away.
    """
    path = f"sdmx/2.1/data/{quote(flow_ref, safe='')}"
    return f"{path}/{quote(key, safe='.+')}" if key else path


async def data_query(
    flow_ref: str,
    dest: str | os.PathLike[str],
    *,
    key: str = "",
    start_period: str | None = None,
    end_period: str | None = None,
    last_n_observations: int | None = None,
    compressed: bool = False,
) -> Downloaded:
    """Call ``dataQuery``: stream a dataset, or a slice of it, as SDMX-CSV to ``dest``.

    Args:
        flow_ref: ``flowRef`` (the guide's ``resourceID``), the dataset's code, e.g.
            ``"apro_mk_cola"``, or a Comext or Prodcom code, requested on the Comext
            base, e.g. ``"DS-059358"``.
        dest: The file to write, in a directory that exists, e.g.
            ``tmp_path / "apro_mk_cola.csv.gz"``.
        key: ``key``, the dimension values in structure order, dot-separated, ``+``
            between codes, e.g. ``"A...THS_T.AT"``; ``""`` sends none, for every code of
            every dimension.
        start_period: ``startPeriod``, e.g. ``"2022"``; ``None`` leaves it out.
        end_period: ``endPeriod``, e.g. ``"2023"``; ``None`` leaves it out.
        last_n_observations: ``lastNObservations``, e.g. ``2``; ``None`` leaves it out.
        compressed: ``compressed=true`` when set, for the answer as a gzip file; left
            out otherwise (upstream: uncompressed).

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
    params: dict[str, str | int] = {"format": DATA_FORMAT}
    if start_period is not None:
        params["startPeriod"] = start_period
    if end_period is not None:
        params["endPeriod"] = end_period
    if last_n_observations is not None:
        params["lastNObservations"] = last_n_observations
    if compressed:
        params["compressed"] = "true"
    return await client.download(
        url_for(flow_ref, f"/{data_path(flow_ref, key)}"), dest, params=params
    )
