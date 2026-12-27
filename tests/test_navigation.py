"""Eurostat's navigation tree: the reader, the two wrappers and the two tasks that serve it.

``_sdmx_ml.read_structure`` reads the category schemes and the categorisations of the SDMX 2.1
API, and ``api.sdmx.category_scheme_query`` and ``api.sdmx.categorisation_query`` ask for
them, for the reference script, whose reading of their rows ``tests/test_refresh_reference.py``
tests. ``list_categories`` and ``list_categorisations`` answer the packaged copies that it
wrote, so their tests name what stands in the tree and no number of rows. The others replay
``tests/fixtures/category_scheme_query/all.json`` and
``tests/fixtures/categorisation_query/all.json``, the samples that
``scripts/cut_navigation_samples.py`` cut from the two answers by whole elements, marked
``sample: true`` (conventions §10). The small messages of ``message`` are built by the test.
"""

import importlib.util
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from xippios.core import ValidationError
from xippios.core.testing import (
    ReplayFixture,
    assert_time_between,
    load_fixture,
    mcp_call,
    sent_urls,
)

from xippios.eurostat import api, list_categories, list_categorisations, params, tasks
from xippios.eurostat._client import BASE_URL, COMEXT_BASE_URL
from xippios.eurostat._sdmx_ml import read_structure
from xippios.eurostat.http import router
from xippios.eurostat.mcp import server
from xippios.eurostat.models import Categorisation, SchemeCategory, SdmxStructure

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
SCRIPT = ROOT / "scripts" / "cut_navigation_samples.py"
SCHEMES = "category_scheme_query"
PLACES = "categorisation_query"
SCHEMES_URL = f"{BASE_URL}/sdmx/2.1/categoryscheme/ESTAT/all"
PLACES_URL = f"{BASE_URL}/sdmx/2.1/categorisation/ESTAT/all"
MILK = "agr.apro_anip.apro_mk"
"""The category of milk and milk products, by the ids from its scheme's top down to it."""
TABLES = "T"
"""The perspective of the tree of pre-defined tables."""


def body(wrapper: str) -> str:
    """The body of a sample, handed to the reader or the cut straight. It is an input of the
    test there, not an answer from Eurostat."""
    return load_fixture(FIXTURES / wrapper / "all.json").response.body


def message(structures: str, prepared: str = "2026-12-27T11:15:59.147+01:00") -> bytes:
    """A structure message built for the test around ``structures``. Handed to the reader
    straight, the message is an input of the test, not an answer from Eurostat. ``served``
    holds the mark of one that a route serves."""
    schemas = "http://www.sdmx.org/resources/sdmxml/schemas/v2_1"
    return (
        f'<m:Structure xmlns:m="{schemas}/message" xmlns:s="{schemas}/structure" '
        f'xmlns:c="{schemas}/common"><m:Header><m:Prepared>{prepared}</m:Prepared></m:Header>'
        f"<m:Structures>{structures}</m:Structures></m:Structure>"
    ).encode()


def served(content: bytes) -> httpx.Response:
    """NOT RECORDED: a message that ``message`` composes from the elements that the user
    guide's SDMX 2.1 page (``sdmx2.1.md``) prints around a structure, in the shape of the
    recorded answers, served in Eurostat's place (conventions §10, kind 2)."""
    media = "application/vnd.sdmx.structure+xml;version=2.1"
    return httpx.Response(200, content=content, headers={"content-type": media})


# The reader


def test_a_category_scheme_reads_its_names_and_its_tree() -> None:
    """Each category stands before those below it, with the ids above it in its path, and its
    names in the three languages."""
    structure = read_structure(body(SCHEMES).encode(), endpoint="categorySchemeQuery")
    schemes = {scheme.id: scheme for scheme in structure.category_schemes}
    assert set(schemes) == {"agric", "external", "t_agric", "t_external"}
    agric = schemes["agric"]
    assert (agric.agency_id, agric.version) == ("ESTAT", "1.0")
    assert agric.name["en"] == "Agriculture, forestry and fisheries"
    assert set(agric.name) == {"en", "de", "fr"}
    paths = [category.path for category in agric.categories]
    assert paths[0] == "agr"
    assert paths.index("agr") < paths.index("agr.apro_anip") < paths.index(MILK)
    assert len(set(paths)) == len(paths)
    milk = agric.categories[paths.index(MILK)]
    assert milk.id == "apro_mk"
    assert milk.name["en"] == "Milk and milk products"
    assert all(path.rpartition(".")[0] in {"", *paths} for path in paths)


