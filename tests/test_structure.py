"""A dataset's structure: the parser, the two wrappers and the two tasks that read it.

``_sdmx_ml.read_structure``, the reader of the SDMX 2.1 API's structure message outside
``parse/`` (conventions §2), reads the samples of the user guide's SDMX 2.1 page
(``docs/upstream/user-guide/api-getting-started/sdmx2.1.md``), read from the snapshot at test
time, and the answers recorded under ``tests/fixtures/dataflow_query/`` and
``tests/fixtures/content_constraint_query/``: apro_mk_cola on the main base with its
descendants, its codelists cut to the codes it uses, and on the Comext base the dataflows of
DS-059358 and DS-045409 with their data structures and their content constraints, and the
SOAP fault of a dataflow that Eurostat does not hold. DS-045409's constraint, about 1 MB, is
the sample that ``scripts/cut_constraint_sample.py`` cut from its answer by whole elements,
marked ``sample: true`` (conventions §10), so its tests assert shapes, never its sizes. A
document that declares a document type is refused before anything in it is expanded or read.
``get_dataset_structure`` and ``list_dataset_codes`` replay these answers, each test sending
exactly the recorded URLs, and over MCP and HTTP.
"""

import importlib.util
import json
import re
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from xippios.core import InvalidRequestError, NotFoundError, ValidationError
from xippios.core.client import Answer
from xippios.core.testing import (
    ReplayFixture,
    assert_time_between,
    load_fixture,
    mcp_call,
    mcp_call_text,
    response_from_fixture,
    sent_urls,
)

from xippios.eurostat import api, get_dataset_structure, list_dataset_codes, params, tasks
from xippios.eurostat._client import BASE_URL, COMEXT_BASE_URL
from xippios.eurostat._sdmx_ml import read_structure
from xippios.eurostat.http import router
from xippios.eurostat.mcp import server
from xippios.eurostat.models import DatasetCode, DatasetStructure, Lang, SdmxStructure

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
GUIDE = ROOT / "docs" / "upstream" / "user-guide" / "api-getting-started" / "sdmx2.1.md"
SCRIPT = ROOT / "scripts" / "cut_constraint_sample.py"
DATAFLOW = "dataflow_query"
CONSTRAINT = "content_constraint_query"
CET = timezone(timedelta(hours=1))
CEST = timezone(timedelta(hours=2))
UNSENT = "Nothing was sent."
MILK_DIMENSIONS = ["freq", "milkitem", "dairyprod", "unit", "geo", "TIME_PERIOD"]
TRADE_DIMENSIONS = ["freq", "reporter", "partner", "product", "flow", "indicators", "TIME_PERIOD"]


def guide_sample(number: int) -> bytes:
    """The ``number``-th fenced XML block of the guide's SDMX 2.1 page, from 0: the dataflow
    alone, the dataflow message, the data structure message and the content constraint
    message of ISOC_CI_ID_H. The guide's sample is an input of the test, not an answer from
    Eurostat."""
    text = GUIDE.read_text(encoding="utf-8")
    blocks: list[str] = re.findall(r"```xml\n(.*?)```", text, re.DOTALL)
    return blocks[number].encode("utf-8")


def recorded_body(endpoint: str, case: str) -> bytes:
    """The body of a recorded answer, handed to the parser straight. The recorded body is an
    input of the test, not an answer from Eurostat."""
    return load_fixture(FIXTURES / endpoint / f"{case}.json").response.content


def recorded_url(endpoint: str, case: str) -> str:
    return load_fixture(FIXTURES / endpoint / f"{case}.json").request.url


def sample_values() -> dict[str, list[str]]:
    """The values of each dimension in DS-045409's sample, read by the parser. Also where a
    route replays the same answer, the recorded body handed to the parser here is an input of
    the test, not an answer from Eurostat."""
    structure = read_structure(
        recorded_body(CONSTRAINT, "DS-045409"), endpoint="contentConstraintQuery"
    )
    return structure.constraints[0].key_values


# The parser on the guide's samples


def test_the_guide_s_dataflow_reads_its_title_annotations_and_structure() -> None:
    structure = read_structure(guide_sample(1), endpoint="dataflowQuery")
    assert isinstance(structure, SdmxStructure)
    (dataflow,) = structure.dataflows
    assert (dataflow.id, dataflow.agency_id, dataflow.version) == ("ISOC_CI_ID_H", "ESTAT", "1.0")
    assert dataflow.name["en"] == "Households - devices to access the internet"
    assert set(dataflow.name) == {"de", "en", "fr"}
    assert dataflow.annotation("OBS_COUNT") == "95814"
    assert dataflow.annotation("OBS_PERIOD_OVERALL_OLDEST") == "2002"
    assert dataflow.annotation("OBS_PERIOD_OVERALL_LATEST") == "2014"
    assert dataflow.annotation("UPDATE_DATA") == "2023-05-10T11:00:00+0200"
    assert dataflow.annotation("DISSEMINATION_DOI_XML") is None, "an empty title is none"
    assert dataflow.annotation("NO_SUCH_TYPE") is None
    assert dataflow.structure is not None
    assert (dataflow.structure.id, dataflow.structure.version) == ("ISOC_CI_ID_H", "28.0")
    assert structure.data_structures == []
    assert structure.codelists == []
    assert structure.constraints == []


