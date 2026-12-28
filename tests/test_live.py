"""Live smoke tests, one per task, skipped unless XIPPIOS_LIVE_TESTS=1 (conventions §10).

``/add-endpoint`` adds them.

``get_data`` has one per dataset chosen when the package started
(https://github.com/xippios/sdk-eurostat/pull/1), each the small slice its fixture holds:
``apro_mk_cola`` (milk collection), ``apro_cpnh1`` (crop production) and
``ef_m_farmleg`` (farm indicators by legal status), Austria, two periods.
The list tasks answer from the packaged lists, so theirs check upstream's side: that the
answers ``scripts/refresh_reference.py`` packages still read as it reads them, through
the script's own functions; ``list_datasets``'s reads the start of the table of contents
only (its test says why) and stands for ``list_folders`` too, whose folders come from the
same answer, ``list_codes``'s fetches the STATINFO codelist through the
script's declared fetch. ``list_codes`` has one more for what it asks of Eurostat itself, a
codelist that the package does not carry, NA_ITEM, with French labels.
``download_dataset``'s downloads the slice its fixture holds, apro_mk_cola for Austria in
thousand tonnes, 2022 and 2023, to a temporary file with ``format="SDMX-CSV"`` and
``compressed=True`` and reads it with ``parse_sdmx_csv``, the live parser test of the file
kind ``sdmx-csv`` (sdk-core ADR-0020 decision 6). It downloads the slice once more with
``format="JSON"``, plain by Eurostat's default, read with ``parse_json_stat``, the live
parser test of the file kind ``json-stat``, and once with every setting at Eurostat's
default, SDMX-ML 2.1 Generic, the nightly's check of the form that the task asks for when
it is given none.
``get_data`` has one more on the Comext base, the smallest slice of the Prodcom dataset
``DS-059358`` (Austria, one product, the latest period), which is also the nightly's
check that the Comext base answers. ``get_dataset_structure`` reads apro_mk_cola's structure
on the main base, one request, and ``list_dataset_codes`` the indicators that DS-059358
holds on the Comext base, two requests, labelled from the package's copy of CXT_INDICATORS:
the live parser tests of SDMX-ML on both bases. ``list_categories``'s fetches the category
schemes, about 1.6 MB, through the script's fetch, and ``list_categorisations``'s reads the
start of the categorisations' 24 MB only, as ``list_datasets``'s does.

Core's nightly comparison, collected by the star import below, compares each of the
eighteen packaged codelists, declared in ``LIVE_LISTS``, with the codelist that
``codeListQuery`` serves now, through the script's declared fetch (sdk-core ADR-0055); the
table of contents and its folders stand in ``NO_LIVE_LIST`` with their reasons, and so do the
navigation tree's two lists and the Comext base's list of its dataflows, which
``test_list_dataflows_upstream_comext_list_is_current`` compares by the datasets' ids and
titles through core's ``assert_list_current``, the comparison's assertion.
The suite asks for 34 answers, eighteen by the comparison, which runs first, and sixteen by
the tests of this module, and sends 33 requests where the client's cache, which keeps an
answer for five minutes, has the second one for STATINFO. Core's testing plugin prints the run's
requests as ``requests sent by the live run: <n>``, the count that ``live.yml``'s log holds.
The tests send no key. They assert shape and release metadata, never values, which Eurostat
revises twice a day, nor which period is the latest.
"""

import importlib.util
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import pytest
from xippios.core import PackagedCodes, PackagedList, Result
from xippios.core.testing.live import *  # noqa: F403
from xippios.core.testing.live import assert_list_current

from xippios.eurostat import api, params, tasks
from xippios.eurostat._client import BASE_URL, config
from xippios.eurostat._sdmx_ml import read_structure
from xippios.eurostat.models import (
    Categorisation,
    Code,
    Cube,
    DataFormat,
    Dataset,
    DatasetCode,
    DatasetStructure,
    Lang,
    SchemeCategory,
    SdmxCsvRow,
)
from xippios.eurostat.parse import parse_json_stat, parse_sdmx_csv

