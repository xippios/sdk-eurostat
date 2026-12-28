"""``scripts/refresh_reference.py``'s declaration on its samples, and the packaged files.

The script declares the twenty-three lists in one ``Lists`` and hands it to core's ``run``,
which fetches and writes the files and the provenance rows, and no ``enums.py``, since no
list declares an enum (sdk-core ADR-0062): core tests that frame, and these tests hold
what the script declares and what it writes beside the lists, ``lists.json`` and the
samples. The samples under ``tests/fixtures/files/`` were cut by the script's
``--samples`` cutter from upstream's answers (``tests/fixtures/files/README.md`` names
each one's release, URL, sha256 and fetch time): a folder of the table of contents with
two of its leaves, one of them a dataset with a pre-defined table under it; from a later
download, a folder with a pre-defined table that prints no number of values; and the
STATINFO codelist whole. The tests assert the readers' shape, never values or sizes
(conventions §10). Nothing here sends a request: the refresh's operations
``getTocXml`` and ``codeListQuery`` are served by ``respx`` with those samples, its
``dataflowQuery`` replays ``tests/fixtures/dataflow_query/comext_all.json``, its
``categorySchemeQuery`` and ``categorisationQuery`` the samples of the navigation tree that
``scripts/cut_navigation_samples.py`` cut, or a message without a structure, which the test
of an empty answer builds; the reader of a leaf's ``source`` reads the first sample with the
texts of two leaves changed in memory too, since each leaf of the samples names Eurostat; and
the live smoke tests in ``tests/test_live.py`` read upstream's
current answers with the same fetches. The tests that run the script's ``main`` run core's
frame on a copy of the package's ``reference/`` folder, so that the repository's files stay as
committed; the Comext base's codelists are checked on the committed files.
"""

import importlib.util
import json
import re
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import pytest
import respx
from xippios.core import InvalidRequestError, PackagedList, XippiosError, parse, sync
from xippios.core.testing import (
    ReplayFixture,
    assert_time_between,
    load_fixture,
    mcp_call,
    sent_urls,
)