def test_the_guide_s_data_structure_reads_its_dimensions_in_key_order() -> None:
    structure = read_structure(guide_sample(2), endpoint="dataflowQuery")
    (data_structure,) = structure.data_structures
    assert (data_structure.id, data_structure.version) == ("ISOC_CI_ID_H", "28.0")
    dimensions = data_structure.dimensions
    assert [d.id for d in dimensions] == ["freq", "indic_is", "unit", "hhtyp", "geo", "TIME_PERIOD"]
    assert [d.position for d in dimensions] == [1, 2, 3, 4, 5, 6]
    assert [d.time_dimension for d in dimensions] == [False] * 5 + [True]
    assert [(d.codelist.id, d.codelist.version) for d in dimensions if d.codelist] == [
        ("FREQ", "1.31"),
        ("INDIC_IS", "9.0"),
        ("UNIT", "16.0"),
        ("HHTYP", "2.0"),
        ("GEO", "14.0"),
    ]
    assert dimensions[-1].codelist is None, "the time dimension's values are periods"
    assert dimensions[0].concept is not None
    assert dimensions[0].concept.id == "freq"


def test_the_guide_s_content_constraint_reads_the_values_by_dimension() -> None:
    structure = read_structure(guide_sample(3), endpoint="contentConstraintQuery")
    (constraint,) = structure.constraints
    assert constraint.id == "ISOC_CI_ID_H"
    assert list(constraint.key_values) == [
        "freq",
        "indic_is",
        "unit",
        "hhtyp",
        "geo",
        "TIME_PERIOD",
    ]
    assert constraint.key_values["freq"] == ["A"]
    assert constraint.key_values["unit"] == ["PC_HH", "PC_HH_IACC"]
    assert constraint.key_values["TIME_PERIOD"][-2:] == ["2010", "2014"]


# The parser on the recorded answers


def test_apro_mk_cola_reads_its_six_dimensions_and_partial_codelists() -> None:
    structure = read_structure(recorded_body(DATAFLOW, "apro_mk_cola"), endpoint="x")
    (data_structure,) = structure.data_structures
    assert [d.id for d in data_structure.dimensions] == MILK_DIMENSIONS
    codelists = {codelist.id: codelist for codelist in structure.codelists}
    assert [codelists[name].is_partial for name in ("FREQ", "MILKITEM", "GEO")] == [True] * 3
    assert [code.id for code in codelists["FREQ"].codes] == ["A"]
    austria = next(code for code in codelists["GEO"].codes if code.id == "AT")
    assert austria.name == {"en": "Austria", "de": "Österreich", "fr": "Autriche"}
    (scheme,) = structure.concept_schemes
    assert {concept.id for concept in scheme.concepts} >= set(MILK_DIMENSIONS)


def test_ds_045409_reads_its_data_structure_without_codelists() -> None:
    structure = read_structure(recorded_body(DATAFLOW, "DS-045409"), endpoint="x")
    (data_structure,) = structure.data_structures
    assert [d.id for d in data_structure.dimensions] == TRADE_DIMENSIONS
    assert [d.codelist.id for d in data_structure.dimensions if d.codelist] == [
        "CXT_FREQ",
        "CXT_FREE_ISO",
        "CXT_FREE_ISO",
        "CXT_NC",
        "CXT_EU_FLUX",
        "CXT_INDICATORS",
    ]
    assert structure.codelists == []
    assert structure.concept_schemes == []


def test_ds_045409_s_sample_keeps_every_dimension_and_chapter_12() -> None:
    """The sample keeps every key value whole but ``product``'s, which keeps the codes of CN
    chapter 12, as ``scripts/cut_constraint_sample.py`` cuts it."""
    values = sample_values()
    assert list(values) == [
        "freq",
        "reporter",
        "partner",
        "product",
        "flow",
        "TIME_PERIOD",
        "indicators",
    ]
    assert values["product"], "chapter 12 is kept"
    assert all(code.startswith("12") for code in values["product"])
    assert values["indicators"] == ["VALUE_IN_EUROS", "QUANTITY_IN_100KG", "SUPPLEMENTARY_QUANTITY"]


