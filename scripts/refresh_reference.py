"""Refresh the packaged reference data from upstream (``/refresh-reference-data``).

The script declares Eurostat's twenty-three packaged lists in one ``Lists`` and hands it to
core's ``run`` (sdk-core ADR-0062), which fetches every list through the declared fetch,
then writes each to ``reference/<name>.json`` with ``PackagedList.write`` and the
provenance rows of ``reference/README.md``, and no ``enums.py``, since no list declares an
enum: Eurostat's lists are tables, each too large for one
(https://github.com/xippios/sdk-eurostat/pull/6). The frame sends each request once
through the package's client, ``RetryPolicy(max_attempts=1)`` for the run, so a 5xx or a
429 spends no second request of upstream's fair use; it fetches every list before it
writes the first file, so a run that fails writes nothing and is run again, and it prints
the requests it sent, a failed run's too, and the quota left, which Eurostat reports in no
header. Each list is one request but the folders, which come with the table of contents, so
a run sends twenty-two at most, and the script holds that number itself: ``MOST_REQUESTS``,
decided in https://github.com/xippios/sdk-eurostat/issues/168, through the client's
``before_request`` hook (``capped``), which refuses a request past it before it is sent, so
that the run stops and writes nothing. ``--only <list> [<list> ...]`` fetches the lists named
by their files (``statinfo``, ``cxt_prodcom2_sold``, ``toc``) alone and keeps every other
list's file and row; ``toc`` and ``folders`` are refreshed together, whichever is named, from
one request, and ``categories`` and ``categorisations`` together, from two
(``with_its_pair``). ``--render-only`` writes the rows from the packaged files without a
request.

The lists (conventions §3, sdk-core ADR-0041):

- ``toc.json``: the Catalogue API's table of contents, downloaded whole to a temporary
  file through ``api.catalogue.get_toc_xml`` (core's ``download``, which streams the body
  to disk), then read from that file a megabyte at a time with the standard library's
  ``xml.etree.ElementTree`` pull parser (``TocParser``), each element cleared once read:
  every ``leaf``, datasets and tables alike, with its code, type, English title, the
  English titles of the folders above it joined with ``" > "`` (``path``), ``lastUpdate``
  and ``lastModified``, printed day first and read into dates, which ``toc.json`` holds as
  ISO dates (``Dataset``, ``dump_upstream``), ``dataStart``, ``dataEnd`` and ``values``
  as printed, its ``metadata`` in the ``html`` format, the link to the page that
  explains it, as ``metadata_html``, its ``shortDescription`` in English as printed, the
  code of the folder it stands in (``folder``) and its ``source``, the institution that
  Eurostat names for its data, in English as printed
  (https://github.com/xippios/sdk-eurostat/issues/169). The table of contents is parsed here alone
  (decision D1 of https://github.com/xippios/sdk-eurostat/pull/6; sdk-core ADR-0020 decision
  3); at run time the package parses a dataset's structure alone, in SDMX-ML (ADR-0001).
- ``folders.json``: every ``branch`` of the same table of contents, its folders, each with
  its code, its English title and the code of the folder above it (``parent``), read from
  the same file as the leaves, without a request of their own
  (https://github.com/xippios/sdk-eurostat/issues/154); its ``param`` is ``folder``, the
  field of a leaf that holds a folder's code.
- ``<codelist>.json``: one codelist each, the latest version in JSON-stat through
  ``api.sdmx.code_list_query`` with English labels (decisions D1 and D2 of
  https://github.com/xippios/sdk-eurostat/pull/6), its codes and labels in upstream's
  order, requested on the base ``params.CODELISTS`` names for it: twelve on the main
  base, six on the Comext base, the codelists of the Prodcom datasets' ``product`` and
  ``indicators`` and of the trade datasets' ``product``, ``reporter`` and ``partner``, and
  ``flow`` (https://github.com/xippios/sdk-eurostat/pull/13 and
  https://github.com/xippios/sdk-eurostat/pull/14). Its ``param`` is the dimension
  ``params.CODELISTS`` names (``geo``, ``product``), and its ``endpoint`` the path it was
  fetched from on the main base (``sdmx/2.1/codelist/ESTAT/GEO``) and the full URL on the
  Comext base (``codelist_endpoint``).
- ``comext_dataflows.json``: the Comext base's list of its dataflows, its DS- datasets of
  trade and production, which its table of contents does not list, in JSON through
  ``api.sdmx.dataflow_query_json`` for ``resourceID`` ``all`` with no language, English
  by upstream's default: each dataflow as Eurostat sent it, under its names
  (``models.Dataflow``, ``dump_upstream`` with the members it did not send dropped);
  ``param`` ``datasetCode``, as the TOC's, and ``endpoint`` the full URL on the Comext
  base (``DATAFLOWS_ENDPOINT``).
- ``categories.json``: the SDMX 2.1 API's category schemes, its navigation tree, in SDMX-ML
  through ``api.sdmx.category_scheme_query`` for ``resourceID`` ``all``: each scheme and each
  category below it (``models.SchemeCategory``) with its id, the ids above it, its English
  name, the tree it stands in and the page that explains it
  (https://github.com/xippios/sdk-eurostat/issues/168). Its ``param`` is ``category``, the
  field of a categorisation that names one.
- ``categorisations.json``: the same API's categorisations, what stands in each category,
  through ``api.sdmx.categorisation_query`` for ``all``: a dataset or a pre-defined table, an
  extraction or a link, told apart by its ``dissemination_object_type``
  (``models.Categorisation``). The answer is about 24 MB, which the package's reader holds in
  memory while it reads it (``_sdmx_ml``, ADR-0001).
  Both keep the members that Eurostat gives a row a value for, and no other (``_sent``).

Each fetch builds its finished ``PackagedList``, its ``fetched`` the time its answer
arrived, and keeps what upstream gives the list as its release for the index. The
declaration's ``after``, which the frame calls once the lists are written, writes beside
them:

- ``lists.json``: not a packaged list but a derived index, plain JSON with keys of its
  own (``params.ListIndex``): ``fetched``, the latest ``fetched`` among the packaged
  lists, and ``lists``, one record per packaged list with what upstream gives each as
  its release (the TOC's ``creationDate``, for its folders too, a codelist's ``version`` and
  ``LAST_UPDATED``, the list of dataflows' ``updated``, the categories' and the
  categorisations' ``Prepared``), since a packaged file holds its
  four keys and a ``note`` and nothing else (sdk-core ADR-0041, decision 5;
  https://github.com/xippios/sdk-core/issues/81).
  It names no upstream operation: it is derived from the twenty-two answers. After a run
  with ``--only`` the records of the lists it fetched are replaced and every other is
  kept as committed, and the index's ``fetched`` becomes the latest ``fetched`` among all
  the packaged lists, the previous index's or this run's, whichever is later.
- With ``--samples``, the parser tests' samples, cut from the same answers without a
  request of their own: each folder of the TOC that ``TOC_SAMPLES`` names, with the leaves
  it names and the folders above it, under ``tests/fixtures/files/toc/``, and the STATINFO
  codelist's answer whole under ``tests/fixtures/files/codelist/``, their provenance in
  ``tests/fixtures/files/README.md`` (sdk-core ADR-0020 decision 6, conventions §10). The
  samples are cut while their answers are at hand and written with the index, so a run
  that fails writes none. Each TOC cut parses the whole file again with
  ``ElementTree.parse``, about 200 MB at its peak: fine for a one-off run, not for the
  plain refresh, which reads the file a megabyte at a time. ``--samples`` takes no other
  option, since it cuts from a run of every list.

Run from the repository root, without a key (the API takes none)::

    uv run python scripts/refresh_reference.py

Twenty-two keyless requests, the TOC, eighteen codelists, the Comext base's list of
dataflows, the category schemes and the categorisations, each sent once and paced by the
package's client, to ``ec.europa.eu`` on its two
bases, ``/eurostat/api/dissemination`` and ``/eurostat/api/comext/dissemination``.
"""