def test_a_categorisation_reads_its_source_and_its_target() -> None:
    structure = read_structure(body(PLACES).encode(), endpoint="categorisationQuery")
    places = {place.source.id: place for place in structure.categorisations}
    cola = places["APRO_MK_COLA"]
    assert (cola.target.category_scheme, cola.target.id) == ("agric", MILK)
    assert cola.target.agency_id == "ESTAT"
    assert {annotation.type: annotation.title for annotation in cola.annotations}[
        "DISSEMINATION_OBJECT_TYPE"
    ] == "DATASET"


@pytest.mark.parametrize(
    ("wrapper", "prepared"),
    [(SCHEMES, "2026-12-27T11:15:59.147+01:00"), (PLACES, "2026-12-27T11:03:14.44+01:00")],
)
def test_the_message_reads_when_it_was_prepared_as_printed(wrapper: str, prepared: str) -> None:
    assert read_structure(body(wrapper).encode(), endpoint="x").prepared == prepared


def test_a_message_without_a_navigation_tree_reads_none() -> None:
    """The dataflow's message holds neither, and its own time, and a message without
    ``m:Prepared`` gives none. The recorded body is an input of the test, not an answer from
    Eurostat."""
    recorded = load_fixture(FIXTURES / "dataflow_query" / "apro_mk_cola.json").response.content
    structure = read_structure(recorded, endpoint="dataflowQuery")
    assert structure.category_schemes == []
    assert structure.categorisations == []
    assert structure.prepared == "2026-11-24T03:04:17.729Z"
    assert (
        read_structure(message("").replace(b"m:Prepared", b"m:ID"), endpoint="x").prepared is None
    )


def test_a_tree_nested_past_python_s_limit_is_read() -> None:
    """The answer is data from outside, so its depth raises no ``RecursionError``."""
    depth = 5000
    nested = '<s:Category id="a">' * depth + "</s:Category>" * depth
    scheme = f'<s:CategorySchemes><s:CategoryScheme id="deep">{nested}</s:CategoryScheme>'
    structure = read_structure(message(f"{scheme}</s:CategorySchemes>"), endpoint="x")
    (deep,) = structure.category_schemes
    assert len(deep.categories) == depth
    assert deep.categories[2].path == "a.a.a"


@pytest.mark.parametrize(
    "structures",
    [
        '<s:CategorySchemes><s:CategoryScheme id="a"><s:Category/></s:CategoryScheme>'
        "</s:CategorySchemes>",
        '<s:Categorisations><s:Categorisation id="a"><s:Source><Ref id="b"/></s:Source>'
        "</s:Categorisation></s:Categorisations>",
        '<s:Categorisations><s:Categorisation id="a"><s:Target><Ref id="b" '
        'maintainableParentID="c"/></s:Target></s:Categorisation></s:Categorisations>',
    ],
    ids=["a category without an id", "no target", "no source"],
)
def test_a_part_of_the_tree_without_what_names_it_is_refused(structures: str) -> None:
    with pytest.raises(ValidationError):
        read_structure(message(structures), endpoint="x")


# The wrappers


