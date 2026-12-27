"""The packaged reference lists, read from ``reference/`` without a call (conventions §3).

``/refresh-reference-data`` writes them; ``PackagedList.load(PACKAGE, name)`` reads one.

The table of contents, its folders, eighteen codelists with English labels, the Comext
base's list of its dataflows and the navigation tree's categories and categorisations ship
inside the package under ``reference/`` so that ``list_datasets``, ``list_folders``,
``list_dataflows``, ``list_categories``, ``list_categorisations``, and ``list_codes`` for these
codelists, need no request, with an index of their release identifiers beside them;
``scripts/refresh_reference.py`` writes the twenty-four JSON files, never by hand (sdk-core
ADR-0041). The twenty-three lists are packaged-list files that ``PackagedList.load`` reads
(``{"param", "endpoint", "fetched", "records"}`` and an optional ``note``); the index is plain
JSON:

- ``toc.json``: every leaf of the Catalogue API's table of contents
  (``catalogue/toc/xml``), datasets and tables, as ``models.Dataset`` records; ``param``
  ``datasetCode``, what a leaf's code feeds.
- ``folders.json``: every folder of the same table of contents, from the same answer, as
  ``models.Folder`` records; ``param`` ``folder``, the field of a leaf that holds a folder's
  code (https://github.com/xippios/sdk-eurostat/issues/154).
- ``<codelist>.json``, the codelist's id lower-cased (``geo.json``,
  ``cxt_prodcom2_sold.json``): the codes of one SDMX codelist as ``models.Code`` records;
  ``param`` the dimension code the Statistics API takes, ``CODELISTS``'s (``geo``,
  ``product``). The twelve codelists of the main base keep the path they were fetched
  from as ``endpoint`` (``sdmx/2.1/codelist/ESTAT/GEO``); the six of the Comext base
  the full URL (``https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/``
  ``codelist/ESTAT/CXT_PRODCOM2_SOLD``), since the path alone would name the main base's
  operation (conventions §4, sdk-core ADR-0041 decision 1, as
  https://github.com/xippios/sdk-eurostat/pull/13 decided).
- ``comext_dataflows.json``: every dataflow of the Comext base, its DS- datasets of trade
  and production, which its table of contents does not list, as ``models.Dataflow``
  records, as Eurostat sent them in JSON (``dataflowQuery`` for ``all`` with
  ``format=JSON``); ``param`` ``datasetCode``, what a dataflow's id feeds, and
  ``endpoint`` the full URL on the Comext base
  (``https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/dataflow/ESTAT/all``),
  as for its codelists. ``dataflows()`` reads each as a ``models.ComextDataflow``, under
  the dataflow's own names.
- ``categories.json``: every category scheme of the SDMX 2.1 API's navigation tree and each of
  its categories (``categorySchemeQuery`` for ``all``), as ``models.SchemeCategory`` records;
  ``param`` ``category``, the field of a categorisation that names a category
  (https://github.com/xippios/sdk-eurostat/issues/168).
- ``categorisations.json``: every categorisation of the same API, a dataset, a table, an
  extraction or a link in one category (``categorisationQuery`` for ``all``), as
  ``models.Categorisation`` records; ``param`` ``categorisation``, the user guide's word for
  one. In both a member that Eurostat gives a row no value for is left out of its record.
- ``lists.json``: not a packaged list but the package's derived index, plain JSON read
  with ``load_json`` (``ListIndex``): the latest ``fetched`` among the packaged lists
  and one ``ListInfo`` record per packaged list, with the release identifiers upstream
  gives each, which a packaged-list file has no key for (sdk-core ADR-0041, decision 5;
  https://github.com/xippios/sdk-core/issues/81): the TOC's ``creationDate``, for its
  folders too, a codelist's ``version`` and ``LAST_UPDATED``, the list of dataflows'
  ``updated``, and the ``Prepared`` of the categories' and the categorisations' answers. It is
  derived from the twenty-two answers the packaged lists come from and names
  no upstream operation. The list tasks read their ``vintage`` and ``published_at`` from it,
  and ``list_codes`` the codelists that the package carries.

No enum is generated from them (too large for one,
https://github.com/xippios/sdk-eurostat/pull/6), so the package holds no ``enums.py``.
``reference/README.md`` carries the provenance of every file.
"""