import argparse
import functools
import hashlib
import importlib.util
import json
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Awaitable, Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

import httpx
from xippios.core import AsyncClient, Downloaded, InvalidRequestError, PackagedList
from xippios.core.refresh import Listed, Lists, run

from xippios.eurostat import api, params
from xippios.eurostat._client import BASE_URL, COMEXT_BASE_URL, SOURCE, client
from xippios.eurostat.models import (
    Categorisation,
    Codelist,
    DataflowCollection,
    Dataset,
    Folder,
    SchemeCategory,
    SdmxAnnotation,
    SdmxStructure,
)
from xippios.eurostat.params import ListInfo

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = "scripts/refresh_reference.py"
SAMPLES = ROOT / "tests/fixtures/files"

SAMPLES_OPTION = "--samples"
"""The script's own option, read before the frame's command line."""

NAVTREE = "urn:eu.europa.ec.eurostat.navtree"
"""The namespace of the TOC's XML (``TableOfContent.xsd``)."""

XSI = "http://www.w3.org/2001/XMLSchema-instance"

PATH_SEPARATOR = " > "
"""What joins the folder titles of a leaf's ``path``."""

TOC_PARAM = "datasetCode"
"""What a TOC leaf's code feeds: the Statistics API's ``datasetCode`` (``getData``)."""

FOLDER_PARAM = "folder"
"""What a folder's code is on a leaf, ``Dataset.folder``, and the user guide's word for the
item (``toc.md``, "type (dataset, table, folder)"): no parameter of upstream's takes it."""

OF_THE_TOC = (params.TOC, params.FOLDERS)
"""The two lists cut from the one answer of ``getTocXml``: a leaf names its folder by its
code, so a run refreshes both or neither (``with_its_pair``)."""

OF_THE_TREE = (params.CATEGORIES, params.CATEGORISATIONS)
"""The two lists of the navigation tree: a categorisation names its category by the ids that
the categories give it, so a run refreshes both or neither (``with_its_pair``)."""

CATEGORY_PARAM = "category"
"""What a category's ids are on a categorisation, ``Categorisation.category``: no parameter of
upstream's takes them."""

CATEGORISATION_PARAM = "categorisation"
"""The user guide's word for what places a dataset in a category (``sdmx2.1.md``): no parameter
of upstream's takes one."""

LANG = "en"
"""The codelists' language: English labels, as the TOC's English titles, short
descriptions and sources."""

ALL = "all"
"""The ``resourceID`` of every dataflow, category scheme or categorisation: "The keyword 'all'
can be used as a wildcard with the
agencyID or resourceID parameter to retrieve a "catalog" of content"
(``structure-queries.md``)."""

DATAFLOWS_ENDPOINT = f"{COMEXT_BASE_URL}/{api.sdmx.dataflow_path(params.AGENCY, ALL)}"
"""The packaged list of dataflows' ``endpoint``: its full URL on the Comext base, as for the
Comext base's codelists (conventions §4)."""

CATEGORIES_ENDPOINT = api.sdmx.category_scheme_path(params.AGENCY, ALL)
CATEGORISATIONS_ENDPOINT = api.sdmx.categorisation_path(params.AGENCY, ALL)
"""The ``endpoint`` of the navigation tree's two lists, each its path on the main base."""

NO_NAME = "MISSING_CONTENT"
"""What Eurostat prints for the name of a categorisation that has none."""

MOST_REQUESTS = 22
"""The most requests a run sends: one per declared list but the folders, which come with the
table of contents, as https://github.com/xippios/sdk-eurostat/issues/168 decided, each sent
once (``capped``)."""

TOC_SAMPLES: dict[str, tuple[str, ...]] = {
    "apro_mk": ("apro_mk_cola", "apro_mk_farm"),
    "ai": ("tai13",),
}
"""The TOC folders the samples keep, ``toc/<folder>.xml`` each, with the leaves each keeps.

"Milk and milk products" with a dataset without tables under it and one with a
pre-defined table under it; "Agri-environmental indicators" with a pre-defined table
whose number of values the TOC printed empty
(https://github.com/xippios/sdk-eurostat/issues/72).
"""

SAMPLE_CODELIST = "STATINFO"
"""The codelist the sample keeps whole, its answer as decoded."""

SAMPLE_KINDS = ("toc", "codelist")
"""The sample kinds this script cuts; the README rows of any other kind are kept as they
are (``sdmx-csv/`` and ``json-stat/``, the bodies of the recorded ``dataQuery``
exchanges)."""