def test_the_sample_is_marked_with_the_whole_answer() -> None:
    fixture = load_fixture(FIXTURES / CONSTRAINT / "DS-045409.json")
    assert fixture.response.sample is True
    assert fixture.response.truncated is False
    assert fixture.response.original_bytes is not None
    assert fixture.response.original_bytes > len(fixture.response.content)
    assert fixture.response.sha256 is not None
    assert re.fullmatch(r"[0-9a-f]{64}", fixture.response.sha256)


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("cut_constraint_sample", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_cut_keeps_its_sample_as_it_is() -> None:
    """The sample cut again is the sample: the cut keeps whole elements and every other
    byte."""
    body = recorded_body(CONSTRAINT, "DS-045409").decode("utf-8")
    assert load_script().cut(body) == body


def test_the_cut_leaves_out_the_other_products_alone() -> None:
    """A constraint built for the test, whose text is an input of the test, not an answer
    from Eurostat."""
    body = (
        '<c:KeyValue id="freq"><c:Value>A</c:Value><c:Value>M</c:Value></c:KeyValue>'
        '<c:KeyValue id="product"><c:Value>01</c:Value><c:Value>1201</c:Value>'
        "<c:Value>TOTAL</c:Value><c:Value>12019000</c:Value></c:KeyValue>"
    )
    assert load_script().cut(body) == (
        '<c:KeyValue id="freq"><c:Value>A</c:Value><c:Value>M</c:Value></c:KeyValue>'
        '<c:KeyValue id="product"><c:Value>1201</c:Value><c:Value>12019000</c:Value></c:KeyValue>'
    )


@pytest.mark.parametrize(
    "body",
    ['<c:KeyValue id="freq"><c:Value>A</c:Value></c:KeyValue>', ""],
    ids=["no product", "empty"],
)
def test_the_cut_refuses_a_body_without_its_product(body: str) -> None:
    """A text that is an input of the test, not an answer from Eurostat."""
    with pytest.raises(ValueError, match="key values of 'product', not one"):
        load_script().cut(body)


# What the parser refuses


DOCUMENT_TYPES = {
    "internal entity": (
        b'<?xml version="1.0"?><!DOCTYPE m [<!ENTITY a "aaaaaaaaaa">'
        b'<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]><m>&b;</m>'
    ),
    "external entity": (
        b'<?xml version="1.0"?><!DOCTYPE m [<!ENTITY x SYSTEM "file:///etc/hostname">]><m>&x;</m>'
    ),
    "external DTD": b'<!DOCTYPE m SYSTEM "https://example.org/structure.dtd"><m/>',
}
"""Documents built for the test, each declaring a document type. The document is an input of
the test, not an answer from Eurostat."""


@pytest.mark.parametrize("content", DOCUMENT_TYPES.values(), ids=DOCUMENT_TYPES.keys())
def test_a_document_type_is_refused_before_anything_is_expanded_or_read(content: bytes) -> None:
    """The refusal comes at the declaration: an entity that ElementTree would expand, or an
    external one it would leave undefined, never reaches the tree, and the error is the
    package's, not a parse error of what follows. The document is an input of the test, not an
    answer from Eurostat."""
    with pytest.raises(ValidationError) as refused:
        read_structure(content, endpoint="dataflowQuery")
    assert str(refused.value) == (
        "eurostat dataflowQuery: the answer declares a document type, which the package "
        "refuses: it expands no entity and reads nothing outside the answer"
    )
    assert refused.value.__cause__ is None
    assert refused.value.__suppress_context__


LAUGHS = "".join(f'<!ENTITY l{n} "{("&l" + str(n - 1) + ";") * 10}">' for n in range(1, 10))

EXPANDING = {
    "one entity of 1 MB, 95 references": (
        b'<?xml version="1.0"?><!DOCTYPE m [<!ENTITY a "'
        + b"x" * 1_000_000
        + b'">]><m>'
        + b"&a;" * 95
        + b"</m>"
    ),
    "nested entities": (
        f'<?xml version="1.0"?><!DOCTYPE m [<!ENTITY l0 "lolololololololololol">{LAUGHS}]>'
        "<m>&l9;</m>"
    ).encode(),
}
"""Documents built for the test whose entities, expanded, come to some 95 MB, up to expat's
own limit on amplification. The document is an input of the test, not an answer from
Eurostat."""

REFUSED_WITHIN = 0.01
"""The most seconds the refusal of a document of ``EXPANDING`` takes, at its best of five: a
parse that stops at the declaration takes a fraction of a millisecond, whatever follows it,
and one that expands the entities some 40 ms or more."""


@pytest.mark.parametrize("content", EXPANDING.values(), ids=EXPANDING.keys())
def test_a_document_type_is_refused_before_its_entities_are_declared(content: bytes) -> None:
    """The parse stops where the declaration starts, before its internal subset: its time is
    that of the prolog, never that of the entities the declaration would expand. The document
    is an input of the test, not an answer from Eurostat."""
    times = []
    for _ in range(5):
        start = time.perf_counter()
        with pytest.raises(ValidationError, match="declares a document type"):
            read_structure(content, endpoint="dataflowQuery")
        times.append(time.perf_counter() - start)
    assert min(times) < REFUSED_WITHIN


def test_a_recorded_answer_with_a_document_type_is_refused() -> None:
    """apro_mk_cola's recorded body with a declaration put before its root in memory, a form
    Eurostat was not seen to send, handed to the parser straight: the changed body is an
    input of the test, not an answer from Eurostat."""
    body = recorded_body(DATAFLOW, "apro_mk_cola")
    declared = body.replace(
        b"<m:Structure", b'<!DOCTYPE m:Structure [<!ENTITY e "e">]><m:Structure', 1
    )
    with pytest.raises(ValidationError, match="declares a document type"):
        read_structure(declared, endpoint="dataflowQuery")


UNREADABLE = "eurostat dataflowQuery: the answer declares an encoding that the package cannot read"


@pytest.mark.parametrize("encoding", ["nonsense", "shift_jis", "utf-7"])
def test_an_encoding_python_does_not_read_is_refused(encoding: str) -> None:
    """apro_mk_cola's recorded body with its declaration's encoding changed in memory, handed
    to the parser straight: Python knows no codec named ``nonsense``, and expat reads no
    multi-byte encoding. The changed body is an input of the test, not an answer from
    Eurostat."""
    body = recorded_body(DATAFLOW, "apro_mk_cola")
    declared = body.replace(b'encoding="UTF-8"', f'encoding="{encoding}"'.encode(), 1)
    assert declared != body
    with pytest.raises(ValidationError) as refused:
        read_structure(declared, endpoint="dataflowQuery")
    assert str(refused.value) == UNREADABLE, "the answer's own text is not repeated"
    assert refused.value.__cause__ is None
    assert refused.value.__suppress_context__


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"<m:Structure", "the answer is not well-formed XML"),
        (b"", "the answer is not well-formed XML"),
        (b"<html><body>Not Found</body></html>", "the answer is no SDMX-ML 2.1 structure message"),
    ],
    ids=["cut", "empty", "a page"],
)
def test_what_is_no_structure_message_is_refused(content: bytes, reason: str) -> None:
    """The text, built for the test, is an input of the test, not an answer from Eurostat."""
    with pytest.raises(ValidationError, match=f"^eurostat dataflowQuery: {reason}"):
        read_structure(content, endpoint="dataflowQuery")