from xippios.eurostat import params
from xippios.eurostat._client import BASE_URL, COMEXT_BASE_URL, client
from xippios.eurostat._sdmx_ml import read_structure
from xippios.eurostat.mcp import server
from xippios.eurostat.models import (
    Categorisation,
    Code,
    Codelist,
    Dataflow,
    DataflowCollection,
    Dataset,
    Folder,
    LeafType,
    SchemeCategory,
    SdmxStructure,
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "refresh_reference.py"
SAMPLES = ROOT / "tests" / "fixtures" / "files"
TOC_SAMPLE = SAMPLES / "toc" / "apro_mk.xml"
TOC_SAMPLE_WITHOUT_VALUES = SAMPLES / "toc" / "ai.xml"
CODELIST_SAMPLE = SAMPLES / "codelist" / "statinfo.json"
REFERENCE = ROOT / "src" / "xippios" / "eurostat" / "reference"
FETCHED = datetime(2026, 10, 27, 12, 0, 0, tzinfo=UTC)
HEADER = "| File | Origin | Fetched |"
TOC_URL = f"{BASE_URL}/catalogue/toc/xml"
STATINFO_URL = f"{BASE_URL}/sdmx/2.1/codelist/ESTAT/STATINFO"
FREQ_URL = f"{BASE_URL}/sdmx/2.1/codelist/ESTAT/FREQ"
FOLDERS = "folders"
DATAFLOWS = "comext_dataflows"
DATAFLOWS_URL = f"{COMEXT_BASE_URL}/sdmx/2.1/dataflow/ESTAT/all"
COMEXT_ALL = ROOT / "tests" / "fixtures" / "dataflow_query" / "comext_all.json"
CATEGORIES = "categories"
CATEGORISATIONS = "categorisations"
CATEGORIES_PATH = "sdmx/2.1/categoryscheme/ESTAT/all"
CATEGORISATIONS_PATH = "sdmx/2.1/categorisation/ESTAT/all"


def recorded_dataflows() -> dict[str, Any]:
    """The body of the recorded answer of the Comext base's list of dataflows."""
    body: dict[str, Any] = json.loads(load_fixture(COMEXT_ALL).response.body)
    return body


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("refresh_reference", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = load_script()
LISTED = {listed.name: listed for listed in script.LISTS.lists}


def folder_above(sample: Path) -> dict[ET.Element, ET.Element | None]:
    """Each folder and each leaf of a sample, in the tree's order, with the folder that holds
    it: the nearest ``branch`` above, ``None`` for a folder at the top."""
    found: dict[ET.Element, ET.Element | None] = {}

    def walk(element: ET.Element, above: ET.Element | None) -> None:
        for child in element:
            if child.tag in (script.BRANCH, script.LEAF):
                found[child] = above
            walk(child, child if child.tag == script.BRANCH else above)

    walk(ET.parse(sample).getroot(), None)
    return found


def code_of(element: ET.Element | None) -> str | None:
    return None if element is None else element.findtext(script.CODE)


def in_english(element: ET.Element, name: str) -> str | None:
    """The text of ``element``'s child ``name`` in English, ``None`` where it is empty."""
    children = element.findall(script._tag(name))
    (text,) = [child.text for child in children if child.get("language") == "en"]
    return text or None


def statinfo() -> tuple[dict[str, Any], Codelist]:
    """The STATINFO sample, and the ``Codelist`` read from it. The sample, handed to the model
    straight, is an input of the test, not an answer from Eurostat."""
    payload: dict[str, Any] = json.loads(CODELIST_SAMPLE.read_text(encoding="utf-8"))
    return payload, parse(Codelist, payload, source="eurostat", endpoint="codeListQuery")


def serve_toc(respx_mock: respx.MockRouter) -> respx.Route:
    """``getTocXml`` answered with the TOC sample.

    NOT RECORDED as served: the sample under ``tests/fixtures/files/toc/``, cut from a
    whole answer of the operation, served in memory at the operation's own URL, where
    upstream answers alike with the whole tree (conventions §10, kind 3).
    """
    return respx_mock.get(TOC_URL).mock(
        return_value=httpx.Response(
            200,
            content=TOC_SAMPLE.read_bytes(),
            headers={"Content-Type": "application/xml;charset=UTF-8"},
        )
    )


def serve_statinfo(respx_mock: respx.MockRouter, url: str = STATINFO_URL) -> respx.Route:
    """``codeListQuery`` answered with the STATINFO sample at ``url``.

    NOT RECORDED as served: the sample under ``tests/fixtures/files/codelist/``, the whole
    answer of the operation as decoded, served in memory at its own URL or at the Comext
    base's, where the test asserts only what was sent and what is written from it
    (conventions §10, kind 3).
    """
    return respx_mock.get(url).mock(
        return_value=httpx.Response(
            200, content=CODELIST_SAMPLE.read_bytes(), headers={"Content-Type": "application/json"}
        )
    )


def serve_unavailable(respx_mock: respx.MockRouter, url: str) -> respx.Route:
    """``url`` answered with a bare 503.

    NOT RECORDED: a body of no shape upstream sends, to show that the script leaves a
    server error to core's client and the frame, which send it once (conventions §10,
    kind 5).
    """
    return respx_mock.get(url).mock(return_value=httpx.Response(503, text="Service Unavailable"))


@pytest.fixture
def copied_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """The package's ``reference/`` folder in a package of the test's own.

    Core's frame writes into the package's directory as imported, which must lie in the
    directory the script runs in, so the declaration is pointed at a copy under
    ``tmp_path`` and the run runs there: the repository's files stay as committed. The
    samples go to a folder of the test's own as well.

    Returns:
        The copy's ``reference/`` folder.
    """
    package = tmp_path / "copied_eurostat"
    shutil.copytree(REFERENCE, package / "reference")
    (package / "__init__.py").write_text("", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(script, "LISTS", replace(script.LISTS, package=package.name))
    monkeypatch.setattr(script, "SAMPLES", tmp_path / "files")
    yield package / "reference"
    script.RUN.start(samples=False)


def readme_rows(reference: Path) -> dict[str, str]:
    """The provenance table's rows by their file, under the frame's one header."""
    text = (reference / "README.md").read_text(encoding="utf-8")
    rows = text.partition(f"{HEADER}\n| --- | --- | --- |\n")[2]
    return {line.split("`")[1]: line for line in rows.splitlines() if line.startswith("| `")}


def files_of(reference: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(reference.iterdir())}


def test_the_lists_are_the_packaged_lists_in_one_declaration() -> None:
    """One ``Lists`` of twenty-three ``Listed``, the TOC first, the codelists in
    ``params.CODELISTS``' order, the Comext base's list of dataflows, the TOC's folders and
    the navigation tree's two lists last, each a finished table of its endpoint and the
    parameter it feeds."""
    lists = script.LISTS
    assert lists.package == params.PACKAGE
    assert tuple(lists.packaged) == params.PACKAGED_LISTS
    assert [listed.name for listed in lists.lists] == list(params.PACKAGED_LISTS)
    assert len(lists.lists) == 23
    assert params.PACKAGED_LISTS[-4:] == (DATAFLOWS, FOLDERS, CATEGORIES, CATEGORISATIONS)
    assert (params.COMEXT_DATAFLOWS, params.FOLDERS) == (DATAFLOWS, FOLDERS)
    flows = LISTED[DATAFLOWS]
    assert (flows.endpoint, flows.param) == (DATAFLOWS_URL, "datasetCode")
    assert lists.client is client
    assert lists.quota_header is None, "Eurostat reports its quota in no header"
    toc = LISTED[params.TOC]
    assert (toc.endpoint, toc.param) == ("catalogue/toc/xml", "datasetCode")
    folders = LISTED[params.FOLDERS]
    assert (folders.endpoint, folders.param) == ("catalogue/toc/xml", "folder")
    categories, places = LISTED[params.CATEGORIES], LISTED[params.CATEGORISATIONS]
    assert (categories.endpoint, categories.param) == (CATEGORIES_PATH, "category")
    assert (places.endpoint, places.param) == (CATEGORISATIONS_PATH, "categorisation")
    for resource_id, origin in params.CODELISTS.items():
        listed = LISTED[resource_id.lower()]
        assert listed.endpoint == script.codelist_endpoint(resource_id)
        assert listed.param == origin.param
    assert all(listed.enum is None for listed in lists.lists), "tables, no enum"
    assert all(listed.origin is None for listed in lists.lists), "the endpoint is the origin"


def test_the_committed_provenance_rows_are_the_declared_lists() -> None:
    """The rows core's frame writes: each list's endpoint and its file's fetch time, in the
    declared order, under the frame's one header."""
    readme = (REFERENCE / "README.md").read_text(encoding="utf-8")
    rows = [line for line in readme.splitlines() if line.startswith("| `")]
    assert rows == [
        f"| `{listed.name}.json` | `{params.packaged(listed.name).endpoint}` | "
        f"{params.packaged(listed.name).fetched:%Y-%m-%dT%H:%M:%SZ} |"
        for listed in script.LISTS.lists
    ]
    assert f"{HEADER}\n| --- | --- | --- |\n" in readme


def test_the_readme_example_shows_the_first_packaged_geo_record() -> None:
    """The README's example prints GEO's first record as the refresh packaged it, so a
    refresh that changes the record fails here until the example follows."""
    readme = (REFERENCE / "README.md").read_text(encoding="utf-8")
    shown = re.search(r"^geo\.records\[0\]  # (\{.*\})$", readme, re.MULTILINE)
    assert shown is not None, "the example of GEO's first record"
    geo = PackagedList.load(params.PACKAGE, "geo")
    assert json.loads(shown.group(1)) == geo.records[0]


def test_read_toc_reads_every_leaf_with_its_folders() -> None:
    """Each leaf of the sample is a ``Dataset`` with its code, its title, its two dates and the
    folders above it, top first. The sample is an input of the test, not an answer from
    Eurostat."""
    toc = script.read_toc(TOC_SAMPLE)
    assert re.fullmatch(r"\d{8}T\d{4}", toc.creation_date)
    leaves: list[Dataset] = toc.leaves
    assert leaves
    assert all(isinstance(leaf, Dataset) for leaf in leaves)
    assert all(leaf.code and leaf.title and leaf.path for leaf in leaves)
    assert all(isinstance(leaf.last_update, date) for leaf in leaves), "day first, a date"
    assert all(isinstance(leaf.last_modified, date) for leaf in leaves)
    folders = {leaf.path for leaf in leaves if leaf.type == LeafType.DATASET}
    assert len(folders) == 1, "the sample's datasets sit in one folder"
    (folder,) = folders
    assert folder.count(script.PATH_SEPARATOR) >= 1, "the folders above it, top first"


def test_read_toc_reads_a_leaf_s_dates_day_first() -> None:
    """A leaf's ``lastUpdate`` and ``lastModified`` as the samples print them, ``"17.11.2026"``,
    read into a ``date`` day first: the samples hold a day past 12, which no other order
    reads, and each leaf's dates are its printed day, month and year (conventions §3;
    https://github.com/xippios/sdk-usda-esr/issues/60, part 3). Each sample is an input of the
    test, not an answer from Eurostat."""
    printed: list[tuple[str, str]] = []
    for sample in (TOC_SAMPLE, TOC_SAMPLE_WITHOUT_VALUES):
        leaves = script.read_toc(sample).leaves
        elements = list(ET.parse(sample).getroot().iter(script.LEAF))
        assert len(elements) == len(leaves)
        for element, leaf in zip(elements, leaves, strict=True):
            for name, read in (
                ("lastUpdate", leaf.last_update),
                ("lastModified", leaf.last_modified),
            ):
                text = element.findtext(script._tag(name))
                assert text is not None
                day, month, year = text.split(".")
                assert read == date(int(year), int(month), int(day)), "day first"
                printed.append((name, day))
    assert any(int(day) > 12 for _, day in printed), "a day that no month reads"


def test_read_toc_reads_a_table_under_a_dataset_after_it() -> None:
    """A pre-defined table filed under a dataset: its path ends with the dataset's title,
    and it follows the dataset, in the tree's order. The sample is an input of the test, not
    an answer from Eurostat."""
    leaves: list[Dataset] = script.read_toc(TOC_SAMPLE).leaves
    tables = [index for index, leaf in enumerate(leaves) if leaf.type == LeafType.TABLE]
    assert tables, "the sample keeps a table under a dataset"
    for index in tables:
        table = leaves[index]
        above = next(
            leaf
            for leaf in reversed(leaves[:index])
            if leaf.type == LeafType.DATASET
            and table.path == f"{leaf.path}{script.PATH_SEPARATOR}{leaf.title}"
        )
        assert above.code != table.code


def test_read_toc_reads_a_leaf_that_prints_no_number_of_values() -> None:
    """A leaf whose ``values`` element is empty, as upstream printed a pre-defined table,
    reads with ``values`` ``None`` and its other fields as printed
    (https://github.com/xippios/sdk-eurostat/issues/72). The sample is an input of the test,
    not an answer from Eurostat."""
    values = script._tag("values")
    printed = [
        leaf.findtext(script.CODE)
        for leaf in ET.parse(TOC_SAMPLE_WITHOUT_VALUES).getroot().iter(script.LEAF)
        if leaf.find(values) is not None and not leaf.findtext(values)
    ]
    assert printed, "the sample keeps a leaf whose values element is empty"
    leaves: list[Dataset] = script.read_toc(TOC_SAMPLE_WITHOUT_VALUES).leaves
    without = [leaf for leaf in leaves if leaf.values is None]
    assert [leaf.code for leaf in without] == printed
    for leaf in without:
        assert leaf.title
        assert leaf.path
        assert isinstance(leaf.last_update, date)
        assert isinstance(leaf.last_modified, date)


def test_toc_list_writes_an_absent_number_of_values_as_null(tmp_path: Path) -> None:
    """The packaged table keeps the leaf: ``values`` is written as ``null`` under its
    upstream name and read back as ``None``. The sample is an input of the test, not an
    answer from Eurostat."""
    toc = script.read_toc(TOC_SAMPLE_WITHOUT_VALUES)
    script.toc_list(toc, FETCHED).write(tmp_path / "toc.json")
    written = json.loads((tmp_path / "toc.json").read_text(encoding="utf-8"))
    nulls = [record for record in written["records"] if record["values"] is None]
    assert [record["code"] for record in nulls] == [
        leaf.code for leaf in toc.leaves if leaf.values is None
    ]
    assert nulls, "the sample's leaf without a number of values is packaged"
    packaged = PackagedList.model_validate(written)
    assert packaged.parse(Dataset, source="eurostat") == toc.leaves


@pytest.mark.anyio
async def test_list_datasets_tool_serves_an_absent_number_of_values_as_null(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``eurostat_list_datasets`` serves the leaf with every field, ``values`` ``null``.

    The table is the one the script packages from the sample, in place of the package's
    own, so the test holds whatever leaves a refresh packages. The sample is an input of the
    test, not an answer from Eurostat."""
    toc = script.read_toc(TOC_SAMPLE_WITHOUT_VALUES)
    script.toc_list(toc, FETCHED).write(tmp_path / "toc.json")
    packaged = PackagedList.model_validate_json((tmp_path / "toc.json").read_text(encoding="utf-8"))
    leaves = packaged.parse(Dataset, source="eurostat")
    monkeypatch.setattr(params, "datasets", lambda: list(leaves))
    payload = await mcp_call(server, "eurostat_list_datasets", {})
    assert "note" not in payload
    served = [leaf for leaf in payload["data"] if leaf["values"] is None]
    assert [leaf["code"] for leaf in served] == [
        leaf.code for leaf in leaves if leaf.values is None
    ]
    assert served
    assert all(set(leaf) == set(Dataset.model_fields) for leaf in served)


def test_read_toc_reads_the_link_to_a_leaf_s_explanation() -> None:
    """A leaf's ``metadata`` element in the ``html`` format, the page that explains the
    dataset, as printed, and ``None`` where a leaf prints none
    (https://github.com/xippios/sdk-eurostat/issues/40). Each sample is an input of the test,
    not an answer from Eurostat."""
    metadata = script._tag("metadata")
    linked = 0
    for sample in (TOC_SAMPLE, TOC_SAMPLE_WITHOUT_VALUES):
        elements = list(ET.parse(sample).getroot().iter(script.LEAF))
        leaves = script.read_toc(sample).leaves
        for element, leaf in zip(elements, leaves, strict=True):
            html = [
                child.text
                for child in element.findall(metadata)
                if child.get("format") == "html" and child.text
            ]
            assert leaf.metadata_html == (html[0] if html else None)
            linked += bool(html)
    assert linked, "the samples keep leaves with the link"
    cola = next(leaf for leaf in script.read_toc(TOC_SAMPLE).leaves if leaf.code == "apro_mk_cola")
    assert (
        cola.metadata_html == "https://ec.europa.eu/eurostat/cache/metadata/en/apro_anip_esms.htm"
    )


@pytest.mark.parametrize("sample", [TOC_SAMPLE, TOC_SAMPLE_WITHOUT_VALUES])
def test_read_toc_reads_every_folder_with_the_one_above_it(sample: Path) -> None:
    """Each ``branch`` of the tree is a ``Folder``, in the tree's order: its code, its English
    title and the code of the folder above it, ``None`` at the top
    (https://github.com/xippios/sdk-eurostat/issues/154). The sample is an input of the test,
    not an answer from Eurostat."""
    folders = script.read_toc(sample).folders
    assert [(folder.code, folder.title, folder.parent) for folder in folders] == [
        (code_of(element), in_english(element, "title"), code_of(above))
        for element, above in folder_above(sample).items()
        if element.tag == script.BRANCH
    ]
    assert all(isinstance(folder, Folder) for folder in folders)
    assert folders[0].parent is None, "the sample keeps the folders up to the top"
    assert len(folders) > 1
    assert all(folder.parent for folder in folders[1:]), "one branch of the tree"


def test_read_toc_reads_the_folder_a_leaf_stands_in() -> None:
    """A leaf's ``folder`` is the code of the nearest folder above it, one of the tree's
    folders; a pre-defined table under a dataset stands in that dataset's folder
    (https://github.com/xippios/sdk-eurostat/issues/155). Each sample is an input of the test,
    not an answer from Eurostat."""
    for sample in (TOC_SAMPLE, TOC_SAMPLE_WITHOUT_VALUES):
        toc = script.read_toc(sample)
        assert [leaf.folder for leaf in toc.leaves] == [
            code_of(above)
            for element, above in folder_above(sample).items()
            if element.tag == script.LEAF
        ]
        assert {leaf.folder for leaf in toc.leaves} <= {folder.code for folder in toc.folders}
    leaves = script.read_toc(TOC_SAMPLE).leaves
    table = next(leaf for leaf in leaves if leaf.type == LeafType.TABLE)
    dataset = next(leaf for leaf in leaves if table.path.endswith(f" > {leaf.title}"))
    assert table.folder == dataset.folder, "the folder, not the dataset above the table"


def test_read_toc_reads_the_short_description_in_english_as_printed() -> None:
    """A leaf's ``shortDescription`` in English, the text as Eurostat prints it, the HTML it
    may hold among it, and ``None`` where the element is empty, as on the samples' datasets
    (https://github.com/xippios/sdk-eurostat/issues/155). Each sample is an input of the test,
    not an answer from Eurostat."""
    described = 0
    for sample in (TOC_SAMPLE, TOC_SAMPLE_WITHOUT_VALUES):
        elements = [element for element in folder_above(sample) if element.tag == script.LEAF]
        leaves = script.read_toc(sample).leaves
        for element, leaf in zip(elements, leaves, strict=True):
            assert leaf.short_description == in_english(element, "shortDescription")
            described += leaf.short_description is not None
    assert described, "the samples keep a leaf with a short description"
    cola, _, table = script.read_toc(TOC_SAMPLE).leaves
    assert cola.short_description is None
    assert table.short_description.startswith("<p>"), "the markup as printed"


def test_read_toc_reads_the_source_in_english_as_printed() -> None:
    """A leaf's ``source`` in English, the institution that Eurostat names for its data, on
    each leaf of the samples (https://github.com/xippios/sdk-eurostat/issues/169). Each sample
    is an input of the test, not an answer from Eurostat."""
    for sample in (TOC_SAMPLE, TOC_SAMPLE_WITHOUT_VALUES):
        elements = [element for element in folder_above(sample) if element.tag == script.LEAF]
        leaves = script.read_toc(sample).leaves
        printed = [in_english(element, "source") for element in elements]
        assert [leaf.source for leaf in leaves] == printed
        assert all(printed), "the samples print a source on each leaf"


def test_read_toc_keeps_the_names_of_other_institutions_whole() -> None:
    """A ``source`` that names several institutions stays one text, the English one, and an
    empty one is ``None``. Each leaf of the sample names Eurostat in the three languages, so
    the texts of two leaves' ``source`` are changed in memory: the changed sample is an input
    of the test, not an answer from Eurostat."""
    named = {
        "en": "Eurostat; European Environment Agency (EEA)",
        "fr": "Eurostat; Agence européenne pour l'environnement (AEE)",
        "de": "Eurostat; Europäische Umweltagentur (EUA)",
    }
    root = ET.parse(TOC_SAMPLE).getroot()
    first, second, _ = root.iter(script.LEAF)
    for child in first.findall(script._tag("source")):
        child.text = named[child.attrib["language"]]
    for child in second.findall(script._tag("source")):
        child.text = None
    parser = script.TocParser()
    parser.feed(ET.tostring(root))
    leaves = parser.close().leaves
    assert [leaf.source for leaf in leaves] == [named["en"], None, "Eurostat"]


def test_toc_parser_reads_a_stream_in_pieces() -> None:
    """The sample fed in pieces, the first up to the end of its root's tag, reads as
    ``read_toc`` reads the file. The sample is an input of the test, not an answer from
    Eurostat."""
    data = TOC_SAMPLE.read_bytes()
    root_tag_end = data.index(b">", data.index(b"<nt:tree")) + 1
    parser = script.TocParser()
    parser.feed(data[:root_tag_end])
    assert parser.creation_date == script.read_toc(TOC_SAMPLE).creation_date
    assert parser.completed == 0
    for start in range(root_tag_end, len(data), 97):
        parser.feed(data[start : start + 97])
    toc = parser.close()
    assert toc == script.read_toc(TOC_SAMPLE)
    assert parser.completed == len(toc.leaves)


def test_toc_parser_refuses_another_document() -> None:
    """An HTML page is no table of contents. The page is an input of the test, not an answer
    from Eurostat."""
    parser = script.TocParser()
    with pytest.raises(ValueError, match="not the table of contents"):
        parser.feed(b"<html><body/></html>")


def test_toc_list_is_a_packaged_list_of_the_leaves(tmp_path: Path) -> None:
    """The leaves are a packaged list, each record its ``Dataset`` whole, with the TOC's
    ``creationDate`` in its record of the index. The sample is an input of the test, not an
    answer from Eurostat."""
    toc = script.read_toc(TOC_SAMPLE)
    script.toc_list(toc, FETCHED).write(tmp_path / "toc.json")
    written = json.loads((tmp_path / "toc.json").read_text(encoding="utf-8"))
    assert list(written) == ["param", "endpoint", "fetched", "records"]
    assert written["param"] == "datasetCode"
    assert written["endpoint"] == "catalogue/toc/xml"
    assert written["fetched"] == "2026-10-27T12:00:00Z"
    assert set(written["records"][0]) == {
        "code",
        "type",
        "title",
        "path",
        "lastUpdate",
        "lastModified",
        "dataStart",
        "dataEnd",
        "values",
        "metadata_html",
        "shortDescription",
        "folder",
        "source",
    }
    first = written["records"][0]
    assert first["lastUpdate"] == toc.leaves[0].last_update.isoformat(), (
        "a date as dump_upstream writes it, which the model reads back"
    )
    packaged = PackagedList.model_validate(written)
    assert packaged.parse(Dataset, source="eurostat") == toc.leaves
    info = script.toc_info(toc)
    assert info.kind == "toc"
    assert info.creation_date == toc.creation_date
    assert info.count == len(toc.leaves)


def test_toc_list_writes_the_packaged_toc_again_unchanged(tmp_path: Path) -> None:
    """``toc_list`` writes each leaf with every ``Dataset`` field and nothing more: the
    package's ``toc.json``, read into its leaves and written again with its own ``fetched``,
    is the same file byte for byte, without a request
    (https://github.com/xippios/sdk-eurostat/issues/134)."""
    committed = (REFERENCE / "toc.json").read_bytes()
    packaged = PackagedList.model_validate_json(committed)
    leaves = packaged.parse(Dataset, source="eurostat")
    created = params.list_info()[params.TOC].creation_date
    toc = script.Toc(creation_date=created, leaves=leaves, folders=[])
    script.toc_list(toc, packaged.fetched).write(tmp_path / "toc.json")
    assert (tmp_path / "toc.json").read_bytes() == committed


def test_folder_list_is_a_packaged_list_of_the_folders(tmp_path: Path) -> None:
    """The folders are a packaged list of their own, from the operation the leaves come from,
    each record its ``Folder`` whole, with the TOC's ``creationDate`` in its record of the
    index. The sample is an input of the test, not an answer from Eurostat."""
    toc = script.read_toc(TOC_SAMPLE)
    script.folder_list(toc, FETCHED).write(tmp_path / "folders.json")
    written = json.loads((tmp_path / "folders.json").read_text(encoding="utf-8"))
    assert list(written) == ["param", "endpoint", "fetched", "records"]
    assert written["param"] == "folder", "what a folder's code is on a leaf"
    assert written["endpoint"] == "catalogue/toc/xml"
    assert written["fetched"] == "2026-10-27T12:00:00Z"
    assert all(list(record) == ["code", "title", "parent"] for record in written["records"])
    packaged = PackagedList.model_validate(written)
    assert packaged.parse(Folder, source="eurostat") == toc.folders
    info = script.folder_info(toc)
    assert (info.name, info.kind) == (FOLDERS, "folder")
    assert info.creation_date == toc.creation_date
    assert info.count == len(toc.folders)


def test_folder_list_writes_the_packaged_folders_again_unchanged(tmp_path: Path) -> None:
    """The package's ``folders.json``, read into its folders and written again with its own
    ``fetched``, is the same file byte for byte, without a request."""
    committed = (REFERENCE / "folders.json").read_bytes()
    packaged = PackagedList.model_validate_json(committed)
    folders = packaged.parse(Folder, source="eurostat")
    toc = script.Toc(creation_date=None, leaves=[], folders=folders)
    script.folder_list(toc, packaged.fetched).write(tmp_path / "folders.json")
    assert (tmp_path / "folders.json").read_bytes() == committed


def test_the_packaged_folders_and_leaves_are_of_one_answer() -> None:
    """Both lists come from one download of the TOC, so each leaf stands in a folder that
    ``folders.json`` holds, as each folder below the top does, and both name the same release
    and the same fetch."""
    codes = {folder.code for folder in params.folders()}
    assert {leaf.folder for leaf in params.datasets()} <= codes
    assert {folder.parent for folder in params.folders()} <= codes | {None}
    infos = params.list_info()
    assert infos[FOLDERS].creation_date == infos[params.TOC].creation_date is not None
    assert params.packaged(FOLDERS).fetched == params.packaged(params.TOC).fetched


def test_codelist_list_keeps_upstream_order_and_labels() -> None:
    payload, codelist = statinfo()
    packaged = script.codelist_list(codelist, FETCHED)
    assert packaged.param == "statinfo"
    assert packaged.endpoint == "sdmx/2.1/codelist/ESTAT/STATINFO"
    assert packaged.fetched == FETCHED
    assert [record["code"] for record in packaged.records] == payload["category"]["index"]
    assert all(
        record["label"] == payload["category"]["label"][record["code"]]
        for record in packaged.records
    )
    assert packaged.parse(Code, source="eurostat") == codelist.codes()


def test_codelist_info_reads_the_release_identifiers() -> None:
    payload, codelist = statinfo()
    info = script.codelist_info(codelist)
    assert info.name == "statinfo"
    assert info.kind == "codelist"
    assert info.id == payload["extension"]["id"] == "STATINFO"
    assert info.label == payload["label"]
    assert info.version == payload["extension"]["version"]
    assert info.last_updated is not None
    assert datetime.fromisoformat(info.last_updated).utcoffset() is not None
    assert info.count == len(payload["category"]["index"])
    assert info.dump_upstream()["LAST_UPDATED"] == info.last_updated


def test_the_codelist_fetch_packages_the_answer_and_keeps_its_record(
    respx_mock: respx.MockRouter,
) -> None:
    """STATINFO's declared fetch: one request, the finished list of its codes, and its
    record for ``lists.json`` kept for the declaration's ``after``."""
    route = serve_statinfo(respx_mock)
    script.RUN.start(samples=False)
    packaged = sync(LISTED["statinfo"].fetch)()
    assert sent_urls(route) == [f"{STATINFO_URL}?format=JSON&lang=en"]
    _, codelist = statinfo()
    assert isinstance(packaged, PackagedList)
    assert (packaged.endpoint, packaged.param) == ("sdmx/2.1/codelist/ESTAT/STATINFO", "statinfo")
    assert packaged.parse(Code, source="eurostat") == codelist.codes()
    assert script.RUN.infos == {"statinfo": script.codelist_info(codelist)}
    assert script.RUN.pending == [], "no sample outside a --samples run"
    script.RUN.start(samples=False)


def test_a_codelist_is_fetched_on_its_base_with_its_dimension(
    monkeypatch: pytest.MonkeyPatch, respx_mock: respx.MockRouter
) -> None:
    """The fetch asks ``params.CODELISTS`` for a codelist's base and dimension: with
    STATINFO's origin moved to the Comext base and another dimension, the request goes to
    the Comext base and the list records its full URL and that dimension."""
    url = f"{COMEXT_BASE_URL}/sdmx/2.1/codelist/ESTAT/STATINFO"
    route = serve_statinfo(respx_mock, url)
    moved = params.CodelistOrigin(COMEXT_BASE_URL, "indicators")
    monkeypatch.setattr(params, "CODELISTS", {"STATINFO": moved})
    script.RUN.start(samples=False)
    written = sync(script.fetch_codelist)("STATINFO")
    script.RUN.start(samples=False)
    assert sent_urls(route) == [f"{url}?format=JSON&lang=en"]
    assert written.endpoint == url
    assert written.param == "indicators"


def test_the_dataflow_fetch_packages_the_comext_list_and_keeps_its_record(
    replay_fixture: ReplayFixture,
) -> None:
    """The list of the Comext base's dataflows: one request through
    ``api.sdmx.dataflow_query_json``, its dataflows packaged as Eurostat sent them, under
    its names, and its record for ``lists.json``, the collection's ``updated`` as printed."""
    route = replay_fixture("dataflow_query", "comext_all")
    body = recorded_dataflows()
    script.RUN.start(samples=False)
    before = datetime.now(UTC)
    packaged = sync(LISTED[DATAFLOWS].fetch)()
    assert sent_urls(route) == [f"{DATAFLOWS_URL}?format=JSON"]
    assert isinstance(packaged, PackagedList)
    assert (packaged.endpoint, packaged.param) == (DATAFLOWS_URL, "datasetCode")
    assert packaged.records == body["link"]["item"], "the dataflows as Eurostat sent them"
    assert_time_between(packaged.fetched, before, datetime.now(UTC))
    flows = packaged.parse(Dataflow, source="eurostat")
    assert [flow.record().id for flow in flows][:2] == ["DS-059358", "DS-059359"]
    info = script.RUN.infos[DATAFLOWS]
    assert info.dump_upstream() == {
        "name": DATAFLOWS,
        "kind": "dataflow",
        "id": None,
        "label": None,
        "version": None,
        "LAST_UPDATED": None,
        "creationDate": None,
        "updated": body["updated"],
        "Prepared": None,
        "count": len(body["link"]["item"]),
    }
    assert info.count == 11
    script.RUN.start(samples=False)


def test_only_the_comext_list_writes_its_file_its_record_and_its_row(
    copied_package: Path, replay_fixture: ReplayFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--only comext_dataflows``, offline: one request, the list's file, its record in
    ``lists.json`` and its provenance row, every other file, record and row kept. The route
    replays the recorded answer. The same body, handed to core's ``parse`` straight for the
    record expected, is an input of the test, not an answer from Eurostat."""
    replay_fixture("dataflow_query", "comext_all")
    before = files_of(copied_package)
    index_before = json.loads(before["lists.json"])
    rows_before = readme_rows(copied_package)
    assert script.main(["--only", DATAFLOWS]) == 0
    assert "requests sent: 1; quota left: not reported" in capsys.readouterr().out
    after = files_of(copied_package)
    changed = sorted(name for name in after if after[name] != before.get(name))
    assert changed == ["README.md", f"{DATAFLOWS}.json", "lists.json"]
    flows = PackagedList.model_validate_json(after[f"{DATAFLOWS}.json"])
    assert flows.records == recorded_dataflows()["link"]["item"]
    index = json.loads(after["lists.json"])
    assert [entry["name"] for entry in index["lists"]] == list(params.PACKAGED_LISTS)
    collection = parse(
        DataflowCollection, recorded_dataflows(), source="eurostat", endpoint="dataflowQuery"
    )
    for old, new in zip(index_before["lists"], index["lists"], strict=True):
        if old["name"] == DATAFLOWS:
            assert new == script.dataflow_info(collection).dump_upstream()
        else:
            assert new == old, f"{old['name']} kept as committed"
    rows = readme_rows(copied_package)
    assert list(rows) == list(rows_before)
    assert rows[f"{DATAFLOWS}.json"] == (
        f"| `{DATAFLOWS}.json` | `{DATAFLOWS_URL}` | {flows.fetched:%Y-%m-%dT%H:%M:%SZ} |"
    )


def test_a_run_sends_one_request_per_answer_at_most() -> None:
    """Twenty-two requests a run (https://github.com/xippios/sdk-eurostat/issues/168), each sent
    once, which the frame's single attempt and the script's cap hold. The folders are the one list
    without a request of its own: they come with the leaves, in the TOC's one answer."""
    assert script.OF_THE_TOC == (params.TOC, params.FOLDERS)
    answers = [name for name in LISTED if name != params.FOLDERS]
    assert script.MOST_REQUESTS == len(answers) == 22


@pytest.mark.parametrize(
    "argv",
    [["--only", "toc"], ["--only", "folders"], ["--only=toc"], ["--only", "folders", "toc"]],
)
def test_only_the_toc_writes_its_leaves_and_its_folders_from_one_request(
    copied_package: Path,
    respx_mock: respx.MockRouter,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
) -> None:
    """``--only toc``, offline: one request, whose answer gives ``toc.json`` and
    ``folders.json``, their records in ``lists.json`` and their rows, every other file, record
    and row kept as committed. Naming either list refreshes both, since a leaf names its folder
    by its code, and the run needs no ``folders.json`` before it, as the first one had none.
    The route serves the TOC sample (conventions §10, kind 3). The same sample, handed to
    ``read_toc`` straight for the leaves, the folders and the two records expected, is an input
    of the test, not an answer from Eurostat."""
    route = serve_toc(respx_mock)
    (copied_package / "folders.json").unlink(missing_ok=True)
    before = files_of(copied_package)
    index_before = {info["name"]: info for info in json.loads(before["lists.json"])["lists"]}
    rows_before = readme_rows(copied_package)
    assert script.main(argv) == 0
    assert sent_urls(route) == [TOC_URL]
    assert "requests sent: 1; quota left: not reported" in capsys.readouterr().out
    after = files_of(copied_package)
    changed = sorted(name for name in after if after[name] != before.get(name))
    assert changed == ["README.md", "folders.json", "lists.json", "toc.json"]
    expected = script.read_toc(TOC_SAMPLE)
    toc = PackagedList.model_validate_json(after["toc.json"])
    folders = PackagedList.model_validate_json(after["folders.json"])
    assert toc.parse(Dataset, source="eurostat") == expected.leaves
    assert folders.parse(Folder, source="eurostat") == expected.folders
    assert folders.fetched == toc.fetched, "one answer"
    index = {info["name"]: info for info in json.loads(after["lists.json"])["lists"]}
    assert list(index) == list(params.PACKAGED_LISTS)
    assert index["toc"] == script.toc_info(expected).dump_upstream()
    assert index[FOLDERS] == script.folder_info(expected).dump_upstream()
    others = set(params.PACKAGED_LISTS) - set(script.OF_THE_TOC)
    assert {name: index[name] for name in others} == {name: index_before[name] for name in others}
    rows = readme_rows(copied_package)
    assert list(rows) == [f"{name}.json" for name in params.PACKAGED_LISTS]
    for name in others:
        assert rows[f"{name}.json"] == rows_before[f"{name}.json"], f"{name} kept as committed"
    for name in script.OF_THE_TOC:
        assert rows[f"{name}.json"] == (
            f"| `{name}.json` | `catalogue/toc/xml` | {toc.fetched:%Y-%m-%dT%H:%M:%SZ} |"
        )


def test_the_folders_are_fetched_with_the_toc_alone(respx_mock: respx.MockRouter) -> None:
    """The folders' declared fetch sends nothing: it reads the TOC that the run fetched before
    it, and stops the run where there is none. The route serves the TOC sample (conventions
    §10, kind 3). The same sample, handed to ``read_toc`` straight for the folders expected, is
    an input of the test, not an answer from Eurostat."""
    script.RUN.start(samples=False)
    with pytest.raises(SystemExit, match=r"cut from the table of contents .* Nothing was written"):
        sync(LISTED[FOLDERS].fetch)()
    assert not respx_mock.calls
    route = serve_toc(respx_mock)
    toc = sync(LISTED[params.TOC].fetch)()
    folders = sync(LISTED[FOLDERS].fetch)()
    script.RUN.start(samples=False)
    assert route.call_count == 1
    assert isinstance(toc, PackagedList)
    assert isinstance(folders, PackagedList)
    assert folders.parse(Folder, source="eurostat") == script.read_toc(TOC_SAMPLE).folders
    assert folders.fetched == toc.fetched


def tree(wrapper: str) -> SdmxStructure:
    """The structures of a sample of the navigation tree, read as the wrapper reads them. The
    sample, handed to the reader straight, is an input of the test, not an answer from
    Eurostat."""
    fixture = load_fixture(ROOT / "tests" / "fixtures" / wrapper / "all.json")
    return read_structure(fixture.response.content, endpoint=wrapper)


def test_read_categories_reads_each_scheme_before_its_categories() -> None:
    """English names, the tree that the scheme's annotation names and the link to the page
    that explains a category; the sample holds a scheme of each tree by themes."""
    rows = script.read_categories(tree("category_scheme_query"))
    at = {row.id: index for index, row in enumerate(rows) if row.category is None}
    assert set(at) == {"agric", "external", "t_agric", "t_external"}
    assert rows[at["agric"]] == SchemeCategory(
        category_scheme="agric",
        id="agric",
        label="Agriculture, forestry and fisheries",
        dissemination_perspective_id="ALL_DATA",
    )
    assert {row.dissemination_perspective_id for row in rows if row.id.startswith("t_")} == {"T"}
    of_agric = [index for index, row in enumerate(rows) if row.category_scheme == "agric"]
    assert of_agric == list(range(at["agric"], at["agric"] + len(of_agric)))
    under = [rows[index].category for index in of_agric]
    assert under[:2] == [None, "agr"]
    assert "agr.apro_anip.apro_mk" in under
    assert any((row.esms_html or "").startswith("https://") for row in rows)


def test_read_categorisations_reads_what_stands_in_a_category() -> None:
    """A dataset, a table under its dataset, an extraction and a link, each with what tells it
    from the others."""
    rows = script.read_categorisations(tree("categorisation_query"))
    by_source: dict[str, list[Categorisation]] = {}
    for row in rows:
        by_source.setdefault(row.source, []).append(row)
    assert by_source["APRO_MK_COLA"] == [
        Categorisation(
            source="APRO_MK_COLA",
            category_scheme="agric",
            category="agr.apro_anip.apro_mk",
            dissemination_object_type="DATASET",
            dissemination_perspective_id="ALL_DATA",
            dissemination_primary_location=True,
        )
    ]
    farms = {row.category_scheme: row for row in by_source["TAG00041"]}
    assert farms["agric"].dissemination_parent_id == "APRO_MK_FARM"
    assert farms["agric"].dissemination_primary_location is False
    assert farms["t_agric"].dissemination_primary_location is True
    balance = by_source["NRG_BAL_S$DV_650"][0]
    assert balance.dissemination_object_type == "EXTRACTION"
    assert balance.dissemination_parent_id == "NRG_BAL_S"
    assert balance.external_url is not None
    (trade,) = [row for row in rows if row.external_code == "DS-045409"]
    assert (trade.source, trade.dissemination_object_type) == (
        "DISSCHAIN_EXTERNAL_LINK",
        "EXTERNAL_LINK",
    )
    assert trade.label == "EU trade since 1988 by HS2-4-6 and CN8"
    assert trade.external_url is not None


def test_a_name_that_eurostat_leaves_out_is_none() -> None:
    """Eurostat prints a placeholder for a name it does not give, which is no title."""
    structure = tree("categorisation_query")
    assert script.NO_NAME in {place.name.get("en") for place in structure.categorisations}
    rows = script.read_categorisations(structure)
    assert {row.dissemination_object_type for row in rows if row.label} == {"EXTERNAL_LINK"}
    assert script.NO_NAME not in {row.label for row in rows}


def test_the_samples_of_the_tree_join_by_the_category() -> None:
    """``category`` reads the same in both lists, but for the category that the sample's
    placed tables name and no scheme holds."""
    categories = script.read_categories(tree("category_scheme_query"))
    places = script.read_categorisations(tree("categorisation_query"))
    held = {(row.category_scheme, row.category) for row in categories}
    placed = {(row.category_scheme, row.category) for row in places}
    assert placed - held == {("t_external", "t_ext_go_lti.t_ext_go_lti_ext")}


@pytest.mark.parametrize(
    ("name", "wrapper", "path", "kind"),
    [
        (CATEGORIES, "category_scheme_query", CATEGORIES_PATH, "category"),
        (CATEGORISATIONS, "categorisation_query", CATEGORISATIONS_PATH, "categorisation"),
    ],
)
def test_the_tree_s_fetch_packages_its_rows_and_keeps_its_record(
    replay_fixture: ReplayFixture, name: str, wrapper: str, path: str, kind: str
) -> None:
    """One request each through its wrapper: the rows with the members they have a value for,
    none ``null``, and the answer's ``Prepared`` as printed for ``lists.json``."""
    route = replay_fixture(wrapper, "all")
    script.RUN.start(samples=False)
    before = datetime.now(UTC)
    packaged = sync(LISTED[name].fetch)()
    assert_time_between(packaged.fetched, before, datetime.now(UTC))
    assert sent_urls(route) == [f"{BASE_URL}/{path}"]
    assert (packaged.endpoint, packaged.param) == (path, kind)
    model: type[SchemeCategory] | type[Categorisation] = (
        SchemeCategory if name == CATEGORIES else Categorisation
    )
    structure = tree(wrapper)
    assert packaged.parse(model, source="eurostat") == getattr(script, f"read_{name}")(structure)
    assert all(None not in record.values() for record in packaged.records)
    info = script.RUN.infos[name]
    script.RUN.start(samples=False)
    assert (info.name, info.kind, info.count) == (name, kind, len(packaged.records))
    assert info.prepared == structure.prepared is not None


@pytest.mark.parametrize(
    "argv",
    [
        ["--only", "categories"],
        ["--only", "categorisations"],
        ["--only=categories"],
        ["--only", "categorisations", "categories"],
    ],
)
def test_only_the_tree_writes_both_its_lists_from_two_requests(
    copied_package: Path,
    replay_fixture: ReplayFixture,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
) -> None:
    """Offline: naming either list refreshes both, since a categorisation names its category by
    the ids that the other file holds, and the run needs neither file before it, as the first
    one had none. Every other file, record and row is kept."""
    schemes = replay_fixture("category_scheme_query", "all")
    places = replay_fixture("categorisation_query", "all")
    for name in script.OF_THE_TREE:
        (copied_package / f"{name}.json").unlink(missing_ok=True)
    before = files_of(copied_package)
    index_before = {info["name"]: info for info in json.loads(before["lists.json"])["lists"]}
    rows_before = readme_rows(copied_package)
    assert script.main(argv) == 0
    assert (schemes.call_count, places.call_count) == (1, 1)
    assert "requests sent: 2; quota left: not reported" in capsys.readouterr().out
    after = files_of(copied_package)
    changed = sorted(name for name in after if after[name] != before.get(name))
    assert changed == ["README.md", "categories.json", "categorisations.json", "lists.json"]
    index = {info["name"]: info for info in json.loads(after["lists.json"])["lists"]}
    assert list(index) == list(params.PACKAGED_LISTS)
    rows = readme_rows(copied_package)
    assert list(rows) == [f"{name}.json" for name in params.PACKAGED_LISTS]
    for name in params.PACKAGED_LISTS:
        if name not in script.OF_THE_TREE:
            assert index[name] == index_before[name], f"{name} kept as committed"
            assert rows[f"{name}.json"] == rows_before[f"{name}.json"]
    for name, path in ((CATEGORIES, CATEGORIES_PATH), (CATEGORISATIONS, CATEGORISATIONS_PATH)):
        packaged = PackagedList.model_validate_json(after[f"{name}.json"])
        assert index[name]["count"] == len(packaged.records)
        assert index[name]["Prepared"]
        assert rows[f"{name}.json"] == (
            f"| `{name}.json` | `{path}` | {packaged.fetched:%Y-%m-%dT%H:%M:%SZ} |"
        )


@pytest.mark.parametrize(
    ("path", "other", "refusal"),
    [
        (CATEGORIES_PATH, "categorisation_query", "holds no category scheme"),
        (CATEGORISATIONS_PATH, "category_scheme_query", "holds no categorisation"),
    ],
)
def test_an_answer_without_the_tree_writes_nothing(
    copied_package: Path,
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    path: str,
    other: str,
    refusal: str,
) -> None:
    """NOT RECORDED: a message that holds no structure, composed of the root element alone that
    the user guide's SDMX 2.1 page (``sdmx2.1.md``) prints and the recorded structure messages
    have (conventions §10, kind 2). An answer without a row would empty the copy, so the run
    stops."""
    replay_fixture(other, "all")
    message = "http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message"
    respx_mock.get(f"{BASE_URL}/{path}").mock(
        return_value=httpx.Response(200, content=f'<m:Structure xmlns:m="{message}"/>'.encode())
    )
    before = files_of(copied_package)
    with pytest.raises(SystemExit, match=rf"{refusal}\. Nothing was written\."):
        script.main(["--only", "categories"])
    assert files_of(copied_package) == before


@pytest.mark.parametrize("name", [CATEGORIES, CATEGORISATIONS])
def test_the_packaged_tree_written_again_is_unchanged(tmp_path: Path, name: str) -> None:
    """A copy read into its rows and written again with its own fetch time is the file: each
    member of a record has a field, and none is written ``null``."""
    packaged = params.packaged(name)
    rows = getattr(params, name)()
    script.tree_list(packaged.param, packaged.endpoint, rows, packaged.fetched).write(
        tmp_path / f"{name}.json"
    )
    assert (tmp_path / f"{name}.json").read_bytes() == (REFERENCE / f"{name}.json").read_bytes()


def test_the_packaged_tree_is_of_one_run() -> None:
    """The two copies are two answers of one run, minutes apart, and Eurostat's times of both
    read with their zone."""
    infos = params.list_info()
    fetched = [params.packaged(name).fetched for name in script.OF_THE_TREE]
    assert timedelta(0) <= fetched[1] - fetched[0] < timedelta(minutes=10)
    for name in script.OF_THE_TREE:
        prepared = infos[name].prepared
        assert prepared is not None
        assert datetime.fromisoformat(prepared).utcoffset() is not None


def test_a_request_past_the_run_s_most_is_refused_before_it_is_sent(
    copied_package: Path,
    respx_mock: respx.MockRouter,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """With a cap of one request, ``--only toc statinfo`` sends the TOC's and refuses the
    codelist's before it is sent: the run stops, writes nothing and reports one request,
    and the client's configuration is back after it."""
    toc_route = serve_toc(respx_mock)
    codelist_route = serve_statinfo(respx_mock)
    monkeypatch.setattr(script, "MOST_REQUESTS", 1)
    before = files_of(copied_package)
    configured = client.config
    with pytest.raises(InvalidRequestError, match=r"A run sends at most 1 requests") as raised:
        script.main(["--only", "toc", "statinfo"])
    assert "Nothing was written." in str(raised.value)
    assert toc_route.call_count == 1
    assert codelist_route.call_count == 0, "refused before it was sent"
    assert files_of(copied_package) == before
    assert "requests sent: 1; quota left: not reported" in capsys.readouterr().out
    assert client.config is configured


def test_samples_are_listed_with_their_provenance() -> None:
    readme = (SAMPLES / "README.md").read_text(encoding="utf-8")
    for sample in (TOC_SAMPLE, TOC_SAMPLE_WITHOUT_VALUES, CODELIST_SAMPLE):
        assert f"| `{sample.relative_to(SAMPLES)}` |" in readme
        assert sample.stat().st_size < 256 * 1024
    for sample in (TOC_SAMPLE, TOC_SAMPLE_WITHOUT_VALUES):
        assert (
            sample.read_text(encoding="utf-8")
            .splitlines()[1]
            .startswith("<!-- Cut by scripts/refresh_reference.py")
        )


def test_samples_option_cuts_every_toc_sample() -> None:
    """Each sample under ``toc/`` is one that ``--samples`` cuts, so a run with it writes
    its row again and never leaves a sample without one."""
    cut = {f"{folder}.xml" for folder in script.TOC_SAMPLES}
    assert cut == {path.name for path in (SAMPLES / "toc").iterdir()}


def test_samples_readme_keeps_the_rows_the_script_does_not_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``--samples`` writes its samples and rewrites the rows of the kinds it cuts
    (``toc/``, ``codelist/``) and keeps the others, the ``sdmx-csv/`` and ``json-stat/``
    bodies of the recorded ``dataQuery`` exchanges; the committed README is what the script
    writes. The new sample's text is an input of the test, not an answer from Eurostat."""
    committed = (SAMPLES / "README.md").read_text(encoding="utf-8")
    assert committed.startswith(script.SAMPLES_README)
    rows = [line for line in committed.splitlines() if line.startswith("| `")]
    kept = [line for line in rows if line.startswith(("| `sdmx-csv/", "| `json-stat/"))]
    recorded = [path for kind in ("sdmx-csv", "json-stat") for path in (SAMPLES / kind).glob("*")]
    assert len(kept) == len(recorded), "one row per sample"
    (tmp_path / "README.md").write_text(committed, encoding="utf-8")
    monkeypatch.setattr(script, "SAMPLES", tmp_path)
    toc_row = "| `toc/apro_mk.xml` | a new run's row |"
    sample = script.Sample(tmp_path / "toc" / "apro_mk.xml", "<tree/>\n", toc_row)
    script.write_samples([sample])
    written = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert written == script.SAMPLES_README + "".join(f"{line}\n" for line in [toc_row, *kept])
    assert sample.path.read_text(encoding="utf-8") == "<tree/>\n"


def test_a_samples_run_keeps_the_codelist_answer_as_decoded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, respx_mock: respx.MockRouter
) -> None:
    """In a ``--samples`` run the client keeps the sampled codelist's body as it came, so the
    sample is the answer whole, written again as compact JSON, from the same request; the
    client's configuration is back after the run."""
    route = serve_statinfo(respx_mock)
    monkeypatch.setattr(script, "SAMPLES", tmp_path)
    configured = client.config
    script.RUN.start(samples=True)
    try:
        with script.sampling(client):
            sync(script.fetch_codelist)("STATINFO")
        (cut,) = script.RUN.pending
        sample = cut()
    finally:
        script.RUN.start(samples=False)
    assert client.config is configured
    assert route.call_count == 1, "the sample costs no request of its own"
    payload, _ = statinfo()
    assert sample.path == tmp_path / "codelist" / "statinfo.json"
    assert json.loads(sample.text) == payload
    assert sample.text == CODELIST_SAMPLE.read_text(encoding="utf-8"), "as it was cut"
    assert sample.row.startswith(
        f"| `codelist/statinfo.json` | `{payload['extension']['version']}` (version) | "
        f"{STATINFO_URL}?format=JSON&lang=en | {CODELIST_SAMPLE.stat().st_size} | "
    )


def test_every_packaged_list_is_indexed() -> None:
    """``lists.json`` is plain JSON with keys of its own, no packaged list: it names no
    upstream operation; every packaged list has one record in it."""
    raw = json.loads((REFERENCE / "lists.json").read_text(encoding="utf-8"))
    assert list(raw) == ["fetched", "lists"]
    index = params.index()
    assert index.fetched == datetime.fromisoformat(raw["fetched"])
    infos = params.list_info()
    assert list(infos) == list(params.PACKAGED_LISTS)
    for name, info in infos.items():
        packaged = PackagedList.load(params.PACKAGE, name)
        assert len(packaged.records) == info.count
        assert packaged.fetched <= index.fetched + timedelta(seconds=5)
    assert {info.id for info in infos.values() if info.kind == "codelist"} == set(params.CODELISTS)
    flows = infos[params.COMEXT_DATAFLOWS]
    assert flows.kind == "dataflow"
    assert flows.updated is not None
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{4}", flows.updated)
    stems = sorted(path.stem for path in REFERENCE.glob("*.json"))
    assert stems == sorted([params.INDEX, *params.PACKAGED_LISTS])
    readme = (REFERENCE / "README.md").read_text(encoding="utf-8")
    assert "| `lists.json` |" not in readme, "a derived index has no origin row"
    assert all(f"| `{name}.json` |" in readme for name in params.PACKAGED_LISTS)


@pytest.mark.parametrize("option", ["--render-only", "--render"])
def test_render_only_writes_the_committed_rows_and_no_enums(
    copied_package: Path, option: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--render`` is ``--render-only`` as the frame's parser reads an abbreviation: the frame
    writes the provenance rows from the packaged files, sends nothing, writes no ``enums.py``
    and calls no ``after``, so every file stays as committed."""
    before = files_of(copied_package)
    assert script.main([option]) == 0
    out = capsys.readouterr().out
    assert "requests sent" not in out, "the frame fetched nothing"
    assert "enums.py: left alone, no list declares an enum" in out
    assert files_of(copied_package) == before
    assert not (copied_package.parent / "enums.py").exists()


def test_only_two_lists_writes_their_files_their_records_and_their_rows(
    copied_package: Path, respx_mock: respx.MockRouter
) -> None:
    """``--only toc statinfo``, offline: ``getTocXml`` downloads the TOC sample and
    ``codeListQuery`` answers the STATINFO sample. The frame writes both files and their
    rows, the TOC's folders with them, and the script's ``after`` their records in
    ``lists.json``, every other file, record and row kept as committed, and the index's
    ``fetched`` the latest of all. The routes serve both samples (conventions §10, kind 3). The
    same TOC sample, handed to ``read_toc`` straight for the leaves and for the TOC's and the
    folders' records expected, is an input of the test, not an answer from Eurostat."""
    toc_route = serve_toc(respx_mock)
    codelist_route = serve_statinfo(respx_mock)
    before = files_of(copied_package)
    index_before = json.loads(before["lists.json"])
    rows_before = readme_rows(copied_package)
    assert script.main(["--only", "toc", "statinfo"]) == 0

    assert sent_urls(toc_route) == [TOC_URL]
    assert sent_urls(codelist_route) == [f"{STATINFO_URL}?format=JSON&lang=en"]
    after = files_of(copied_package)
    changed = sorted(name for name in after if after[name] != before.get(name))
    assert changed == [
        "README.md",
        "folders.json",
        "lists.json",
        "statinfo.json",
        "toc.json",
    ]
    expected = script.read_toc(TOC_SAMPLE)
    toc = PackagedList.model_validate_json(after["toc.json"])
    assert (toc.param, toc.endpoint) == ("datasetCode", "catalogue/toc/xml")
    assert toc.parse(Dataset, source="eurostat") == expected.leaves
    _, codelist = statinfo()
    codes = PackagedList.model_validate_json(after["statinfo.json"])
    assert codes.endpoint == "sdmx/2.1/codelist/ESTAT/STATINFO"
    assert codes.parse(Code, source="eurostat") == codelist.codes()
    index = json.loads(after["lists.json"])
    assert [entry["name"] for entry in index["lists"]] == list(params.PACKAGED_LISTS)
    for old, new in zip(index_before["lists"], index["lists"], strict=True):
        if old["name"] == "toc":
            assert new == script.toc_info(expected).dump_upstream()
        elif old["name"] == "statinfo":
            assert new == script.codelist_info(codelist).dump_upstream()
        elif old["name"] == FOLDERS:
            assert new == script.folder_info(expected).dump_upstream()
        else:
            assert new == old, f"{old['name']} kept as committed"
    latest = max(datetime.fromisoformat(index_before["fetched"]), toc.fetched, codes.fetched)
    assert datetime.fromisoformat(index["fetched"]) == latest
    rows = readme_rows(copied_package)
    assert list(rows) == list(rows_before)
    for name, row in rows.items():
        if name in ("toc.json", "folders.json"):
            assert row == f"| `{name}` | `catalogue/toc/xml` | {toc.fetched:%Y-%m-%dT%H:%M:%SZ} |"
        elif name == "statinfo.json":
            assert row == (
                "| `statinfo.json` | `sdmx/2.1/codelist/ESTAT/STATINFO` | "
                f"{codes.fetched:%Y-%m-%dT%H:%M:%SZ} |"
            )
        else:
            assert row == rows_before[name], f"{name} kept as committed"


def test_a_failed_fetch_writes_nothing_and_reports_the_requests_sent(
    copied_package: Path, respx_mock: respx.MockRouter, capsys: pytest.CaptureFixture[str]
) -> None:
    """A 5xx spends no second request of upstream's fair use: the frame sends each request
    once, writes nothing when one fails, the index neither, and prints the requests it
    sent; the client's own configuration is back after the run."""
    route = serve_unavailable(respx_mock, STATINFO_URL)
    before = files_of(copied_package)
    configured = client.config
    with pytest.raises(XippiosError):
        script.main(["--only", "statinfo"])
    assert route.call_count == 1, "one attempt, no retry"
    assert files_of(copied_package) == before
    assert "requests sent: 1; quota left: not reported" in capsys.readouterr().out
    assert client.config is configured


def test_a_failed_samples_run_writes_no_sample(
    copied_package: Path, tmp_path: Path, respx_mock: respx.MockRouter
) -> None:
    """``--samples`` cuts the TOC's samples while its answer is at hand and writes them
    after the last list: the TOC arrives, the first codelist after it fails, and no sample,
    no README of the samples and no packaged file is written."""
    serve_toc(respx_mock)
    serve_unavailable(respx_mock, FREQ_URL)
    before = files_of(copied_package)
    with pytest.raises(XippiosError):
        script.main(["--samples"])
    assert not (tmp_path / "files").exists(), "no sample written before the last fetch"
    assert files_of(copied_package) == before
    assert script.RUN.pending == [], "the run's samples forgotten after it"
    assert script.RUN.kept() is None, "the kept TOC removed after the run"


@pytest.mark.parametrize(
    "argv", [["--samples", "--only", "statinfo"], ["--render-only", "--samples"]]
)
def test_samples_takes_no_other_option(
    copied_package: Path, respx_mock: respx.MockRouter, argv: list[str]
) -> None:
    before = files_of(copied_package)
    with pytest.raises(SystemExit, match=r"--samples cuts the samples from a run of every list"):
        script.main(argv)
    assert not respx_mock.calls
    assert files_of(copied_package) == before


def test_only_refuses_an_unknown_name_before_any_request(
    copied_package: Path, respx_mock: respx.MockRouter
) -> None:
    """``--only`` takes a list's file name, as the frame's declaration names the lists:
    a codelist's id as upstream writes it is no such name."""
    before = files_of(copied_package)
    with pytest.raises(SystemExit, match=r"--only: no list nace_r2, GEO in toc, freq, geo"):
        script.main(["--only", "nace_r2", "GEO", "geo"])
    assert not respx_mock.calls
    assert files_of(copied_package) == before


def test_the_trade_codelists_follow_the_prodcom_lists_in_the_index() -> None:
    """The three lists of the trade datasets were added with ``--only``: the index and the
    README list them after the Prodcom lists, in ``params.CODELISTS``' order, and the
    Comext base's list of dataflows, the TOC's folders and the navigation tree's two lists
    after them, the last added."""
    names = [info.name for info in params.index().lists]
    last = [DATAFLOWS, FOLDERS, CATEGORIES, CATEGORISATIONS]
    assert names[-4:] == last
    assert list(readme_rows(REFERENCE))[-4:] == [f"{name}.json" for name in last]
    names, rows = names[:-4], list(readme_rows(REFERENCE))[:-4]
    assert names[-6:] == [
        "cxt_prodcom2_sold",
        "cxt_prodcom2_total",
        "cxt_indicators",
        "cxt_nc",
        "cxt_free_iso",
        "cxt_eu_flux",
    ]
    assert rows[-3:] == [
        "cxt_nc.json",
        "cxt_free_iso.json",
        "cxt_eu_flux.json",
    ]


def test_codelist_endpoint_is_the_path_on_the_main_base_and_the_url_on_comext() -> None:
    assert script.codelist_endpoint("GEO") == "sdmx/2.1/codelist/ESTAT/GEO"
    assert script.codelist_endpoint("CXT_PRODCOM2_SOLD") == (
        "https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/codelist/ESTAT/"
        "CXT_PRODCOM2_SOLD"
    )


@pytest.mark.parametrize(
    ("resource_id", "param"),
    [
        ("CXT_PRODCOM2_SOLD", "product"),
        ("CXT_PRODCOM2_TOTAL", "product"),
        ("CXT_INDICATORS", "indicators"),
        ("CXT_NC", "product"),
        ("CXT_FREE_ISO", "reporter"),
        ("CXT_EU_FLUX", "flow"),
    ],
)
def test_comext_codelists_are_packaged_with_their_url_and_dimension(
    resource_id: str, param: str
) -> None:
    """The six Comext codelists' files: ``endpoint`` the full URL on the Comext base,
    ``param`` the dimension the Statistics API takes, the first in the data structure's
    order for CXT_FREE_ISO, which feeds ``partner`` too
    (https://github.com/xippios/sdk-eurostat/pull/14)."""
    assert params.CODELISTS[resource_id] == params.CodelistOrigin(COMEXT_BASE_URL, param)
    packaged = PackagedList.load(params.PACKAGE, resource_id.lower())
    assert packaged.endpoint == f"{COMEXT_BASE_URL}/sdmx/2.1/codelist/ESTAT/{resource_id}"
    assert packaged.param == param
    readme = (REFERENCE / "README.md").read_text(encoding="utf-8")
    assert f"| `{resource_id.lower()}.json` | `{packaged.endpoint}` |" in readme
    assert params.list_info()[resource_id.lower()].id == resource_id