import functools
from collections.abc import Mapping
from typing import NamedTuple

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from xippios.core import PackagedList, UpstreamModel, load_json, parse

from xippios.eurostat._client import BASE_URL, COMEXT_BASE_URL, SOURCE
from xippios.eurostat.models import (
    Categorisation,
    Code,
    ComextDataflow,
    Dataflow,
    Dataset,
    Folder,
    SchemeCategory,
)

__all__ = [
    "AGENCY",
    "CATEGORIES",
    "CATEGORISATIONS",
    "CODELISTS",
    "COMEXT_DATAFLOWS",
    "FOLDERS",
    "INDEX",
    "PACKAGE",
    "PACKAGED_LISTS",
    "PRODCOM_INDICATORS",
    "PRODCOM_SOLD",
    "PRODCOM_TOTAL",
    "TOC",
    "TRADE_COUNTRIES",
    "TRADE_FLOWS",
    "TRADE_PRODUCTS",
    "CodelistOrigin",
    "ListIndex",
    "ListInfo",
    "categories",
    "categorisations",
    "codes",
    "dataflows",
    "datasets",
    "folders",
    "index",
    "list_info",
    "packaged",
]

PACKAGE = "xippios.eurostat"

AGENCY = "ESTAT"
"""The agency that maintains the packaged codelists."""


class CodelistOrigin(NamedTuple):
    """Where a packaged codelist is fetched and which dimension it feeds.

    Attributes:
        base_url: The base that serves it: ``_client.BASE_URL``, or
            ``_client.COMEXT_BASE_URL`` for a codelist of the Comext and Prodcom
            datasets, e.g. ``"https://ec.europa.eu/eurostat/api/comext/dissemination"``.
        param: The dimension code the Statistics API takes for its codes, the packaged
            file's ``param``, e.g. ``"geo"`` or ``"product"``. A codelist that feeds two
            dimensions names the first in the data structure's order: CXT_FREE_ISO's
            ``param`` is ``"reporter"``, and the trade datasets name it for ``partner``
            too (``TRADE_COUNTRIES``).
    """

    base_url: str
    param: str


PRODCOM_SOLD = "CXT_PRODCOM2_SOLD"
"""The products of DS-059358 (Prodcom, sold production, exports and imports): its
``product`` dimension's codelist (the data structure DS-059358 2.7)."""

PRODCOM_TOTAL = "CXT_PRODCOM2_TOTAL"
"""The products of DS-059359 (Prodcom, total production): its ``product`` dimension's
codelist (the data structure DS-059359 2.7)."""

PRODCOM_INDICATORS = "CXT_INDICATORS"
"""The indicators of DS-059358 and DS-059359: their ``indicators`` dimension's codelist,
which Comext's trade datasets share."""

TRADE_PRODUCTS = "CXT_NC"
"""The products of Comext's trade datasets DS-045409 (EU trade since 1988 by HS2-4-6 and
CN8) and DS-059341 (International trade of EU and non-EU countries since 2002 by
HS2-4-6): their ``product`` dimension's codelist, the Combined Nomenclature's eight-digit
codes with the HS chapters, headings and subheadings above them (the data structures
DS-045409 6.6 and DS-059341 3.7; ``docs/upstream/OBSERVED.md``, "The Comext base's datasets
take these codelists")."""

TRADE_COUNTRIES = "CXT_FREE_ISO"
"""The reporters and partners of Comext's trade datasets DS-045409 and DS-059341: the
codelist of their ``reporter`` and ``partner`` dimensions, countries and aggregates
(``EU27_2020_EXTRA``); the Prodcom datasets' ``reporter`` takes its codes too
(https://github.com/xippios/sdk-eurostat/pull/14)."""

TRADE_FLOWS = "CXT_EU_FLUX"
"""The flows of Comext's trade datasets DS-045409 and DS-059341: their ``flow``
dimension's codelist."""