pytestmark = [pytest.mark.live, pytest.mark.anyio]

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "refresh_reference.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("refresh_reference", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = load_script()


def _live_codes(resource_id: str) -> Callable[[], Awaitable[list[dict[str, Any]]]]:
    """The records of ``resource_id`` as the refresh packages them from its answer now."""

    async def fetch() -> list[dict[str, Any]]:
        packaged = await script.fetch_codelist(resource_id)
        records: list[dict[str, Any]] = packaged.records
        return records

    return fetch


LIVE_LISTS: dict[str, tuple[PackagedCodes, Callable[[], Awaitable[list[dict[str, Any]]]]]] = {
    resource_id.lower(): (
        params.packaged(resource_id.lower()).codes("code", "label"),
        _live_codes(resource_id),
    )
    for resource_id in params.CODELISTS
}
"""The eighteen packaged codelists, each compared with upstream's codelist each night by
its codes and their labels (sdk-core ADR-0055)."""
NO_LIVE_LIST: dict[str, str] = {
    params.TOC: (
        "Each leaf of the table of contents carries its dataset's lastUpdate, dataEnd and "
        "values, which change whenever Eurostat updates the data, twice a day, so a nightly "
        "comparison of it would fail every night."
    ),
    params.FOLDERS: (
        "The folders come with the leaves, in the one answer of the table of contents, about "
        "24 MB, too much to fetch every night for them alone."
    ),
    params.CATEGORIES: (
        "The tree changes between two releases: the folders of the table of contents, the "
        "same sections, differed in five of the six steps from one packaged version to the "
        "next, once within a day, so a nightly comparison would fail soon after each release. "
        "test_list_categories_upstream_schemes_still_read reads the answer each night."
    ),
    params.CATEGORISATIONS: (
        "The answer is about 24 MB, too much to fetch every night, and each dataset that "
        "Eurostat adds or moves changes it, as it changes the table of contents. "
        "test_list_categorisations_upstream_places_still_read reads its start each night."
    ),
}
NO_LIVE_LIST[params.COMEXT_DATAFLOWS] = (
    "Each dataflow nests its dataset's id under extension, which no declared code reaches, "
    "and carries the times of the dataset's last updates, which change at each update: "
    "test_list_dataflows_upstream_comext_list_is_current compares the ids and titles each "
    "night."
)
"""The table of contents, its folders, the navigation tree's two lists and the Comext base's
list of its dataflows, not compared whole: the start of the first, a leaf and the code of its
folder, is read by ``test_list_datasets_upstream_toc_still_reads``, and the last compared by
its ids and titles in ``test_list_dataflows_upstream_comext_list_is_current``."""

MOST_OF_A_START = 1 << 20
"""The most bytes a test reads of an answer whose start it wants, a megabyte: an answer whose
elements changed their names ends the test there and not after 24 MB."""


@asynccontextmanager
async def streamed(path: str) -> AsyncIterator[httpx.Response]:
    """The main base's answer to ``path`` as it arrives, one request, closed on leaving.

    Sent with a plain ``httpx`` client and the family's User-Agent, since core's client
    streams only to a file.
    """
    async with (
        httpx.AsyncClient(
            headers={"User-Agent": config.user_agent},
            timeout=httpx.Timeout(10.0, read=config.read_timeout),
        ) as http,
        http.stream("GET", f"{BASE_URL}/{path}") as response,
    ):
        assert response.status_code == 200
        yield response