def _tag(name: str) -> str:
    return f"{{{NAVTREE}}}{name}"


TREE, BRANCH, LEAF, TITLE, CODE = map(_tag, ("tree", "branch", "leaf", "title", "code"))


def _text(element: ET.Element, name: str) -> str | None:
    """The text of ``element``'s child ``name``, ``None`` when it is absent or empty."""
    text = element.findtext(_tag(name))
    return text if text else None


def _in_english(element: ET.Element, name: str) -> str | None:
    """The text of ``element``'s child ``name`` in English, ``None`` when absent or empty."""
    return next(
        (
            child.text
            for child in element.iterfind(_tag(name))
            if child.get("language") == LANG and child.text
        ),
        None,
    )


class Toc(NamedTuple):
    """The table of contents as read: its ``creationDate``, leaves and folders, in tree order."""

    creation_date: str | None
    leaves: list[Dataset]
    folders: list[Folder]


@dataclass
class _Node:
    """A branch or leaf the reader is inside, with its place among the folders or the leaves.

    Its English title and its code stand in the TOC before what it holds, so both are read
    once a folder or a leaf in it is.
    """

    folder: bool
    slot: int
    title: str | None = None
    code: str | None = None


class TocParser:
    """Reads the TOC's XML incrementally: ``feed`` it bytes in pieces, then ``close`` it.

    The refresh feeds it the downloaded file a megabyte at a time; the live smoke test
    feeds it a stream. ``creation_date`` is known once the root element has started, and
    ``completed`` counts the leaves read so far, so a reader of a stream can stop early. Every
    ``leaf`` becomes one ``Dataset``, wherever it sits: under a folder, or under a
    dataset, as a pre-defined table can. Its ``path`` joins the English titles of every
    branch and leaf above it, top first, and its ``folder`` is the code of the nearest
    branch above it. Every ``branch`` becomes one ``Folder``, its ``parent`` the code of the
    branch above it. Each element is cleared once read, so the tree is never held whole.

    Attributes:
        creation_date: The root's ``creationDate`` as printed, e.g. ``"20261027T1000"``;
            ``None`` before the root has started or when it carries none.
        completed: The leaves read so far.
    """

    def __init__(self) -> None:
        self.creation_date: str | None = None
        self.completed = 0
        self._parser: ET.XMLPullParser[ET.Element] = ET.XMLPullParser(events=("start", "end"))
        self._stack: list[_Node] = []
        self._leaves: list[Dataset | None] = []
        self._folders: list[Folder | None] = []
        self._rooted = False

    def feed(self, chunk: bytes) -> None:
        """Read ``chunk``, the next bytes of the XML.

        Raises:
            ValueError: The document is not the TOC: its root is not the navigation
                tree's ``tree``.
            xml.etree.ElementTree.ParseError: The bytes are not well-formed XML.
            pydantic.ValidationError: A leaf lacks what a ``Dataset`` needs, or a branch
                what a ``Folder`` does.
        """
        self._parser.feed(chunk)
        self._read()

    def close(self) -> Toc:
        """End the document and return what was read.

        Raises:
            xml.etree.ElementTree.ParseError: The document ends before it is complete.
        """
        self._parser.close()
        self._read()
        folders = [folder for folder in self._folders if folder is not None]
        return Toc(creation_date=self.creation_date, leaves=self.leaves(), folders=folders)

    def leaves(self) -> list[Dataset]:
        """The leaves read completely so far, in tree order."""
        return [leaf for leaf in self._leaves if leaf is not None]

    def _read(self) -> None:
        for event in self._parser.read_events():
            element = event[-1]
            if not isinstance(element, ET.Element):
                continue
            if event[0] == "start":
                self._start(element)
            else:
                self._end(element)

    def _start(self, element: ET.Element) -> None:
        if not self._rooted:
            if element.tag != TREE:
                raise ValueError(f"not the table of contents: the root is {element.tag!r}")
            self._rooted = True
            self.creation_date = element.get("creationDate")
        if element.tag == BRANCH:
            self._stack.append(_Node(folder=True, slot=len(self._folders)))
            self._folders.append(None)
        elif element.tag == LEAF:
            self._stack.append(_Node(folder=False, slot=len(self._leaves)))
            self._leaves.append(None)

    def _end(self, element: ET.Element) -> None:
        if element.tag == TITLE and element.get("language") == LANG and self._stack:
            node = self._stack[-1]
            if node.title is None:
                node.title = element.text
        elif element.tag == CODE and self._stack:
            self._stack[-1].code = element.text
        elif element.tag == BRANCH:
            node = self._stack.pop()
            self._folders[node.slot] = Folder.model_validate(
                {"code": node.code, "title": node.title, "parent": self._folder_above()}
            )
            element.clear()
        elif element.tag == LEAF:
            node = self._stack.pop()
            self._leaves[node.slot] = self._dataset(element, node)
            self.completed += 1
            element.clear()

    def _folder_above(self) -> str | None:
        """The code of the nearest branch the reader is inside, ``None`` at the top."""
        return next((above.code for above in reversed(self._stack) if above.folder), None)

    def _dataset(self, element: ET.Element, node: _Node) -> Dataset:
        path = PATH_SEPARATOR.join(above.title for above in self._stack if above.title)
        html = next(
            (
                child.text
                for child in element.iterfind(_tag("metadata"))
                if child.get("format") == "html" and child.text
            ),
            None,
        )
        return Dataset.model_validate(
            {
                "code": node.code,
                "type": element.get("type"),
                "title": node.title,
                "path": path,
                "lastUpdate": _text(element, "lastUpdate"),
                "lastModified": _text(element, "lastModified"),
                "dataStart": _text(element, "dataStart"),
                "dataEnd": _text(element, "dataEnd"),
                "values": _text(element, "values"),
                "metadata_html": html,
                "shortDescription": _in_english(element, "shortDescription"),
                "folder": self._folder_above(),
                "source": _in_english(element, "source"),
            }
        )


CHUNK = 1 << 20


def _chunks(path: Path) -> Iterable[bytes]:
    with path.open("rb") as file:
        while chunk := file.read(CHUNK):
            yield chunk