CODELISTS: Mapping[str, CodelistOrigin] = {
    "FREQ": CodelistOrigin(BASE_URL, "freq"),
    "GEO": CodelistOrigin(BASE_URL, "geo"),
    "UNIT": CodelistOrigin(BASE_URL, "unit"),
    "CROPS": CodelistOrigin(BASE_URL, "crops"),
    "STRUCPRO": CodelistOrigin(BASE_URL, "strucpro"),
    "MILKITEM": CodelistOrigin(BASE_URL, "milkitem"),
    "DAIRYPROD": CodelistOrigin(BASE_URL, "dairyprod"),
    "STATINFO": CodelistOrigin(BASE_URL, "statinfo"),
    "LEG_FORM": CodelistOrigin(BASE_URL, "leg_form"),
    "FARMTYPE": CodelistOrigin(BASE_URL, "farmtype"),
    "SO_EUR": CodelistOrigin(BASE_URL, "so_eur"),
    "UAAREA": CodelistOrigin(BASE_URL, "uaarea"),
    PRODCOM_SOLD: CodelistOrigin(COMEXT_BASE_URL, "product"),
    PRODCOM_TOTAL: CodelistOrigin(COMEXT_BASE_URL, "product"),
    PRODCOM_INDICATORS: CodelistOrigin(COMEXT_BASE_URL, "indicators"),
    TRADE_PRODUCTS: CodelistOrigin(COMEXT_BASE_URL, "product"),
    TRADE_COUNTRIES: CodelistOrigin(COMEXT_BASE_URL, "reporter"),
    TRADE_FLOWS: CodelistOrigin(COMEXT_BASE_URL, "flow"),
}
"""The packaged codelists, by upstream's id, each with its base and its dimension.

Twelve on the main base, the codelists the dimensions of apro_cpnh1, apro_mk_cola and
ef_m_farmleg name in their data structures (decision D2 of
https://github.com/xippios/sdk-eurostat/pull/6), each feeding the dimension whose code is
its id lower-cased; six on the Comext base, the codelists the Prodcom datasets DS-059358
and DS-059359 name for ``product`` and ``indicators`` and the codelists the trade
datasets DS-045409 and DS-059341 name for ``product``, ``reporter`` and ``partner``, and
``flow`` (https://github.com/xippios/sdk-eurostat/pull/13 and
https://github.com/xippios/sdk-eurostat/pull/14). The packaged file of each is its id
lower-cased."""

TOC = "toc"
"""The packaged table of contents, ``reference/toc.json``."""

COMEXT_DATAFLOWS = "comext_dataflows"
"""The packaged list of the Comext base's dataflows, ``reference/comext_dataflows.json``: its
DS- datasets, which its table of contents does not list."""

FOLDERS = "folders"
"""The packaged folders of the table of contents, ``reference/folders.json``."""

CATEGORIES = "categories"
"""The packaged category schemes with their categories, ``reference/categories.json``."""

CATEGORISATIONS = "categorisations"
"""The packaged categorisations, ``reference/categorisations.json``, each in a category that
``CATEGORIES`` names."""

INDEX = "lists"
"""The index of the packaged lists, ``reference/lists.json``; not a packaged list."""

PACKAGED_LISTS: tuple[str, ...] = (
    TOC,
    *(codelist.lower() for codelist in CODELISTS),
    COMEXT_DATAFLOWS,
    FOLDERS,
    CATEGORIES,
    CATEGORISATIONS,
)
"""The packaged-list files under ``reference/``, without ``.json``, the categories and the
categorisations the last added; ``lists.json``, the index, is not one."""


class ListInfo(UpstreamModel):
    """One packaged list's record in ``reference/lists.json``.

    The package's own record, not an upstream object: ``name``, ``kind`` and ``count``
    are the package's; the other fields hold upstream's identifiers under upstream's
    names, as printed.

    Attributes:
        name: The packaged file, without ``.json``, e.g. ``"geo"``,
            ``"cxt_prodcom2_sold"``, ``"toc"``, ``"folders"``, ``"comext_dataflows"`` or
            ``"categories"``.
        kind: ``"toc"``, ``"folder"``, ``"codelist"``, ``"dataflow"``, the list of
            dataflows, ``"category"`` or ``"categorisation"``.
        id: The codelist's id, e.g. ``"GEO"`` (``extension.id``); ``None`` for another list.
        label: The codelist's name, e.g. ``"Geopolitical entity (reporting)"``;
            ``None`` for another list.
        version: The codelist's version, e.g. ``"28.0"`` (``extension.version``);
            ``None`` for another list.
        last_updated: The codelist's ``LAST_UPDATED`` annotation as printed, e.g.
            ``"2026-03-25T23:00:00+0100"``; ``None`` for another list.
        creation_date: The TOC's ``creationDate`` as printed, e.g. ``"20261027T1000"``, the
            leaves' and the folders' alike; ``None`` for another list.
        updated: The list of dataflows' ``updated`` as printed, e.g.
            ``"2026-12-03T00:19:33+0100"``; ``None`` for another list.
        prepared: When Eurostat prepared the answer that the categories or the
            categorisations come from, as printed, e.g. ``"2026-12-27T11:15:59.147+01:00"``
            (``Prepared``); ``None`` for another list.
        count: The records the packaged file holds, e.g. ``4292``.
    """

    name: str
    kind: str
    id: str | None = None
    label: str | None = None
    version: str | None = None
    last_updated: str | None = Field(default=None, validation_alias="LAST_UPDATED")
    creation_date: str | None = Field(default=None, validation_alias="creationDate")
    updated: str | None = None
    prepared: str | None = Field(default=None, validation_alias="Prepared")
    count: int