def flow_codes(records: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Each packaged dataflow as the comparison reads it: its dataset's id and title."""
    return [{"id": record["extension"]["id"], "label": record["label"]} for record in records]


UPDATED = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{4}$")
"""``updated`` as Eurostat prints it, e.g. ``2026-10-05T23:00:00+0200``."""

LAST_UPDATE = re.compile(r"^\d{2}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}$")
"""SDMX-CSV's ``LAST UPDATE`` as Eurostat prints it, e.g. ``05/10/26 23:00:00``."""


def _check(result: Result[Cube], *, periods: int) -> None:
    cube = result.data
    assert cube.class_ == "dataset"
    assert cube.size[cube.id.index("geo")] == 1
    assert cube.size[cube.id.index("time")] == periods
    assert cube.dimension["geo"].category.index == {"AT": 0}
    assert list(cube.observations()), "the slice has cells"
    assert result.meta.endpoint == "getData"
    assert result.meta.vintage is not None
    assert UPDATED.fullmatch(result.meta.vintage)
    assert result.meta.published_at is not None
    assert result.meta.published_at.tzinfo is not None
    assert result.meta.published_at == cube.updated


async def test_get_data_apro_mk_cola() -> None:
    result = await tasks.get_data_async(
        "apro_mk_cola", filters={"geo": "AT", "time": ["2022", "2023"]}
    )
    _check(result, periods=2)


async def test_get_data_apro_cpnh1() -> None:
    result = await tasks.get_data_async(
        "apro_cpnh1", filters={"geo": "AT"}, since_time_period="2022", until_time_period="2023"
    )
    _check(result, periods=2)


async def test_get_data_ef_m_farmleg() -> None:
    result = await tasks.get_data_async(
        "ef_m_farmleg", filters={"geo": "AT", "unit": "HLD"}, last_time_period=2
    )
    _check(result, periods=2)


async def test_get_data_ds_059358() -> None:
    """Prodcom's DS-059358 on the Comext base: Austria, product 10411200 (fats and oils of
    fish or marine mammals, NACE 10.41), the latest period."""
    result = await tasks.get_data_async(
        "DS-059358", filters={"reporter": "AT", "product": "10411200"}, last_time_period=1
    )
    cube = result.data
    assert cube.class_ == "dataset"
    assert cube.id[-1] == "time"
    assert cube.size[-1] == 1, "the latest period"
    assert cube.dimension["reporter"].category.index == {"AT": 0}
    assert cube.dimension["product"].category.index == {"10411200": 0}
    assert {"reporter", "product", "indicators"} <= set(cube.id), (
        "Prodcom's dimensions, which only the Comext base serves"
    )
    assert result.meta.endpoint == "getData"
    assert result.meta.vintage is not None
    assert UPDATED.fullmatch(result.meta.vintage)
    assert result.meta.published_at is not None
    assert result.meta.published_at.tzinfo is not None
    assert result.meta.published_at == cube.updated


async def test_download_dataset_apro_mk_cola(tmp_path: Path) -> None:
    dest = tmp_path / "milk.csv.gz"
    result = await tasks.download_dataset_async(
        "apro_mk_cola",
        "A...THS_T.AT",
        start_period="2022",
        end_period="2023",
        format=DataFormat.SDMX_CSV,
        compressed=True,
        dest=dest,
    )
    assert result.data.path == dest
    assert result.data.bytes == dest.stat().st_size
    assert dest.read_bytes()[:2] == b"\x1f\x8b", "gzip, as compressed=true answers"
    assert result.data.content_type is not None
    assert result.data.content_type.startswith("application/vnd.sdmx.data+csv")
    rows = list(parse_sdmx_csv(dest))
    assert rows, "the slice has rows"
    assert all(isinstance(row, SdmxCsvRow) for row in rows)
    assert {tuple(row.dimensions) for row in rows} == {
        ("freq", "milkitem", "dairyprod", "unit", "geo")
    }
    assert {row.dimensions["geo"] for row in rows} == {"AT"}
    assert {row.time_period for row in rows} <= {"2022", "2023"}
    assert result.meta.endpoint == "dataQuery"
    assert result.meta.vintage is not None
    assert LAST_UPDATE.fullmatch(result.meta.vintage)
    assert result.meta.published_at is not None
    assert result.meta.published_at == rows[0].last_update
    assert result.meta.published_at.tzinfo is None
    assert result.meta.published_at_naive is True
    assert result.meta.request["key"] == "A...THS_T.AT"


async def test_download_dataset_apro_mk_cola_by_eurostat_s_default(tmp_path: Path) -> None:
    """The same slice with every setting at Eurostat's own default, no ``format`` and no
    ``compressed``: SDMX-ML 2.1 Generic, plain, under the media type that ``classify`` takes
    for no ``format``, written as sent, and the package reads no release from it."""
    dest = tmp_path / "milk.xml"
    result = await tasks.download_dataset_async(
        "apro_mk_cola", "A...THS_T.AT", start_period="2022", end_period="2023", dest=dest
    )
    assert result.data.path == dest
    assert result.data.bytes == dest.stat().st_size
    assert result.data.bytes > 0
    assert dest.read_bytes()[:2] != b"\x1f\x8b", "plain, without compressed"
    assert result.data.content_type is not None
    assert result.data.content_type.startswith("application/vnd.sdmx.genericdata+xml")
    assert result.meta.endpoint == "dataQuery"
    assert (result.meta.vintage, result.meta.published_at) == (None, None)
    assert "format" not in result.meta.request
    assert result.meta.request["compressed"] is False


async def test_download_dataset_apro_mk_cola_in_json_stat(tmp_path: Path) -> None:
    """The same slice as one JSON-stat dataset, plain as Eurostat answers without
    ``compressed``, read with ``parse_json_stat``: the answer's media type is the one that
    ``classify`` takes for ``format=JSON``, and its release the dataset's ``updated``."""
    dest = tmp_path / "milk.json"
    result = await tasks.download_dataset_async(
        "apro_mk_cola",
        "A...THS_T.AT",
        start_period="2022",
        end_period="2023",
        format=DataFormat.JSON,
        dest=dest,
    )
    assert result.data.path == dest
    assert result.data.bytes == dest.stat().st_size
    assert result.data.content_type is not None
    assert result.data.content_type.startswith("application/json")
    [cube] = parse_json_stat(dest)
    assert cube.class_ == "dataset"
    assert cube.id[-2:] == ["geo", "time"]
    assert cube.dimension["geo"].category.index == {"AT": 0}
    assert set(cube.dimension["time"].category.index) <= {"2022", "2023"}
    assert list(cube.observations()), "the slice has cells"
    assert result.meta.endpoint == "dataQuery"
    assert result.meta.vintage is not None
    assert UPDATED.fullmatch(result.meta.vintage)
    assert result.meta.published_at is not None
    assert result.meta.published_at.tzinfo is not None
    assert result.meta.published_at == cube.updated
    assert dest.read_bytes()[:2] != b"\x1f\x8b", "plain, without compressed"
    assert result.meta.request["format"] == "JSON"
    assert result.meta.request["compressed"] is False


async def test_list_datasets_upstream_toc_still_reads() -> None:
    """The table of contents upstream serves still reads as the refresh script reads it.

    ``list_datasets`` answers from the packaged copy, so this checks upstream's side. The
    TOC is 23 MB, too much to fetch every night for a smoke test, so the test streams it
    (``streamed``) and stops after the first complete leaf, a few kilobytes: one request,
    closed early. It checks the root's ``creationDate`` and the first leaf's
    shape through the script's ``TocParser``; the packaged answer's metadata is checked
    on the way, without a request.
    """
    parser = script.TocParser()
    async with streamed(api.catalogue.PATH) as response:
        async for chunk in response.aiter_bytes():
            parser.feed(chunk)
            if parser.completed:
                break
    assert parser.creation_date is not None
    assert re.fullmatch(r"\d{8}T\d{4}", parser.creation_date)
    datetime.strptime(parser.creation_date, tasks.CREATION_DATE)
    first = parser.leaves()[0]
    assert isinstance(first, Dataset)
    assert first.code
    assert first.title
    assert first.path
    assert first.folder, "the code of the folder it stands in, read before its leaves"
    assert first.source, "the institution that Eurostat names for its data"
    assert isinstance(first.last_update, date), "printed day first, read into a date"
    result = await tasks.list_datasets_async(search="apro_mk_cola")
    assert result.data
    assert result.meta.published_at_naive is True
    folders = await tasks.list_folders_async(search="apro_mk")
    assert folders.data
    assert folders.meta.vintage == result.meta.vintage, "one answer"


async def test_list_dataflows_upstream_comext_list_is_current() -> None:
    """The Comext base's list of its dataflows is the list that ``list_dataflows`` answers
    from, by id and title: a dataset gone, new or renamed fails the test, which names the
    ids alone.

    One request through the script's ``fetch_dataflows``, the fetch its declaration hands
    core's frame, compared through core's ``assert_list_current`` on the ids and titles of
    both sides: the times of the last updates that each dataflow carries change at each
    update and are not compared. The packaged answer's metadata is checked on the way,
    without a request.
    """
    packaged = params.packaged(params.COMEXT_DATAFLOWS)
    declared = PackagedList(
        param=packaged.param,
        endpoint=packaged.endpoint,
        fetched=packaged.fetched,
        records=flow_codes(packaged.records),
    ).codes("id", "label", list_name=params.COMEXT_DATAFLOWS)
    script.RUN.start(samples=False)
    current = await script.fetch_dataflows()
    info = script.RUN.infos[params.COMEXT_DATAFLOWS]
    script.RUN.start(samples=False)
    assert current.endpoint == packaged.endpoint
    assert info.updated is not None
    assert UPDATED.fullmatch(info.updated)
    assert_list_current(declared, flow_codes(current.records))
    result = await tasks.list_dataflows_async(search="DS-")
    assert result.data
    assert result.meta.published_at_naive is False


async def test_list_codes_upstream_statinfo_still_reads() -> None:
    """The STATINFO codelist upstream serves still reads as the refresh script reads it.

    One request through the package's client and the script's ``fetch_codelist``, the
    fetch its declaration hands core's frame: the codes in order with their labels, the
    version and a ``LAST_UPDATED`` with a zone, which the script keeps for ``lists.json``.
    """
    script.RUN.start(samples=False)
    packaged = await script.fetch_codelist("STATINFO")
    info = script.RUN.infos["statinfo"]
    script.RUN.start(samples=False)
    assert packaged.endpoint == "sdmx/2.1/codelist/ESTAT/STATINFO"
    assert packaged.records
    assert all(Code.model_validate(record).code for record in packaged.records)
    assert info.id == "STATINFO"
    assert info.version
    assert info.last_updated is not None
    assert datetime.fromisoformat(info.last_updated).utcoffset() is not None
    result = await tasks.list_codes_async("statinfo")
    assert result.data
    assert result.meta.vintage is not None


async def test_list_codes_na_item_in_french() -> None:
    """A codelist the package does not carry, with French labels, as Eurostat serves it now.

    One request, on the main base. No label is asserted, since Eurostat may reword one: the
    answer is Eurostat's own, with ``codeListQuery`` as the endpoint, and it has codes with
    labels.
    """
    assert "NA_ITEM" not in params.CODELISTS
    result = await tasks.list_codes_async("na_item", lang=Lang.FR)
    assert result.data
    assert all(code.code for code in result.data)
    assert any(code.label for code in result.data)
    assert result.meta.endpoint == "codeListQuery"
    assert result.meta.vintage
    assert result.meta.request["lang"] == "FR"


async def test_get_dataset_structure_apro_mk_cola() -> None:
    """apro_mk_cola's structure on the main base, one request: its six dimensions in key
    order, the time dimension last, each but time with its codelist and a number of codes,
    and its last update as Eurostat prints it. No number is asserted, since Eurostat adds
    codes and periods, but a bound: ``detail=referencepartial`` cuts each codelist to the
    codes the dataset uses, so its countries are a tenth of the packaged GEO at most, which
    a whole codelist would pass."""
    result = await tasks.get_dataset_structure_async("apro_mk_cola")
    assert isinstance(result.data, DatasetStructure)
    dimensions = result.data.dimensions
    assert [d.id for d in dimensions] == [
        "freq",
        "milkitem",
        "dairyprod",
        "unit",
        "geo",
        "TIME_PERIOD",
    ]
    assert all(d.codelist and d.code_count for d in dimensions[:-1])
    geo = dimensions[4].code_count
    assert geo is not None
    assert geo <= len(params.codes("geo")) // 10, "GEO came whole, not cut to the dataset"
    assert all(d.label for d in dimensions)
    assert result.data.obs_count
    assert result.meta.endpoint == "dataflowQuery"
    assert result.meta.vintage is not None
    assert UPDATED.fullmatch(result.meta.vintage)
    assert result.meta.published_at == result.data.update_data


async def test_list_dataset_codes_ds_059358_indicators() -> None:
    """The indicators that Prodcom's DS-059358 holds, on the Comext base, two requests: its
    dataflow and its content constraint, labelled from the package's copy of CXT_INDICATORS
    without a third."""
    result = await tasks.list_dataset_codes_async("DS-059358", dimension="indicators")
    assert result.data
    assert all(isinstance(row, DatasetCode) for row in result.data)
    assert {row.dimension for row in result.data} == {"indicators"}
    assert any(row.label for row in result.data)
    assert result.meta.endpoint == "contentConstraintQuery"
    assert result.meta.vintage is not None
    assert UPDATED.fullmatch(result.meta.vintage)


async def test_list_categories_upstream_schemes_still_read() -> None:
    """The category schemes upstream serves still read as the refresh script reads them.

    One request, about 1.6 MB, through the package's client and the script's
    ``fetch_categories``, the fetch its declaration hands core's frame: the milk category of
    the database by themes and the tree of pre-defined tables, the reason of the task, and a
    ``Prepared`` with a zone. The packaged answer's metadata is checked on the way, without a
    request.
    """
    script.RUN.start(samples=False)
    current = await script.fetch_categories()
    info = script.RUN.infos[params.CATEGORIES]
    script.RUN.start(samples=False)
    assert current.endpoint == params.packaged(params.CATEGORIES).endpoint
    rows = current.parse(SchemeCategory, source="eurostat")
    assert {"ALL_DATA", "T"} <= {row.dissemination_perspective_id for row in rows}
    milk = [row for row in rows if row.id == "apro_mk"]
    assert any(row.category and row.category.endswith(".apro_mk") for row in milk)
    assert any(row.label for row in milk)
    assert info.prepared is not None
    assert datetime.fromisoformat(info.prepared).utcoffset() is not None
    result = await tasks.list_categories_async(search="t_agric")
    assert result.data
    assert result.meta.published_at_naive is False


async def test_list_categorisations_upstream_places_still_read() -> None:
    """The categorisations upstream serves still read as the refresh script reads them.

    The answer is about 24 MB, too much to fetch every night for a smoke test, so the test
    streams it and stops after the first complete categorisation: one request, closed early,
    sent as the table of contents' is above. The start is closed as the whole message is and
    read by the package's reader and the script's ``read_categorisations``. That the rest
    reads too shows at the next refresh, which writes nothing where it does not. The packaged
    answer is checked on the way, without a request.
    """
    end = b"</s:Categorisation>"
    body = b""
    async with streamed(api.sdmx.categorisation_path(params.AGENCY, script.ALL)) as response:
        async for chunk in response.aiter_bytes():
            body += chunk
            if end in body or len(body) > MOST_OF_A_START:
                break
    start, found, _ = body.rpartition(end)
    assert found, "a complete categorisation at the start of the answer"
    message = start + end + b"</s:Categorisations></m:Structures></m:Structure>"
    structure = read_structure(message, endpoint=api.sdmx.CATEGORISATION_ENDPOINT)
    assert structure.prepared is not None
    assert datetime.fromisoformat(structure.prepared).utcoffset() is not None
    rows = script.read_categorisations(structure)
    assert rows
    assert all(isinstance(row, Categorisation) for row in rows)
    assert all(row.source and row.category_scheme and row.category for row in rows)
    kinds = {row.dissemination_object_type for row in rows}
    assert kinds <= {"DATASET", "EXTRACTION", "EXTERNAL_LINK"}
    result = await tasks.list_categorisations_async(search="apro_mk_cola")
    assert result.data
    assert result.meta.published_at_naive is False