def read_toc(path: Path) -> Toc:
    """The table of contents in ``path``, read a megabyte at a time."""
    parser = TocParser()
    for chunk in _chunks(path):
        parser.feed(chunk)
    return parser.close()


def toc_list(toc: Toc, fetched: datetime) -> PackagedList:
    """The packaged TOC: every leaf in tree order, each its ``Dataset`` whole.

    A leaf's record is its ``Dataset`` whole, as ``dump_upstream`` writes it: every field,
    under the name the TOC prints where the field has one (``lastUpdate``, ``dataStart``)
    and under its own otherwise (``path``, ``metadata_html``, ``folder``), a date as an ISO
    date, which ``Dataset`` reads back, and ``None`` as ``null``.
    """
    records = [leaf.dump_upstream() for leaf in toc.leaves]
    return PackagedList(
        param=TOC_PARAM, endpoint=api.catalogue.PATH, fetched=fetched, records=records
    )


def toc_info(toc: Toc) -> ListInfo:
    """The TOC's record in ``lists.json``."""
    return ListInfo(
        name=params.TOC, kind="toc", creation_date=toc.creation_date, count=len(toc.leaves)
    )


def folder_list(toc: Toc, fetched: datetime) -> PackagedList:
    """The packaged folders of the TOC: every ``Folder`` whole, in tree order."""
    return PackagedList(
        param=FOLDER_PARAM,
        endpoint=api.catalogue.PATH,
        fetched=fetched,
        records=[folder.dump_upstream() for folder in toc.folders],
    )


def folder_info(toc: Toc) -> ListInfo:
    """The folders' record in ``lists.json``: the TOC's release and their count."""
    return ListInfo(
        name=params.FOLDERS,
        kind="folder",
        creation_date=toc.creation_date,
        count=len(toc.folders),
    )


def codelist_endpoint(resource_id: str) -> str:
    """A packaged codelist's ``endpoint``: its path on the main base, else its full URL.

    ``sdmx/2.1/codelist/ESTAT/GEO`` for a codelist of the main base, as packaged since
    0.1.0; ``https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/codelist/``
    ``ESTAT/CXT_PRODCOM2_SOLD`` for one of the Comext base, whose path alone would name
    the main base's operation (conventions §4, sdk-core ADR-0041 decision 1, as
    https://github.com/xippios/sdk-eurostat/pull/13 decided).

    Raises:
        KeyError: ``params.CODELISTS`` does not name the codelist.
    """
    path = api.sdmx.codelist_path(params.AGENCY, resource_id)
    base_url = params.CODELISTS[resource_id].base_url
    return path if base_url == BASE_URL else f"{base_url}/{path}"


def codelist_list(codelist: Codelist, fetched: datetime) -> PackagedList:
    """A packaged codelist: its codes and labels, in upstream's order.

    ``param`` is the dimension code the Statistics API takes, as ``params.CODELISTS``
    names it (``geo``, ``product``), and ``endpoint`` is ``codelist_endpoint``'s.
    """
    resource_id = codelist.extension.id
    return PackagedList(
        param=params.CODELISTS[resource_id].param,
        endpoint=codelist_endpoint(resource_id),
        fetched=fetched,
        records=[code.dump_upstream() for code in codelist.codes()],
    )


def codelist_info(codelist: Codelist) -> ListInfo:
    """A codelist's record in ``lists.json``: its id, name, version and LAST_UPDATED."""
    resource_id = codelist.extension.id
    return ListInfo(
        name=resource_id.lower(),
        kind="codelist",
        id=resource_id,
        label=codelist.label,
        version=codelist.extension.version,
        last_updated=codelist.annotation("LAST_UPDATED"),
        count=len(codelist.codes()),
    )