# The wrappers


@pytest.mark.anyio
async def test_dataflow_query_answers_the_parsed_structure(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(DATAFLOW, "apro_mk_cola")
    before = datetime.now(UTC)
    answer = await api.sdmx.dataflow_query(
        "ESTAT",
        "APRO_MK_COLA",
        version="1.0",
        references="descendants",
        detail="referencepartial",
    )
    after = datetime.now(UTC)
    assert sent_urls(route) == [recorded_url(DATAFLOW, "apro_mk_cola")]
    assert isinstance(answer, Answer)
    assert isinstance(answer.payload, SdmxStructure)
    assert [dataflow.id for dataflow in answer.payload.dataflows] == ["APRO_MK_COLA"]
    assert_time_between(answer.retrieved_at, before, after)


@pytest.mark.anyio
async def test_content_constraint_query_asks_the_comext_base(
    replay_fixture: ReplayFixture,
) -> None:
    route = replay_fixture(CONSTRAINT, "DS-059358")
    answer = await api.sdmx.content_constraint_query(
        "ESTAT", "DS-059358", version="1.0", base_url=COMEXT_BASE_URL
    )
    assert sent_urls(route) == [recorded_url(CONSTRAINT, "DS-059358")]
    (constraint,) = answer.payload.constraints
    assert constraint.key_values["freq"] == ["A"]


def test_the_paths_take_upstream_s_segments() -> None:
    assert api.sdmx.dataflow_path("ESTAT", "all") == "sdmx/2.1/dataflow/ESTAT/all"
    assert api.sdmx.dataflow_path("ESTAT", "APRO_MK_COLA", "1.0") == (
        "sdmx/2.1/dataflow/ESTAT/APRO_MK_COLA/1.0"
    )
    assert api.sdmx.content_constraint_path("ESTAT", "DS-059358", "1.0") == (
        "sdmx/2.1/contentconstraint/ESTAT/DS-059358/1.0"
    )


# get_dataset_structure


def test_get_dataset_structure_apro_mk_cola(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(DATAFLOW, "apro_mk_cola")
    before = datetime.now(UTC)
    result = get_dataset_structure("apro_mk_cola")
    after = datetime.now(UTC)
    assert sent_urls(route) == [recorded_url(DATAFLOW, "apro_mk_cola")], "one request"
    record = result.data
    assert isinstance(record, DatasetStructure)
    assert record.id == "APRO_MK_COLA"
    assert record.label == "Production of main cows' milk products - annual data"
    assert record.update_data == datetime(2026, 11, 5, 11, 0, tzinfo=CET)
    assert record.update_structure == datetime(2026, 3, 9, 23, 0, tzinfo=CET)
    assert record.obs_count == 9502
    assert (record.obs_period_overall_oldest, record.obs_period_overall_latest) == ("1968", "2025")
    assert [
        (d.id, d.position, d.codelist, d.codelist_version, d.code_count) for d in record.dimensions
    ] == [
        ("freq", 1, "FREQ", "3.9", 1),
        ("milkitem", 2, "MILKITEM", "4.0", 3),
        ("dairyprod", 3, "DAIRYPROD", "4.1", 10),
        ("unit", 4, "UNIT", "84.0", 2),
        ("geo", 5, "GEO", "28.1", 45),
        ("TIME_PERIOD", 6, None, None, None),
    ]
    assert record.dimensions[4].label == "Geopolitical entity (reporting)"
    assert record.dimensions[5].label == "Time"
    assert result.meta.endpoint == "dataflowQuery"
    assert result.meta.vintage == "2026-11-05T11:00:00+0100"
    assert result.meta.published_at == record.update_data
    assert result.meta.published_at_naive is False
    assert result.meta.request == {"dataset_code": "apro_mk_cola", "lang": "EN"}
    assert result.meta.notes == []
    assert result.meta.total is None
    assert_time_between(result.meta.retrieved_at, before, after)


def test_get_dataset_structure_in_french(replay_fixture: ReplayFixture) -> None:
    """The answer holds every language, so ``lang`` sends nothing and picks the names."""
    route = replay_fixture(DATAFLOW, "apro_mk_cola")
    result = get_dataset_structure("APRO_MK_COLA", lang=cast(Lang, "FR"))
    assert sent_urls(route) == [recorded_url(DATAFLOW, "apro_mk_cola")]
    assert result.data.label == "Collecte de lait de vache et produits obtenus - données annuelles"
    assert result.data.dimensions[4].label == "Entité géopolitique (déclarante)"
    assert result.meta.request == {"dataset_code": "APRO_MK_COLA", "lang": "FR"}


def test_get_dataset_structure_ds_045409_on_the_comext_base(
    replay_fixture: ReplayFixture,
) -> None:
    """Two requests: the dataflow with its data structure, and the content constraint, the
    sample of chapter 12, whose numbers of codes the record counts."""
    dataflow = replay_fixture(DATAFLOW, "DS-045409")
    constraint = replay_fixture(CONSTRAINT, "DS-045409")
    before = datetime.now(UTC)
    result = get_dataset_structure("ds-045409")
    after = datetime.now(UTC)
    assert sent_urls(dataflow) == [recorded_url(DATAFLOW, "DS-045409")]
    assert sent_urls(constraint) == [recorded_url(CONSTRAINT, "DS-045409")]
    record = result.data
    assert record.id == "DS-045409"
    assert record.label == "EU trade since 1988 by HS2-4-6 and CN8"
    assert [d.id for d in record.dimensions] == TRADE_DIMENSIONS
    assert [(d.codelist, d.codelist_version) for d in record.dimensions][3] == ("CXT_NC", "11.0")
    values = sample_values()
    assert {d.id: d.code_count for d in record.dimensions} == {
        name: len(codes) for name, codes in values.items()
    }
    assert {d.label for d in record.dimensions} == {None}
    assert (record.obs_count, record.obs_period_overall_oldest) == (None, None)
    assert result.meta.vintage == "2026-11-13T11:00:00+0100"
    assert result.meta.notes == [tasks.COMEXT_COUNTS]
    assert "references=children" in tasks.COMEXT_COUNTS, "the note says what was asked"
    assert_time_between(result.meta.retrieved_at, before, after)


def test_get_dataset_structure_unknown_dataset(replay_fixture: ReplayFixture) -> None:
    """Eurostat answers a dataflow it does not hold with a SOAP fault at HTTP 404
    (``docs/upstream/OBSERVED.md``, "A structure query answers an unknown dataflow with a
    SOAP fault")."""
    route = replay_fixture(DATAFLOW, "unknown_dataset")
    with pytest.raises(NotFoundError) as refused:
        get_dataset_structure("apro_mk_xxxx")
    assert sent_urls(route) == [recorded_url(DATAFLOW, "unknown_dataset")]
    message = str(refused.value)
    assert message.startswith(
        "Eurostat holds no dataset for get_dataset_structure(dataset_code='apro_mk_xxxx'): the "
        "request was sent, and Eurostat answered that APRO_MK_XXXX is not available. Did you "
        "mean apro_mk_"
    )
    assert message.endswith(tasks.FIND_A_DATASET)


@pytest.mark.parametrize("code", ["", " ", ".", "..", "all", "ALL"])
def test_get_dataset_structure_refuses_a_code_that_names_no_dataset(
    respx_mock: respx.MockRouter, code: str
) -> None:
    with pytest.raises(InvalidRequestError, match=f"names no dataset.*{UNSENT}"):
        get_dataset_structure(code)
    with pytest.raises(InvalidRequestError, match="names no dataset"):
        list_dataset_codes(code)
    assert not respx_mock.calls


def test_get_dataset_structure_refuses_another_language(respx_mock: respx.MockRouter) -> None:
    with pytest.raises(InvalidRequestError, match=f"lang='IT' is not one of .*{UNSENT}"):
        get_dataset_structure("apro_mk_cola", lang=cast(Lang, "IT"))
    assert not respx_mock.calls


# list_dataset_codes


def test_list_dataset_codes_apro_mk_cola(replay_fixture: ReplayFixture) -> None:
    """Every code of the cut codelists, in key order, with no period: the main base's answer
    lists none."""
    route = replay_fixture(DATAFLOW, "apro_mk_cola")
    before = datetime.now(UTC)
    result = list_dataset_codes("apro_mk_cola")
    after = datetime.now(UTC)
    assert sent_urls(route) == [recorded_url(DATAFLOW, "apro_mk_cola")], "one request"
    rows = result.data
    assert all(isinstance(row, DatasetCode) for row in rows)
    assert [row.dimension for row in rows] == (
        ["freq"] + ["milkitem"] * 3 + ["dairyprod"] * 10 + ["unit"] * 2 + ["geo"] * 45
    )
    assert rows[0] == DatasetCode(dimension="freq", code="A", label="Annual")
    assert DatasetCode(dimension="geo", code="AT", label="Austria") in rows
    assert result.meta.endpoint == "dataflowQuery"
    assert result.meta.vintage == "2026-11-05T11:00:00+0100"
    assert result.meta.request == {"dataset_code": "apro_mk_cola", "lang": "EN"}, "None left out"
    assert result.meta.notes == [tasks.NO_PERIODS]
    assert_time_between(result.meta.retrieved_at, before, after)


def test_list_dataset_codes_keeps_a_dimension_and_a_search(replay_fixture: ReplayFixture) -> None:
    replay_fixture(DATAFLOW, "apro_mk_cola")
    geo = list_dataset_codes("apro_mk_cola", dimension="GEO")
    assert {row.dimension for row in geo.data} == {"geo"}
    assert len(geo.data) == 45
    assert geo.meta.notes == []
    austria = list_dataset_codes("apro_mk_cola", search="österreich", lang=Lang.DE)
    assert austria.data == [DatasetCode(dimension="geo", code="AT", label="Österreich")]


def test_list_dataset_codes_lists_no_period_on_the_main_base(replay_fixture: ReplayFixture) -> None:
    """The note says what was asked, the dataflow with ``detail=referencepartial``, and where
    the periods stand: one request more, which the task does not send, would ask the content
    constraint for them, and ``get_dataset_structure`` gives the first and last."""
    replay_fixture(DATAFLOW, "apro_mk_cola")
    result = list_dataset_codes("apro_mk_cola", dimension="time")
    assert result.data == []
    assert result.meta.notes == [tasks.NO_PERIODS]
    assert "detail=referencepartial" in tasks.NO_PERIODS
    assert "contentConstraintQuery" in tasks.NO_PERIODS
    assert "get_dataset_structure" in tasks.NO_PERIODS


def test_list_dataset_codes_refuses_a_dimension_the_dataset_lacks(
    replay_fixture: ReplayFixture,
) -> None:
    """Refused after the dataflow, the one request that tells the dimensions."""
    route = replay_fixture(DATAFLOW, "DS-045409")
    with pytest.raises(InvalidRequestError) as refused:
        list_dataset_codes("DS-045409", dimension="geo")
    assert str(refused.value) == (
        "DS-045409 has no dimension 'geo', which list_dataset_codes(dataset_code='DS-045409', "
        "dimension='geo') asks for: its dimensions are freq, reporter, partner, product, flow, "
        "indicators, TIME_PERIOD. Its dataflow was asked of Eurostat to learn them, and "
        "nothing more."
    )
    assert len(sent_urls(route)) == 1, "no content constraint is asked"


def test_list_dataset_codes_ds_059358_indicators(replay_fixture: ReplayFixture) -> None:
    """Two requests; the labels come from the package's copy of CXT_INDICATORS."""
    dataflow = replay_fixture(DATAFLOW, "DS-059358")
    constraint = replay_fixture(CONSTRAINT, "DS-059358")
    result = list_dataset_codes("DS-059358", dimension="indicators")
    assert sent_urls(dataflow) == [recorded_url(DATAFLOW, "DS-059358")]
    assert sent_urls(constraint) == [recorded_url(CONSTRAINT, "DS-059358")]
    packaged = {code.code: code.label for code in params.codes("cxt_indicators")}
    assert result.data
    assert {row.dimension for row in result.data} == {"indicators"}
    assert all(row.label == packaged[row.code] for row in result.data)
    assert result.meta.endpoint == "contentConstraintQuery"
    assert result.meta.vintage == "2026-10-20T11:00:00+0200"
    assert result.meta.published_at == datetime(2026, 10, 20, 11, 0, tzinfo=CEST)
    assert result.meta.notes == [tasks.COMEXT_LABELS]
    fetched = params.packaged("cxt_indicators").fetched
    assert result.meta.retrieved_at == fetched, "the oldest answer: the packaged copy"


def test_list_dataset_codes_ds_045409_product_search(replay_fixture: ReplayFixture) -> None:
    """The products of chapter 12 that the sample keeps, narrowed by ``search``, labelled
    from the package's copy of CXT_NC without a request of its own."""
    replay_fixture(DATAFLOW, "DS-045409")
    replay_fixture(CONSTRAINT, "DS-045409")
    result = list_dataset_codes("DS-045409", dimension="product", search="1201")
    assert [row.code for row in result.data] == [
        code for code in sample_values()["product"] if "1201" in code
    ]
    soya = next(row for row in result.data if row.code == "1201")
    assert soya.label == "Soya beans, whether or not broken"


def test_list_dataset_codes_ds_045409_asks_cxt_freq_of_eurostat(
    replay_fixture: ReplayFixture,
) -> None:
    """Without a dimension every codelist's labels are read: CXT_FREQ, which the package
    does not carry, from the Comext base, the others from the package's copies; a period has
    no label."""
    replay_fixture(DATAFLOW, "DS-045409")
    replay_fixture(CONSTRAINT, "DS-045409")
    freq = replay_fixture("code_list_query", "CXT_FREQ")
    result = list_dataset_codes("DS-045409")
    assert sent_urls(freq) == [recorded_url("code_list_query", "CXT_FREQ")]
    values = sample_values()
    assert [row.dimension for row in result.data] == [
        name for name in TRADE_DIMENSIONS for _ in values[name]
    ]
    assert result.data[0].dimension == "freq"
    assert result.data[0].label is not None
    periods = [row for row in result.data if row.dimension == "TIME_PERIOD"]
    assert periods
    assert {row.label for row in periods} == {None}


# Over MCP and HTTP


@pytest.mark.anyio
async def test_get_dataset_structure_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    replay_fixture(DATAFLOW, "apro_mk_cola")
    payload = await mcp_call(
        server, "eurostat_get_dataset_structure", {"dataset_code": "apro_mk_cola"}
    )
    assert "note" not in payload
    assert payload["data"]["id"] == "APRO_MK_COLA"
    assert [d["id"] for d in payload["data"]["dimensions"]] == MILK_DIMENSIONS
    assert payload["data"]["update_data"] == "2026-11-05T11:00:00+01:00"
    assert payload["meta"]["endpoint"] == "dataflowQuery"


@pytest.mark.anyio
async def test_list_dataset_codes_tool_cuts_ds_045409_with_its_note(
    replay_fixture: ReplayFixture,
) -> None:
    """DS-045409's codes come cut within the result cap, with a note that names
    ``dimension`` and ``search``, and no ``offset``: the tool is not paged."""
    replay_fixture(DATAFLOW, "DS-045409")
    replay_fixture(CONSTRAINT, "DS-045409")
    replay_fixture("code_list_query", "CXT_FREQ")
    cap = tasks.MCP_CAPS["list_dataset_codes"]
    assert not cap.paged
    payload = await mcp_call(server, "eurostat_list_dataset_codes", {"dataset_code": "DS-045409"})
    shown = len(payload["data"])
    assert 0 < shown <= cap.max_rows
    assert payload["note"].startswith(f"showing {shown} of ")
    assert (
        "pass dimension, one of the dataset's dimensions (geo, product), or search"
        in payload["note"]
    )
    assert "offset" not in payload["note"]


@pytest.mark.anyio
async def test_list_dataset_codes_tool_answers_a_dimension_whole(
    replay_fixture: ReplayFixture,
) -> None:
    replay_fixture(DATAFLOW, "DS-045409")
    replay_fixture(CONSTRAINT, "DS-045409")
    payload = await mcp_call(
        server,
        "eurostat_list_dataset_codes",
        {"dataset_code": "DS-045409", "dimension": "product", "search": "1201"},
    )
    assert "note" not in payload
    assert {row["dimension"] for row in payload["data"]} == {"product"}


@pytest.mark.anyio
async def test_get_dataset_structure_tool_answers_an_unknown_dataset_as_text(
    replay_fixture: ReplayFixture,
) -> None:
    replay_fixture(DATAFLOW, "unknown_dataset")
    text = await mcp_call_text(
        server, "eurostat_get_dataset_structure", {"dataset_code": "apro_mk_xxxx"}
    )
    assert text.startswith("error: NotFoundError: Eurostat holds no dataset for ")


def test_get_dataset_structure_route_end_to_end(replay_fixture: ReplayFixture) -> None:
    replay_fixture(DATAFLOW, "apro_mk_cola")
    replay_fixture(DATAFLOW, "unknown_dataset")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answer = http.get(
            "/eurostat/get_dataset_structure", params={"dataset_code": "apro_mk_cola"}
        )
        refused = http.get(
            "/eurostat/get_dataset_structure", params={"dataset_code": "apro_mk_xxxx"}
        )
    assert answer.status_code == 200
    assert answer.json()["data"]["obs_count"] == 9502
    assert refused.status_code == 404


def update_data_changed(text: str) -> httpx.Response:
    """NOT RECORDED: apro_mk_cola's recorded answer with the title of its ``UPDATE_DATA``
    annotation changed in memory to ``text``, a form Eurostat was not seen to send, served at
    its own URL (conventions §10, kind 4)."""
    fixture = load_fixture(FIXTURES / DATAFLOW / "apro_mk_cola.json")
    printed = "2026-11-05T11:00:00+0100"
    annotation = f"{printed}</c:AnnotationTitle><c:AnnotationType>UPDATE_DATA<"
    assert fixture.response.body.count(annotation) == 1
    body = fixture.response.body.replace(annotation, annotation.replace(printed, text))
    return response_from_fixture(
        fixture.model_copy(update={"response": fixture.response.model_copy(update={"body": body})})
    )


def declaration_changed(encoding: str) -> httpx.Response:
    """NOT RECORDED: apro_mk_cola's recorded answer with its XML declaration's encoding
    changed in memory to ``encoding``, a form Eurostat was not seen to send, served at its own
    URL (conventions §10, kind 4)."""
    fixture = load_fixture(FIXTURES / DATAFLOW / "apro_mk_cola.json")
    declared = '<?xml version="1.0" encoding="UTF-8"?>'
    assert fixture.response.body.startswith(declared)
    body = fixture.response.body.replace(declared, declared.replace("UTF-8", encoding), 1)
    return response_from_fixture(
        fixture.model_copy(update={"response": fixture.response.model_copy(update={"body": body})})
    )


@pytest.mark.anyio
@pytest.mark.parametrize("tool", ["eurostat_get_dataset_structure", "eurostat_list_dataset_codes"])
async def test_a_tool_answers_an_unreadable_encoding_as_text(
    respx_mock: respx.MockRouter, tool: str
) -> None:
    respx_mock.get(url__startswith=MILK_DATAFLOW).mock(return_value=declaration_changed("nonsense"))
    text = await mcp_call_text(server, tool, {"dataset_code": "apro_mk_cola"})
    assert text == f"error: ValidationError: {UNREADABLE}"


UNREAD_UPDATE = "eurostat dataflowQuery: UPDATE_DATA is no ISO 8601 time"
MILK_DATAFLOW = f"{BASE_URL}/{api.sdmx.dataflow_path('ESTAT', 'APRO_MK_COLA')}"


@pytest.mark.parametrize("task", [get_dataset_structure, list_dataset_codes])
def test_an_update_that_is_no_iso_time_is_refused_as_validation_error(
    respx_mock: respx.MockRouter, task: Any
) -> None:
    """Core's error for an answer the package cannot read, naming the annotation and never
    its text (conventions §5)."""
    respx_mock.get(url__startswith=MILK_DATAFLOW).mock(
        return_value=update_data_changed("05/11/26 11:00:00")
    )
    with pytest.raises(ValidationError) as refused:
        task("apro_mk_cola")
    assert str(refused.value) == UNREAD_UPDATE
    assert refused.value.__cause__ is None
    assert len(respx_mock.calls) == 1


@pytest.mark.parametrize("task", [get_dataset_structure, list_dataset_codes])
def test_an_update_without_a_zone_is_kept_as_printed(
    respx_mock: respx.MockRouter, task: Any
) -> None:
    """A time printed without a zone stays naive, flagged, and no zone is invented
    (sdk-core ADR-0041, decision 2), as ``download_dataset`` keeps its ``LAST UPDATE``."""
    respx_mock.get(url__startswith=MILK_DATAFLOW).mock(
        return_value=update_data_changed("2026-11-05T11:00:00")
    )
    result = task("apro_mk_cola")
    assert result.meta.vintage == "2026-11-05T11:00:00"
    assert result.meta.published_at == datetime(2026, 11, 5, 11, 0)
    assert result.meta.published_at_naive is True
    if isinstance(result.data, DatasetStructure):
        assert result.data.update_data == result.meta.published_at


@pytest.mark.anyio
async def test_get_dataset_structure_tool_answers_an_unread_update_as_text(
    respx_mock: respx.MockRouter,
) -> None:
    respx_mock.get(url__startswith=MILK_DATAFLOW).mock(
        return_value=update_data_changed("05/11/26 11:00:00")
    )
    text = await mcp_call_text(
        server, "eurostat_get_dataset_structure", {"dataset_code": "apro_mk_cola"}
    )
    assert text == f"error: ValidationError: {UNREAD_UPDATE}"


def test_the_hints_name_the_two_tasks() -> None:
    """The refusal of ``list_codes`` sends a caller to the codes a dataset holds, and
    ``download_dataset``'s ``key`` to the dimensions in key order, where the two tasks give
    them (https://github.com/xippios/sdk-eurostat/issues/41)."""
    assert (
        "list_dataset_codes (over MCP, the tool eurostat_list_dataset_codes)"
        in tasks.CODES_OF_A_DATASET
    )
    assert "get_data" not in tasks.CODES_OF_A_DATASET
    download = " ".join((tasks.download_dataset_async.__doc__ or "").split())
    assert "as ``get_dataset_structure`` lists them" in download
    assert "get_data``'s cube" not in download


def test_list_dataset_codes_states_where_the_main_base_s_periods_stand() -> None:
    description = " ".join((tasks.list_dataset_codes_async.__doc__ or "").split("Args:")[0].split())
    assert '``"time"`` lists no period on the main base' in description


def test_list_dataset_codes_says_that_it_filters_after_the_fetch() -> None:
    """The tool's description says that the package applies ``dimension`` after the fetch,
    and which requests a call sends whatever it names (conventions §2; sdk-core ADR-0061,
    decision 2)."""
    description = " ".join((tasks.list_dataset_codes_async.__doc__ or "").split("Args:")[0].split())
    assert "applies ``dimension`` and ``search`` after the fetch" in description
    assert "whatever ``dimension`` names" in description


def test_the_descriptions_state_the_most_requests() -> None:
    """Each task that spends more than one request states the most that one call spends,
    retries counted, in its tool's description, under 1,000 characters (conventions §8)."""
    for task, most in (
        (tasks.get_data_async, "eight at most with the client's retries"),
        (tasks.get_dataset_structure_async, "eight at most with the client's retries"),
        (tasks.list_dataset_codes_async, "48 with the client's retries"),
    ):
        description = " ".join((task.__doc__ or "").split("Args:")[0].split())
        assert most in description
        assert len(description) < 1000


def test_a_recorded_structure_answer_is_sdmx_ml() -> None:
    """The recorded answers carry SDMX-ML's structure media type, the default the wrappers
    leave in place by sending no ``format``."""
    for endpoint, case in ((DATAFLOW, "apro_mk_cola"), (CONSTRAINT, "DS-059358")):
        headers = dict(load_fixture(FIXTURES / endpoint / f"{case}.json").response.headers)
        assert headers["content-type"].startswith("application/vnd.sdmx.structure+xml")


def test_the_sample_s_fixture_holds_its_provenance() -> None:
    """The sample keeps the recorded request and headers, so its URL and time stand beside
    the whole answer's size and sha256."""
    data: dict[str, Any] = json.loads((FIXTURES / CONSTRAINT / "DS-045409.json").read_text())
    assert (
        data["request"]["url"]
        == f"{COMEXT_BASE_URL}/sdmx/2.1/contentconstraint/ESTAT/DS-045409/1.0"
    )
    assert data["recorded_at"].startswith("2026-12-03")
    assert {name for name, _ in data["response"]["headers"]} >= {"date", "content-type"}