class ListIndex(BaseModel):
    """``reference/lists.json``: the package's derived index of its packaged lists.

    Plain JSON with keys of its own, not a packaged list: it is derived from the answers
    the packaged lists come from and names no upstream operation.

    Attributes:
        fetched: The latest ``fetched`` among the packaged lists, timezone-aware UTC,
            e.g. 2026-10-27 19:55:36 UTC: when the last answer of the refresh runs that
            wrote them arrived, a run with ``--only`` refreshing some of them.
        lists: One record per packaged list, the TOC first.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    fetched: AwareDatetime
    lists: list[ListInfo]


@functools.cache
def index() -> ListIndex:
    """``reference/lists.json``, read once per process with ``load_json``.

    Raises:
        ValidationError: The file is not the index ``ListIndex`` describes.
    """
    return parse(
        ListIndex, load_json(PACKAGE, f"{INDEX}.json"), source=SOURCE, endpoint=f"{INDEX}.json"
    )


@functools.cache
def packaged(name: str) -> PackagedList:
    """The packaged list ``reference/<name>.json``, read once per process.

    Raises:
        FileNotFoundError: The package ships no such file.
        ValidationError: The file is not a packaged list.
    """
    return PackagedList.load(PACKAGE, name)


@functools.cache
def list_info() -> dict[str, ListInfo]:
    """``reference/lists.json``'s records by ``name``, read once per process."""
    return {info.name: info for info in index().lists}


@functools.cache
def _datasets() -> tuple[Dataset, ...]:
    return tuple(packaged(TOC).parse(Dataset, source=SOURCE))


def datasets() -> list[Dataset]:
    """The packaged table of contents' leaves, in the tree's order; a new list each call."""
    return list(_datasets())


@functools.cache
def _folders() -> tuple[Folder, ...]:
    return tuple(packaged(FOLDERS).parse(Folder, source=SOURCE))


def folders() -> list[Folder]:
    """The packaged table of contents' folders, in the tree's order; a new list each call."""
    return list(_folders())


@functools.cache
def _dataflows() -> tuple[ComextDataflow, ...]:
    flows = packaged(COMEXT_DATAFLOWS).parse(Dataflow, source=SOURCE)
    return tuple(flow.record() for flow in flows)


def dataflows() -> list[ComextDataflow]:
    """The Comext base's packaged dataflows, its DS- datasets, in its list's order.

    Each under its dataflow's own names (``models.Dataflow.record``); a new list each call.
    """
    return list(_dataflows())


@functools.cache
def _categories() -> tuple[SchemeCategory, ...]:
    return tuple(packaged(CATEGORIES).parse(SchemeCategory, source=SOURCE))


def categories() -> list[SchemeCategory]:
    """The packaged category schemes, each followed by its categories, in Eurostat's order.

    A new list each call.
    """
    return list(_categories())


@functools.cache
def _categorisations() -> tuple[Categorisation, ...]:
    return tuple(packaged(CATEGORISATIONS).parse(Categorisation, source=SOURCE))


def categorisations() -> list[Categorisation]:
    """The packaged categorisations, in Eurostat's order; a new list each call."""
    return list(_categorisations())


@functools.cache
def _codes(name: str) -> tuple[Code, ...]:
    return tuple(packaged(name).parse(Code, source=SOURCE))


def codes(name: str) -> list[Code]:
    """The codes of the packaged codelist ``name`` (``"geo"``), in upstream's order.

    A new list each call.

    Raises:
        FileNotFoundError: The package ships no such codelist.
    """
    return list(_codes(name))