@pytest.mark.anyio
async def test_category_scheme_query_asks_for_every_scheme(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(SCHEMES, "all")
    before = datetime.now(UTC)
    answer = await api.sdmx.category_scheme_query("ESTAT", "all")
    after = datetime.now(UTC)
    assert sent_urls(route) == [SCHEMES_URL]
    assert isinstance(answer.payload, SdmxStructure)
    assert answer.payload.category_schemes
    assert_time_between(answer.retrieved_at, before, after)


@pytest.mark.anyio
async def test_categorisation_query_asks_for_every_place(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(PLACES, "all")
    answer = await api.sdmx.categorisation_query("ESTAT", "all")
    assert sent_urls(route) == [PLACES_URL]
    assert answer.payload.categorisations


@pytest.mark.anyio
async def test_the_wrappers_send_what_the_wadl_lists(respx_mock: respx.MockRouter) -> None:
    """The version as a path segment, ``references`` and ``detail`` in the query, and the base
    the caller names."""
    empty = served(message(""))
    schemes = respx_mock.get(url__startswith=f"{BASE_URL}/sdmx/2.1/categoryscheme/").mock(
        return_value=empty
    )
    places = respx_mock.get(url__startswith=f"{COMEXT_BASE_URL}/sdmx/2.1/categorisation/").mock(
        return_value=empty
    )
    await api.sdmx.category_scheme_query(
        "ESTAT", "agric", version="1.0", references="none", detail="allstubs"
    )
    await api.sdmx.categorisation_query("ESTAT", "all", version="1.0", base_url=COMEXT_BASE_URL)
    assert sent_urls(schemes) == [
        f"{BASE_URL}/sdmx/2.1/categoryscheme/ESTAT/agric/1.0?references=none&detail=allstubs"
    ]
    assert sent_urls(places) == [f"{COMEXT_BASE_URL}/sdmx/2.1/categorisation/ESTAT/all/1.0"]


# The two tasks, on the packaged copies


def test_list_categories_answers_the_packaged_rows_without_a_request(
    respx_mock: respx.MockRouter,
) -> None:
    """Every scheme and category in the copy's order, with the copy's endpoint and fetch and
    the time that Eurostat prepared the answer as its release."""
    result = list_categories()
    assert not respx_mock.calls
    assert result.data == params.categories()
    assert all(isinstance(row, SchemeCategory) for row in result.data)
    info = params.list_info()[params.CATEGORIES]
    assert len(result.data) == info.count
    packaged = params.packaged(params.CATEGORIES)
    assert result.meta.endpoint == packaged.endpoint == "sdmx/2.1/categoryscheme/ESTAT/all"
    assert result.meta.retrieved_at == packaged.fetched
    assert result.meta.vintage == info.prepared
    assert info.prepared is not None
    assert result.meta.published_at == datetime.fromisoformat(info.prepared)
    assert result.meta.published_at_naive is False
    assert result.meta.request == {}, "None left out"


def test_list_categories_holds_what_list_folders_lacks() -> None:
    """The reason of the task (https://github.com/xippios/sdk-eurostat/issues/154): no scheme or
    category of the tree of pre-defined tables is a folder of the packaged table of contents,
    while the milk folder is a category of the database by themes."""
    folders = {folder.code for folder in params.folders()}
    rows = list_categories().data
    tables = {row.id for row in rows if row.dissemination_perspective_id == TABLES}
    assert "t_agric" in tables
    assert not tables & folders
    (milk,) = [row for row in rows if row.category == MILK]
    assert milk.id in folders
    assert (milk.category_scheme, milk.label) == ("agric", "Milk and milk products")
    assert milk.dissemination_perspective_id == "ALL_DATA"


def test_list_categories_search_reads_the_ids_and_the_label() -> None:
    under = list_categories(search="APRO_MK").data
    assert {MILK, "t_agr.t_apro.t_apro_mk"} <= {row.category for row in under}
    scheme = list_categories(search="t_external").data
    assert {row.category_scheme for row in scheme} == {"t_external"}
    assert scheme[0].category is None, "the scheme before its categories"
    assert "apro_mk" in {row.id for row in list_categories(search="Milk and milk").data}
    assert list_categories(search="no category is called this").data == []
    assert list_categories(search="agric").meta.request == {"search": "agric"}


def test_list_categorisations_answers_the_packaged_rows_without_a_request(
    respx_mock: respx.MockRouter,
) -> None:
    result = list_categorisations()
    assert not respx_mock.calls
    assert result.data == params.categorisations()
    assert all(isinstance(row, Categorisation) for row in result.data)
    info = params.list_info()[params.CATEGORISATIONS]
    assert len(result.data) == info.count
    packaged = params.packaged(params.CATEGORISATIONS)
    assert result.meta.endpoint == packaged.endpoint == "sdmx/2.1/categorisation/ESTAT/all"
    assert result.meta.retrieved_at == packaged.fetched
    assert result.meta.vintage == info.prepared
    assert info.prepared is not None
    assert result.meta.published_at == datetime.fromisoformat(info.prepared)
    assert result.meta.published_at_naive is False


def test_list_categorisations_answers_the_places_of_a_dataset() -> None:
    result = list_categorisations(search="apro_mk_cola")
    assert result.data == [
        Categorisation(
            source="APRO_MK_COLA",
            category_scheme="agric",
            category=MILK,
            dissemination_object_type="DATASET",
            dissemination_perspective_id="ALL_DATA",
            dissemination_primary_location=True,
        )
    ]
    assert result.meta.request == {"search": "apro_mk_cola"}


def test_a_table_stands_under_its_dataset_and_in_the_tree_of_tables() -> None:
    """The second place is the one that the table of contents lacks: it lists the table under
    the folder of its dataset alone."""
    farms = {row.category_scheme: row for row in list_categorisations(search="tag00041").data}
    assert farms["agric"].dissemination_parent_id == "APRO_MK_FARM"
    assert farms["t_agric"].category == "t_agr.t_apro.t_apro_mk"
    assert farms["t_agric"].dissemination_perspective_id == TABLES
    folders = {leaf.folder for leaf in params.datasets() if leaf.code == "tag00041"}
    assert folders == {"apro_mk"}


def test_a_caller_tells_a_dataset_from_an_extraction_and_from_a_link() -> None:
    """The kind says which it is, an extraction names its dataset and a link the code that it
    points to, with a title."""
    rows = list_categorisations().data
    kinds = {row.dissemination_object_type for row in rows}
    assert kinds == {"DATASET", "EXTRACTION", "EXTERNAL_LINK"}
    for row in rows:
        link = row.dissemination_object_type == "EXTERNAL_LINK"
        assert (row.external_code is not None) == link
        assert (row.label is not None) == link, "Eurostat names no other"
        if row.dissemination_object_type == "EXTRACTION":
            assert row.dissemination_parent_id
    codes = {row.external_code for row in rows}
    assert {flow.id for flow in params.dataflows()} <= codes, "the Comext base's datasets"


def test_a_place_joins_its_category() -> None:
    """``category`` reads the same in both lists."""
    held = {(row.category_scheme, row.category) for row in list_categories().data}
    (cola,) = list_categorisations(search="apro_mk_cola").data
    assert (cola.category_scheme, cola.category) in held


@pytest.mark.parametrize("task", [tasks.list_categories_async, tasks.list_categorisations_async])
def test_the_description_states_the_copy_and_the_filter(task: Any) -> None:
    """Each tool's description says that a call sends nothing, that the package filters and
    that the copy may be older than Eurostat's tree, under 1,000 characters (conventions §2
    and §8)."""
    description = " ".join((task.__doc__ or "").split("Args:")[0].split())
    assert "without a request" in description
    assert "the package filters after the fetch, by ``search``" in description
    assert "missing until a refresh" in description
    assert len(description) < 1000


@pytest.mark.anyio
@pytest.mark.parametrize("tool", ["list_categories", "list_categorisations"])
async def test_the_tool_pages_the_list_without_a_request(
    respx_mock: respx.MockRouter, tool: str
) -> None:
    """The first page is cut with a note that names ``search`` and the offset of the next,
    which reads the same copy."""
    first = await mcp_call(server, f"eurostat_{tool}", {})
    shown = len(first["data"])
    assert "pass search" in first["note"]
    assert f"offset={shown}" in first["note"]
    second = await mcp_call(server, f"eurostat_{tool}", {"offset": shown})
    rows = getattr(tasks, tool)().data
    assert second["data"][0] == rows[shown].model_dump(mode="json")
    assert not respx_mock.calls
    assert f"eurostat_{tool}" in tasks.MCP_INSTRUCTIONS


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("tool", "search"), [("list_categories", "apro_mk"), ("list_categorisations", "tag00041")]
)
async def test_the_tool_answers_a_search_whole(tool: str, search: str) -> None:
    payload = await mcp_call(server, f"eurostat_{tool}", {"search": search})
    assert "note" not in payload
    assert payload["data"]


def test_the_routes_answer_both_tasks() -> None:
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        categories = http.get("/eurostat/list_categories", params={"search": "apro_mk"})
        places = http.get("/eurostat/list_categorisations", params={"search": "tag00041"})
    assert categories.status_code == places.status_code == 200
    assert MILK in {row["category"] for row in categories.json()["data"]}
    assert {row["source"] for row in places.json()["data"]} == {"TAG00041"}


# The samples and their cut


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("cut_navigation_samples", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("wrapper", "url"), [(SCHEMES, SCHEMES_URL), (PLACES, PLACES_URL)])
def test_a_sample_is_marked_with_the_whole_answer(wrapper: str, url: str) -> None:
    """The sample keeps the recorded request, headers and time, beside the whole answer's size
    and sha256."""
    path = FIXTURES / wrapper / "all.json"
    fixture = load_fixture(path)
    assert fixture.request.url == url
    assert fixture.response.sample is True
    assert fixture.response.truncated is False
    assert fixture.response.original_bytes is not None
    assert fixture.response.original_bytes > len(fixture.response.content)
    assert re.fullmatch(r"[0-9a-f]{64}", fixture.response.sha256 or "")
    assert path.stat().st_size <= load_script().FIXTURE_CAP
    recorded = json.loads(path.read_text(encoding="utf-8"))
    assert recorded["recorded_at"].startswith("2026-12-27")
    assert {name for name, _ in recorded["response"]["headers"]} >= {"date", "content-type"}


@pytest.mark.parametrize(
    ("wrapper", "cut"), [(SCHEMES, "cut_schemes"), (PLACES, "cut_categorisations")]
)
def test_the_cut_keeps_its_sample_as_it_is(wrapper: str, cut: str) -> None:
    """The sample cut again is the sample: the cut keeps whole elements and every other
    byte."""
    assert getattr(load_script(), cut)(body(wrapper)) == body(wrapper)


def test_the_cut_leaves_out_the_other_elements_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each text built for the test is an input of the test, not an answer from Eurostat."""
    script = load_script()
    monkeypatch.setattr(script, "KEPT_SCHEMES", frozenset({"a"}))
    monkeypatch.setattr(script, "KEPT_TARGETS", frozenset({("a", "b.c")}))
    kept = '<s:CategoryScheme agencyID="ESTAT" id="a"><s:Category id="b"/></s:CategoryScheme>'
    left = '<s:CategoryScheme agencyID="a" id="b"><s:Category id="a"/></s:CategoryScheme>'
    assert script.cut_schemes(f"<x>{left}{kept}\n{left}</x>") == f"<x>{kept}\n</x>"

    def placed(category: str) -> str:
        return (
            '<s:Categorisation id="p"><s:Target><Ref '
            f'id="{category}" maintainableParentID="a" /></s:Target></s:Categorisation>'
        )

    text = f"<x>{placed('b')}{placed('b.c')}{placed('b.c.d')}</x>"
    assert script.cut_categorisations(text) == f"<x>{placed('b.c')}</x>"


@pytest.mark.parametrize(
    ("cut", "text", "refusal"),
    [
        ("cut_schemes", "", "lacks the schemes"),
        ("cut_categorisations", "", "places nothing in"),
        (
            "cut_categorisations",
            '<s:Categorisation id="p"></s:Categorisation>',
            "a categorisation has no target",
        ),
    ],
)
def test_the_cut_refuses_a_body_without_what_it_keeps(cut: str, text: str, refusal: str) -> None:
    """The text is an input of the test, not an answer from Eurostat."""
    with pytest.raises(ValueError, match=refusal):
        getattr(load_script(), cut)(text)


def test_the_script_refuses_what_is_no_whole_recording_of_the_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A sample is a part already, and another operation's recording has no cut here. Each
    recording is an input of the test, not an answer from Eurostat."""
    script = load_script()
    out = tmp_path / "out.json"
    for path, refusal in (
        (FIXTURES / SCHEMES / "all.json", "not an answer recorded whole as text"),
        (FIXTURES / "dataflow_query" / "apro_mk_cola.json", "a recording of neither query"),
    ):
        assert script.main([str(path), "--out", str(out)]) == 1
        assert refusal in capsys.readouterr().err
    assert not out.exists()