def _sent(value: object) -> object:
    """``value``, a record as ``dump_upstream`` gives it, without the members set to ``None``.

    A model of upstream's answer declares the members that upstream sends on some of its
    items alone, an annotation's ``date`` or ``href``, which ``dump_upstream`` writes as
    ``null`` on every other: the packaged record keeps what upstream sent.
    """
    if isinstance(value, dict):
        return {key: _sent(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [_sent(item) for item in value]
    return value


def dataflow_list(collection: DataflowCollection, fetched: datetime) -> PackagedList:
    """The packaged list of the Comext base's dataflows: each as Eurostat sent it, in order."""
    return PackagedList(
        param=TOC_PARAM,
        endpoint=DATAFLOWS_ENDPOINT,
        fetched=fetched,
        records=[_sent(flow.dump_upstream()) for flow in collection.link.item],
    )


def dataflow_info(collection: DataflowCollection) -> ListInfo:
    """The list of dataflows' record in ``lists.json``: its ``updated`` and its count."""
    return ListInfo(
        name=params.COMEXT_DATAFLOWS,
        kind="dataflow",
        updated=collection.updated,
        count=len(collection.link.item),
    )


NO_ANNOTATION = SdmxAnnotation()
"""What stands for an annotation that a structure lacks: no title and no link."""


def _annotation(annotations: Iterable[SdmxAnnotation], type_: str) -> SdmxAnnotation:
    """The first annotation of ``type_``, or ``NO_ANNOTATION``."""
    return next((item for item in annotations if item.type == type_), NO_ANNOTATION)


def read_categories(structure: SdmxStructure) -> list[SchemeCategory]:
    """Every category scheme of the answer, each followed by its categories, in its order."""
    rows: list[SchemeCategory] = []
    for scheme in structure.category_schemes:
        perspective = _annotation(scheme.annotations, "DISSEMINATION_PERSPECTIVE_ID").title
        rows.append(
            SchemeCategory(
                category_scheme=scheme.id,
                id=scheme.id,
                label=scheme.name.get(LANG),
                dissemination_perspective_id=perspective,
                esms_html=_annotation(scheme.annotations, "ESMS_HTML").url,
            )
        )
        rows.extend(
            SchemeCategory(
                category_scheme=scheme.id,
                category=item.path,
                id=item.id,
                label=item.name.get(LANG),
                dissemination_perspective_id=perspective,
                esms_html=_annotation(item.annotations, "ESMS_HTML").url,
            )
            for item in scheme.categories
        )
    return rows


def read_categorisations(structure: SdmxStructure) -> list[Categorisation]:
    """Every categorisation of the answer, in its order.

    Raises:
        pydantic.ValidationError: One marks its primary place with no truth value.
    """
    rows: list[Categorisation] = []
    for place in structure.categorisations:
        printed = place.annotations
        name = place.name.get(LANG)
        rows.append(
            Categorisation.model_validate(
                {
                    "source": place.source.id,
                    "category_scheme": place.target.category_scheme,
                    "category": place.target.id,
                    "dissemination_object_type": _annotation(
                        printed, "DISSEMINATION_OBJECT_TYPE"
                    ).title,
                    "dissemination_perspective_id": _annotation(
                        printed, "DISSEMINATION_PERSPECTIVE_ID"
                    ).title,
                    "dissemination_primary_location": _annotation(
                        printed, "DISSEMINATION_PRIMARY_LOCATION"
                    ).title,
                    "dissemination_parent_id": _annotation(
                        printed, "DISSEMINATION_PARENT_ID"
                    ).title,
                    "external_code": _annotation(printed, "EXTERNAL_CODE").title,
                    "external_url": _annotation(printed, "EXTERNAL_URL").url,
                    "label": None if name == NO_NAME else name,
                }
            )
        )
    return rows


def tree_list(
    param: str,
    endpoint: str,
    rows: Sequence[SchemeCategory] | Sequence[Categorisation],
    fetched: datetime,
) -> PackagedList:
    """A packaged list of the navigation tree: each row with the members it has a value for."""
    return PackagedList(
        param=param,
        endpoint=endpoint,
        fetched=fetched,
        records=[_sent(row.dump_upstream()) for row in rows],
    )


def tree_info(name: str, kind: str, structure: SdmxStructure, count: int) -> ListInfo:
    """The record in ``lists.json`` of one of the tree's lists: its answer's ``Prepared``."""
    return ListInfo(name=name, kind=kind, prepared=structure.prepared, count=count)


def _utc(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%Y-%m-%dT%H:%M:%SZ}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    for chunk in _chunks(path):
        digest.update(chunk)
    return digest.hexdigest()


class Sample(NamedTuple):
    """One parser-test sample, cut and not yet written, and its provenance row."""

    path: Path
    text: str
    row: str


def cut_toc_sample(
    source: Path, downloaded: Downloaded, toc: Toc, dest: Path, folder: str, leaves: Sequence[str]
) -> Sample:
    """Cut the TOC's ``folder`` with its ``leaves`` and the folders above it out of the TOC.

    The elements kept are upstream's as parsed, written again by ``ElementTree`` under
    upstream's prefixes and indented by two spaces; every other branch and leaf is left
    out. A comment after the declaration carries the provenance (sdk-core ADR-0020 decision 6).
    """
    ET.register_namespace("nt", NAVTREE)
    ET.register_namespace("xsi", XSI)
    root = ET.parse(source).getroot()
    parents = {child: parent for parent in root.iter() for child in parent}
    branch = next(branch for branch in root.iter(BRANCH) if branch.findtext(CODE) == folder)
    children = branch.find(_tag("children"))
    if children is None:
        raise ValueError(f"the folder {folder} has no children")
    for leaf in list(children):
        if leaf.findtext(CODE) not in leaves:
            children.remove(leaf)
    kept = branch
    while kept is not root:
        parent = parents[kept]
        for sibling in list(parent):
            if sibling.tag in (BRANCH, LEAF) and sibling is not kept:
                parent.remove(sibling)
        kept = parent
    ET.indent(root, space="  ")
    sha256, size = _sha256(source), source.stat().st_size
    url = f"{BASE_URL}/{api.catalogue.PATH}"
    comment = (
        f"Cut by {GENERATOR} with its samples option from {url}, creationDate "
        f"{toc.creation_date}, "
        f"{size} bytes, sha256 {sha256}, fetched {_utc(downloaded.retrieved_at)}: the folder "
        f"{folder} with its leaves {', '.join(leaves)} and the folders above "
        "it, every other branch and leaf left out."
    )
    if "--" in comment:
        raise ValueError("an XML comment cannot hold two hyphens in a row")
    tree = ET.tostring(root, encoding="unicode")
    text = f'<?xml version="1.0" encoding="UTF-8"?>\n<!-- {comment} -->\n{tree}\n'
    row = (
        f"| `{dest.relative_to(SAMPLES)}` | `{toc.creation_date}` (creationDate) | {url} | "
        f"{size} | `{sha256}` | {_utc(downloaded.retrieved_at)} | the folder `{folder}` "
        f"with the leaves {', '.join(f'`{code}`' for code in leaves)} and the folders "
        "above it, written again by ElementTree |"
    )
    return Sample(dest, text, row)


def codelist_sample(body: bytes, codelist: Codelist, retrieved_at: datetime, dest: Path) -> Sample:
    """A codelist's answer whole, as compact JSON, with its provenance row.

    The answer as decoded, written again with ``ensure_ascii=False`` and no spaces, which
    gave back each codelist answer byte for byte when the sample was first cut;
    the row's sha256 and size are the file's.
    """
    text = json.dumps(json.loads(body), ensure_ascii=False, separators=(",", ":"))
    encoded = text.encode("utf-8")
    extension = codelist.extension
    base_url = params.CODELISTS[extension.id].base_url
    url = (
        f"{base_url}/{api.sdmx.codelist_path(params.AGENCY, extension.id)}?format=JSON&lang={LANG}"
    )
    row = (
        f"| `{dest.relative_to(SAMPLES)}` | `{extension.version}` (version) | {url} | "
        f"{len(encoded)} | `{hashlib.sha256(encoded).hexdigest()}` | {_utc(retrieved_at)} | "
        "the whole answer, decoded and written again as compact JSON |"
    )
    return Sample(dest, text, row)


class Gathered:
    """What one run's fetches gather beside the lists, for the declaration's ``after``.

    Attributes:
        samples: Whether the run cuts the parser tests' samples (``--samples``).
        infos: Each fetched list's record in ``lists.json``, by the list's name.
        toc: The table of contents that the run fetched, with the time its answer was
            complete, which the folders' fetch reads; ``None`` before it.
        pending: The samples to cut once every list is fetched, in the order of their
            fetches, which ``after`` cuts and writes.
        answered: The body of the sampled codelist's answer as it came from the wire,
            which ``SampledAnswer`` keeps in a ``--samples`` run.
    """

    def __init__(self) -> None:
        self.samples = False
        self.infos: dict[str, ListInfo] = {}
        self.toc: tuple[Toc, datetime] | None = None
        self.pending: list[Callable[[], Sample]] = []
        self.answered: bytes | None = None
        self._work: tempfile.TemporaryDirectory[str] | None = None

    def start(self, *, samples: bool) -> None:
        """Forget what an earlier run gathered, its kept TOC removed with it."""
        if self._work is not None:
            self._work.cleanup()
        self._work = tempfile.TemporaryDirectory(prefix="xippios-eurostat-") if samples else None
        self.samples = samples
        self.infos = {}
        self.toc = None
        self.pending = []
        self.answered = None

    def kept(self) -> Path | None:
        """The directory that keeps the TOC for its samples until the run ends, if any."""
        return None if self._work is None else Path(self._work.name)


RUN = Gathered()
"""What the current run's fetches gather: the fetches take no argument, as the frame calls
them, so they hand what the index and the samples need here."""


class SampledAnswer:
    """The client's ``observe`` hook in a ``--samples`` run: keeps the sampled codelist's body.

    Core calls the hook with every response from the wire, its body read, and a cache hit
    never (``ClientConfig.observe``); it calls the hook the client had first, and keeps the
    body of the 200 answer to ``SAMPLE_CODELIST``'s request in ``RUN.answered``, so the
    sample is the same answer as the packaged list, without a request of its own.
    """

    def __init__(self, observe: Callable[[httpx.Response], None] | None) -> None:
        self._observe = observe
        self._path = f"/{api.sdmx.codelist_path(params.AGENCY, SAMPLE_CODELIST)}"

    def __call__(self, response: httpx.Response) -> None:
        """Call the hook the client had, then keep the sampled answer's body."""
        if self._observe is not None:
            self._observe(response)
        if response.status_code == 200 and response.request.url.path.endswith(self._path):
            RUN.answered = response.content


@contextmanager
def sampling(target: AsyncClient) -> Iterator[None]:
    """``target`` for a ``--samples`` run: ``SampledAnswer`` observes it, then it is restored."""
    configured = target.config
    target.config = replace(configured, observe=SampledAnswer(configured.observe))
    try:
        yield
    finally:
        target.config = configured


async def fetch_toc() -> PackagedList:
    """The packaged TOC through ``api.catalogue.get_toc_xml``: one request.

    The XML is streamed to a temporary file and read from it, its folders with its leaves,
    which the run keeps for ``fetch_folders``; a ``--samples`` run keeps the file until the
    run ends, its samples of ``TOC_SAMPLES`` cut from it once every list is fetched.
    """
    kept = RUN.kept()
    with tempfile.TemporaryDirectory(prefix="xippios-eurostat-toc-") as work:
        downloaded = await api.catalogue.get_toc_xml((kept or Path(work)) / "toc.xml")
        toc = read_toc(downloaded.path)
    if kept is not None:
        for folder, leaves in TOC_SAMPLES.items():
            dest = SAMPLES / "toc" / f"{folder}.xml"
            RUN.pending.append(
                functools.partial(
                    cut_toc_sample, downloaded.path, downloaded, toc, dest, folder, leaves
                )
            )
    RUN.infos[params.TOC] = toc_info(toc)
    RUN.toc = toc, downloaded.retrieved_at
    return toc_list(toc, downloaded.retrieved_at)


async def fetch_folders() -> PackagedList:
    """The packaged folders, cut from the TOC that this run fetched: no request of their own.

    The frame fetches the lists in the declared order, the TOC first, and ``with_its_pair``
    names it in every run that names the folders.

    Raises:
        SystemExit: The run fetched no TOC; nothing is written then.
    """
    if RUN.toc is None:
        raise SystemExit(
            f"{params.FOLDERS}.json is cut from the table of contents that the same run fetches "
            f"for {params.TOC}.json, and this run fetched none. Nothing was written."
        )
    toc, fetched = RUN.toc
    RUN.infos[params.FOLDERS] = folder_info(toc)
    return folder_list(toc, fetched)


async def fetch_codelist(resource_id: str) -> PackagedList:
    """One packaged codelist, the latest version with English labels, on its base.

    One request through ``api.sdmx.code_list_query``; in a ``--samples`` run the sampled
    codelist's answer is cut whole from the body ``SampledAnswer`` kept.

    Raises:
        SystemExit: Upstream answered another codelist, or the sampled codelist's answer
            came from the client's cache, which keeps no body for the sample; nothing is
            written then.
    """
    answer = await api.sdmx.code_list_query(
        params.AGENCY, resource_id, lang=LANG, base_url=params.CODELISTS[resource_id].base_url
    )
    codelist = answer.payload
    if codelist.extension.id != resource_id:
        raise SystemExit(f"asked for {resource_id}, got {codelist.extension.id}")
    RUN.infos[resource_id.lower()] = codelist_info(codelist)
    if RUN.samples and resource_id == SAMPLE_CODELIST:
        if RUN.answered is None:
            raise SystemExit(
                f"{resource_id}'s answer came from the client's cache, which keeps no body for "
                "the sample: run the script again in a process of its own. Nothing was written."
            )
        dest = SAMPLES / "codelist" / f"{resource_id.lower()}.json"
        sample = codelist_sample(RUN.answered, codelist, answer.retrieved_at, dest)
        RUN.pending.append(lambda: sample)
    return codelist_list(codelist, answer.retrieved_at)


async def fetch_dataflows() -> PackagedList:
    """The Comext base's list of its dataflows through ``api.sdmx.dataflow_query_json``.

    One request, for ``resourceID`` ``all`` on the Comext base, with no language: English,
    upstream's default.
    """
    answer = await api.sdmx.dataflow_query_json(params.AGENCY, ALL, base_url=COMEXT_BASE_URL)
    RUN.infos[params.COMEXT_DATAFLOWS] = dataflow_info(answer.payload)
    return dataflow_list(answer.payload, answer.retrieved_at)


async def fetch_categories() -> PackagedList:
    """The packaged categories through ``api.sdmx.category_scheme_query``: one request.

    Raises:
        SystemExit: The answer holds no category scheme; nothing is written then.
    """
    answer = await api.sdmx.category_scheme_query(params.AGENCY, ALL)
    rows = read_categories(answer.payload)
    if not rows:
        raise SystemExit("Eurostat's answer holds no category scheme. Nothing was written.")
    RUN.infos[params.CATEGORIES] = tree_info(
        params.CATEGORIES, "category", answer.payload, len(rows)
    )
    return tree_list(CATEGORY_PARAM, CATEGORIES_ENDPOINT, rows, answer.retrieved_at)


async def fetch_categorisations() -> PackagedList:
    """The packaged categorisations through ``api.sdmx.categorisation_query``: one request.

    Raises:
        SystemExit: The answer holds no categorisation; nothing is written then.
    """
    answer = await api.sdmx.categorisation_query(params.AGENCY, ALL)
    rows = read_categorisations(answer.payload)
    if not rows:
        raise SystemExit("Eurostat's answer holds no categorisation. Nothing was written.")
    RUN.infos[params.CATEGORISATIONS] = tree_info(
        params.CATEGORISATIONS, "categorisation", answer.payload, len(rows)
    )
    return tree_list(CATEGORISATION_PARAM, CATEGORISATIONS_ENDPOINT, rows, answer.retrieved_at)


def _codelist(resource_id: str) -> Listed:
    """The declaration of one packaged codelist, its file the id lower-cased."""

    async def fetch() -> PackagedList:
        return await fetch_codelist(resource_id)

    return Listed(
        resource_id.lower(),
        fetch=fetch,
        endpoint=codelist_endpoint(resource_id),
        param=params.CODELISTS[resource_id].param,
    )


LISTS = Lists(
    package=params.PACKAGE,
    lists=(
        Listed(params.TOC, fetch=fetch_toc, endpoint=api.catalogue.PATH, param=TOC_PARAM),
        *(_codelist(resource_id) for resource_id in params.CODELISTS),
        Listed(
            params.COMEXT_DATAFLOWS,
            fetch=fetch_dataflows,
            endpoint=DATAFLOWS_ENDPOINT,
            param=TOC_PARAM,
        ),
        Listed(
            params.FOLDERS,
            fetch=fetch_folders,
            endpoint=api.catalogue.PATH,
            param=FOLDER_PARAM,
        ),
        Listed(
            params.CATEGORIES,
            fetch=fetch_categories,
            endpoint=CATEGORIES_ENDPOINT,
            param=CATEGORY_PARAM,
        ),
        Listed(
            params.CATEGORISATIONS,
            fetch=fetch_categorisations,
            endpoint=CATEGORISATIONS_ENDPOINT,
            param=CATEGORISATION_PARAM,
        ),
    ),
    packaged=params.PACKAGED_LISTS,
    client=client,
    quota_header=None,
)
"""The twenty-three packaged lists, the TOC, the codelists in ``params.CODELISTS``' order, the
Comext base's list of dataflows, the TOC's folders, and the navigation tree's categories and
categorisations, each a table and no enum. Eurostat
reports its quota in no header: the user guide states a fair-use rule without a number
(``asynchronous-api.md``) and no such header."""


class RequestCap:
    """The client's ``before_request`` hook for a run: ``MOST_REQUESTS`` requests at most.

    Core calls the hook once per call, after the cache and before the request is sent, and
    the frame sends each call once, so the calls it counts are the requests sent; it calls
    the hook the client had first. A call past the cap raises ``InvalidRequestError``,
    which core raises before anything is sent and the frame lets end the run before it
    writes.
    """

    def __init__(
        self, before: Callable[[httpx.Request], Awaitable[None] | None] | None, most: int
    ) -> None:
        self._before = before
        self._most = most
        self.sent = 0

    def __call__(self, request: httpx.Request) -> Awaitable[None] | None:
        """Count the request, or refuse it past the cap; then the hook the client had."""
        if self.sent >= self._most:
            raise InvalidRequestError(
                f"A run sends at most {self._most} requests, one per answer: the next, to "
                f"{request.url.copy_with(query=None)}, was refused before it was sent. "
                "Nothing was written.",
                source=SOURCE,
            )
        self.sent += 1
        return None if self._before is None else self._before(request)


@contextmanager
def capped(target: AsyncClient, most: int) -> Iterator[RequestCap]:
    """``target`` for a run: ``RequestCap`` holds it to ``most`` requests, then it is restored."""
    configured = target.config
    cap = RequestCap(configured.before_request, most)
    target.config = replace(configured, before_request=cap)
    try:
        yield cap
    finally:
        target.config = configured


SAMPLES_README = """# Parser-test samples

Small real samples of the answers the package and its refresh script read, under
`<kind>/<case>.*`, never written by hand (sdk-core ADR-0020 decision 6, conventions §10): `toc/`
and `codelist/` cut by `scripts/refresh_reference.py --samples` from the answers of its
run, which rewrites their rows and keeps the others; `sdmx-csv/` and `json-stat/` the
response bodies of the recorded `tests/fixtures/data_query/` exchanges, copied from the
recording byte for byte, which `tests/test_parse.py` checks. One row per file: the release
(upstream's identifier of it), the URL, the bytes and sha256 of the full answer, and when
it was fetched. The parser tests in `tests/test_refresh_reference.py` and
`tests/test_parse.py` read them; they assert shape, never values or sizes.

| File | Release | URL | Bytes | sha256 | Fetched | What |
| --- | --- | --- | --- | --- | --- | --- |
"""

SAMPLE_ROW = re.compile(r"^\| `(?P<kind>[^/`]+)/[^`]*` \|")
"""A sample's row in the README, its kind the first part of its path."""


def write_samples(samples: Sequence[Sample]) -> None:
    """Write each sample and ``tests/fixtures/files/README.md``: one row per sample.

    The rows of the samples this script does not cut (a kind outside ``SAMPLE_KINDS``)
    are kept as they are, after this run's.
    """
    for sample in samples:
        sample.path.parent.mkdir(parents=True, exist_ok=True)
        sample.path.write_text(sample.text, encoding="utf-8")
    path = SAMPLES / "README.md"
    kept = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            row = SAMPLE_ROW.match(line)
            if row is not None and row["kind"] not in SAMPLE_KINDS:
                kept.append(line)
    rows = "".join(f"{line}\n" for line in [*(sample.row for sample in samples), *kept])
    path.write_text(SAMPLES_README + rows, encoding="utf-8")


def reference_directory(package: str) -> Path:
    """The ``reference/`` directory of ``package`` as imported, where the frame writes.

    Raises:
        SystemExit: The package is not importable as one directory.
    """
    spec = importlib.util.find_spec(package)
    locations = list(spec.submodule_search_locations or []) if spec is not None else []
    if len(locations) != 1:
        raise SystemExit(f"{package} is not importable as one package directory")
    return Path(locations[0]) / "reference"


def read_index(reference: Path) -> params.ListIndex:
    """The committed ``reference/lists.json``, for a run with ``--only`` to merge into.

    Raises:
        SystemExit: The index is missing; a run without ``--only`` writes it whole.
    """
    path = reference / f"{params.INDEX}.json"
    if not path.is_file():
        raise SystemExit(f"{path.name} is not written yet: run the script without --only")
    return params.ListIndex.model_validate_json(path.read_text(encoding="utf-8"))


def merge_index(
    previous: params.ListIndex, infos: Sequence[ListInfo], written: Mapping[str, PackagedList]
) -> tuple[list[ListInfo], datetime]:
    """The records and ``fetched`` of the index after a run with ``--only``.

    One record per packaged list, in the index's order: this run's for the lists it
    fetched, the previous record for every other, and none for a list neither has. The
    index's ``fetched`` is the latest ``fetched`` among all the packaged lists: the
    previous index's, the latest of the lists it recorded, or the latest of this run's,
    whichever is later, since a list's ``fetched`` only moves forward.
    """
    fresh = {info.name: info for info in infos}
    before = {info.name: info for info in previous.lists}
    merged = [
        fresh[name] if name in fresh else before[name]
        for name in params.PACKAGED_LISTS
        if name in fresh or name in before
    ]
    latest = max([previous.fetched, *(packaged.fetched for packaged in written.values())])
    return merged, latest


def write_index(reference: Path, infos: Sequence[ListInfo], fetched: datetime) -> None:
    """Write ``reference/lists.json``, the derived index, as plain JSON (``params.ListIndex``).

    ``fetched`` is written to the second, as ISO 8601 UTC with ``Z``; the records under
    upstream's names where they are upstream's (``LAST_UPDATED``, ``creationDate``).
    """
    index = params.ListIndex(fetched=fetched.replace(microsecond=0), lists=list(infos))
    payload = {
        "fetched": _utc(index.fetched),
        "lists": [info.dump_upstream() for info in index.lists],
    }
    path = reference / f"{params.INDEX}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{path.name}: {len(index.lists)} lists")  # noqa: T201


def write_beside(package: str, written: Mapping[str, PackagedList]) -> None:
    """The declaration's ``after``: ``lists.json``, then the samples a ``--samples`` run cut.

    A run of every list writes the index whole, its ``fetched`` the latest of the lists'; a
    run with ``--only`` merges its lists' records into the committed index (``merge_index``).

    Raises:
        SystemExit: A fetched list left no record for the index, or a run with ``--only``
            finds no committed index to merge into.
    """
    reference = reference_directory(package)
    if missing := [name for name in written if name not in RUN.infos]:
        raise SystemExit(f"no record for lists.json of {', '.join(missing)}")
    infos = [RUN.infos[name] for name in params.PACKAGED_LISTS if name in written]
    if set(written) == set(params.PACKAGED_LISTS):
        write_index(reference, infos, max(packaged.fetched for packaged in written.values()))
    else:
        write_index(reference, *merge_index(read_index(reference), infos, written))
    if RUN.pending:
        samples = [cut() for cut in RUN.pending]
        write_samples(samples)
        for sample in samples:
            print(f"{sample.path.relative_to(SAMPLES)}: {len(sample.text.encode())} bytes")  # noqa: T201


def with_its_pair(given: Sequence[str]) -> list[str]:
    """The command line ``given``, both lists of a pair under ``--only`` where it names one.

    ``toc.json`` and ``folders.json`` are cut from one answer and a leaf names its folder by
    its code, so a run that refreshed one alone could leave a leaf in a folder that the other
    file lacks. ``categories.json`` and ``categorisations.json`` are two answers, and a
    categorisation names its category by the ids that the other file holds, so naming one
    fetches both, two requests. The option is read as the frame's parser reads it, an
    abbreviation and ``--only=toc`` too, and every other argument is handed on as given.
    """
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--only", nargs="+", default=[], metavar="LIST")
    known, others = parser.parse_known_args(list(given))
    only: list[str] = known.only
    beside = [
        name
        for pair in (OF_THE_TOC, OF_THE_TREE)
        if set(pair) & set(only)
        for name in pair
        if name not in only
    ]
    return [*others, "--only", *only, *beside] if beside else list(given)


def main(argv: Sequence[str] | None = None) -> int:
    """Run core's frame on ``LISTS``, writing the index and any samples in its ``after``.

    The client is held to ``MOST_REQUESTS`` requests for the run (``capped``), and a run that
    names one of the TOC's two lists or of the navigation tree's refreshes both
    (``with_its_pair``).

    ``--samples``, the script's own option, is read first and handed on to no parser: it
    takes no other option, so the run fetches every list, and the client keeps the sampled
    codelist's answer for the sample while the run lasts.

    Raises:
        SystemExit: ``--samples`` beside another option, before any request.
    """
    given = list(sys.argv[1:] if argv is None else argv)
    samples = SAMPLES_OPTION in given
    if samples:
        given = [arg for arg in given if arg != SAMPLES_OPTION]
        if given:
            raise SystemExit(
                f"{SAMPLES_OPTION} cuts the samples from a run of every list, so it takes no "
                f"other option: {' '.join(given)}. Nothing was fetched or written."
            )
    declaration = LISTS
    RUN.start(samples=samples)
    after = functools.partial(write_beside, declaration.package)
    try:
        with (
            capped(declaration.client, MOST_REQUESTS),
            sampling(declaration.client) if samples else nullcontext(),
        ):
            return run(replace(declaration, after=after), with_its_pair(given))
    finally:
        RUN.start(samples=False)


if __name__ == "__main__":
    raise SystemExit(main())
