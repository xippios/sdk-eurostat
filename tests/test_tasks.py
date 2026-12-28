"""Replay tests on recorded fixtures, at least one per task (conventions §10).

``/add-endpoint`` and ``/record-fixture`` add them.

The fixtures are ``tests/fixtures/get_data/<case>.json``, recorded on the main base, and its
``DS-*`` cases, recorded on the Comext base, each with its day in ``recorded_at``; each test
sends exactly the recorded URL, parameter order included. The user guide's documented
asynchronous ``warning``, which Eurostat answers in another shape
(``docs/upstream/OBSERVED.md``, "The asynchronous answer comes as an `error` array"), keeps
a test that serves its documented body. ``list_datasets``, ``list_folders``,
``list_dataflows``, and ``list_codes`` for a packaged codelist in English, send nothing:
their tests read the packaged files under
``src/xippios/eurostat/reference/`` and take the expected values from them. What
``list_codes`` asks of Eurostat replays ``tests/fixtures/code_list_query/<case>.json``, a
codelist of each base, French and German labels, an older version and the main base's
refusal of a codelist it does not serve. The bulk task ``download_dataset`` replays
``tests/fixtures/data_query/<case>.json``, the SDMX 2.1 data query recorded with
``compressed=true`` (a gzip file) and without it, on the main base and on the Comext base,
through core's ``download``: each setting of the query alone on apro_mk_cola's slice, the
JSON-stat form among them, a whole dataset without a key and ``lastNObservations`` with
``+`` in the key; the refusals of two queued queries and of an extraction too
big replay the answers recorded on the Comext base for ``DS-045409``. A refused ``DS-``
query whose filter names no dimension replays the refusal and the dataset's dataflow,
``tests/fixtures/dataflow_query/DS-059358.json``, and a URL too long the two lengths of
``demo_r_gind3``.

The package serves the four tasks that the boundary of a source package leaves it
(sdk-core ``docs/conventions.md`` §14, sentence 4; sdk-core ADR-0060, decision 8): the
slices, the production and trade tasks and the lists cut from one codelist left in
0.4.0, and ``get_data``, ``download_dataset`` and ``list_codes`` take the same datasets,
codes and codelists. ``get_dataset_structure`` and ``list_dataset_codes``, which read a
dataset's structure, have their tests in ``tests/test_structure.py``.
"""

import importlib.util
import inspect
import json
import re
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from xippios.core import (
    Downloaded,
    InvalidRequestError,
    NotFoundError,
    QueryTooLarge,
    UnknownCode,
    UpstreamError,
    ValidationError,
)
from xippios.core.client import Answer, cache_key
from xippios.core.testing import (
    CLOCK_SLACK,
    REDACTED,
    Fixture,
    ReplayFixture,
    assert_time_between,
    load_fixture,
    mcp_call,
    mcp_call_text,
    sent_urls,
)

import xippios.eurostat
from xippios.eurostat import (
    api,
    download_dataset,
    get_data,
    list_codes,
    list_dataflows,
    list_datasets,
    list_folders,
    models,
    params,
    tasks,
)
from xippios.eurostat._client import BASE_URL, COMEXT_BASE_URL, config
from xippios.eurostat.errors import AsynchronousResponse
from xippios.eurostat.http import router
from xippios.eurostat.mcp import server
from xippios.eurostat.models import (
    Code,
    ComextDataflow,
    Cube,
    DataFormat,
    Dataset,
    Detail,
    Folder,
    GeoLevel,
    Label,
    Lang,
    LeafType,
    ReturnData,
)
from xippios.eurostat.parse import parse_json_stat, parse_sdmx_csv

FIXTURES = Path(__file__).parent / "fixtures"
GUIDE = Path(__file__).parents[1] / "docs" / "upstream" / "user-guide" / "api-detailed-guidelines"
GET_DATA = "get_data"
CEST = timezone(timedelta(hours=2))
UNSENT = "Nothing was sent."
"""The sentence of every refusal before a request (conventions §5)."""


def recorded_url(case: str) -> str:
    return load_fixture(FIXTURES / GET_DATA / f"{case}.json").request.url


def recorded_updated(case: str) -> str:
    body = json.loads(load_fixture(FIXTURES / GET_DATA / f"{case}.json").response.body)
    updated: str = body["updated"]
    return updated


def test_get_data_apro_mk_cola(replay_fixture: ReplayFixture) -> None:
    case = "apro_mk_cola_AT_2022_2023"
    route = replay_fixture(GET_DATA, case)
    before = datetime.now(UTC)
    result = tasks.get_data("apro_mk_cola", filters={"geo": "AT", "time": ["2022", "2023"]})
    after = datetime.now(UTC)
    assert sent_urls(route) == [recorded_url(case)]
    assert isinstance(result.data, Cube)
    assert result.data.id == ["freq", "milkitem", "dairyprod", "unit", "geo", "time"]
    assert result.data.size == [1, 3, 10, 2, 1, 2]
    assert result.meta.source == "eurostat"
    assert result.meta.endpoint == "getData"
    assert result.meta.published_at == datetime(2026, 10, 5, 23, 0, tzinfo=CEST)
    assert result.meta.published_at == result.data.updated
    assert result.meta.published_at.utcoffset() == timedelta(hours=2)
    assert result.meta.published_at_naive is False, "a zoned updated is no naive time"
    assert result.meta.vintage == "2026-10-05T23:00:00+0200" == recorded_updated(case)
    assert result.meta.request == {
        "dataset_code": "apro_mk_cola",
        "filters": {"geo": "AT", "time": ["2022", "2023"]},
        "lang": "EN",
    }
    assert result.meta.names == {"geo": {"AT": label("geo", "AT")}}, "time names no code"
    assert result.meta.total is None
    assert result.meta.tenant is None
    assert_time_between(result.meta.retrieved_at, before, after)


def test_get_data_answers_a_repeated_request_from_the_cache(replay_fixture: ReplayFixture) -> None:
    """The same request twice is one request on the wire: the client's cache answers the
    second, whose ``meta.retrieved_at`` is the time the first answer was stored
    (conventions §4; sdk-core ADR-0037 decision 5), within the readings around the first call. The
    testing plugin clears the cache around each test, so the first call is a miss."""
    case = "apro_mk_cola_AT_2022_2023"
    route = replay_fixture(GET_DATA, case)
    filters = {"geo": "AT", "time": ["2022", "2023"]}
    before = datetime.now(UTC)
    first = tasks.get_data("apro_mk_cola", filters=filters)
    after = datetime.now(UTC)
    second = tasks.get_data("apro_mk_cola", filters=filters)
    assert sent_urls(route) == [recorded_url(case)], "one request on the wire"
    assert config.cache is not None
    entry = config.cache.get(cache_key("GET", httpx.URL(recorded_url(case))))
    assert entry is not None
    assert second.meta.retrieved_at == datetime.fromtimestamp(entry.stored_at, UTC)
    assert_time_between(first.meta.retrieved_at, before, after)
    assert_time_between(second.meta.retrieved_at, before, after)
    assert abs(second.meta.retrieved_at - first.meta.retrieved_at) <= CLOCK_SLACK
    assert second.data == first.data
    assert second.meta.model_dump(exclude={"retrieved_at"}) == first.meta.model_dump(
        exclude={"retrieved_at"}
    )


def test_get_data_apro_cpnh1_since_until(replay_fixture: ReplayFixture) -> None:
    case = "apro_cpnh1_AT_2022_2023"
    route = replay_fixture(GET_DATA, case)
    result = tasks.get_data(
        "apro_cpnh1", filters={"geo": "AT"}, since_time_period="2022", until_time_period="2023"
    )
    assert sent_urls(route) == [recorded_url(case)]
    assert result.data.id == ["freq", "crops", "strucpro", "geo", "time"]
    assert result.data.dimension["time"].category.index == {"2022": 0, "2023": 1}
    assert result.meta.published_at == datetime(2026, 9, 28, 23, 0, tzinfo=CEST)
    assert result.meta.vintage == "2026-09-28T23:00:00+0200" == recorded_updated(case)
    assert result.meta.request == {
        "dataset_code": "apro_cpnh1",
        "filters": {"geo": "AT"},
        "lang": "EN",
        "since_time_period": "2022",
        "until_time_period": "2023",
    }


def test_get_data_ef_m_farmleg_last_periods(replay_fixture: ReplayFixture) -> None:
    case = "ef_m_farmleg_AT_HLD_last_2"
    route = replay_fixture(GET_DATA, case)
    result = tasks.get_data(
        "ef_m_farmleg", filters={"geo": "AT", "unit": "HLD"}, last_time_period=2
    )
    assert sent_urls(route) == [recorded_url(case)]
    assert result.data.id[-2:] == ["geo", "time"]
    assert result.data.dimension["unit"].category.label == {"HLD": "Holding"}
    assert result.data.dimension["time"].category.index == {"2020": 0, "2023": 1}
    assert result.meta.published_at == datetime(2026, 6, 17, 23, 0, tzinfo=CEST)
    assert result.meta.vintage == "2026-06-17T23:00:00+0200" == recorded_updated(case)
    assert result.meta.request == {
        "dataset_code": "ef_m_farmleg",
        "filters": {"geo": "AT", "unit": "HLD"},
        "lang": "EN",
        "last_time_period": 2,
    }
    assert result.meta.names == {
        "geo": {"AT": label("geo", "AT")},
        "unit": {"HLD": label("unit", "HLD")},
    }


def label(codelist: str, code: str) -> str:
    """The label of ``code`` in the packaged ``codelist``, as its file holds it."""
    return str(
        next(
            record["label"]
            for record in packaged_file(codelist)["records"]
            if record["code"] == code
        )
    )


def test_get_data_refuses_a_code_its_codelist_lacks_before_sending(
    respx_mock: respx.MockRouter,
) -> None:
    """The call of the recorded empty cube ``unknown_code`` (``geo=XX``): GEO,
    the one packaged codelist that feeds the main base's ``geo``, lacks ``XX``, so the call
    is refused before its request by core's check of a packaged list, saying that nothing
    was sent (conventions §5; the maintainer's decision of 2026-11-27 on
    https://github.com/xippios/sdk-eurostat/issues/82). The recording stays the evidence of
    what Eurostat answers such a code."""
    assert "&geo=XX&time=2023" in recorded_url("unknown_code")
    with pytest.raises(UnknownCode) as refused:
        get_data("apro_mk_cola", filters={"geo": "XX", "time": "2023"})
    assert (refused.value.param, refused.value.value, refused.value.list_name) == (
        "geo",
        "XX",
        "GEO",
    )
    message = str(refused.value)
    assert message.startswith(
        f"'XX' is not a geo in the packaged GEO list (fetched {fetched('geo'):%Y-%m-%d}). {UNSENT} "
    )
    assert tasks.UNKNOWN_FILTER_CODE in message
    assert not respx_mock.calls, "refused before any request"


def test_get_data_ds_059358_refuses_a_reporter_its_codelist_lacks(
    respx_mock: respx.MockRouter,
) -> None:
    """The call of the recorded empty cube ``DS-059358_unknown_code`` (``reporter=XX``): on
    the Comext base CXT_FREE_ISO is the one packaged codelist that feeds
    ``reporter``, so ``XX`` is refused before the request, and ``product``, which three
    codelists feed, is not checked."""
    assert "&reporter=XX&product=10411200&" in recorded_url("DS-059358_unknown_code")
    with pytest.raises(UnknownCode) as refused:
        get_data(
            "DS-059358",
            filters={"reporter": "XX", "product": "10411200"},
            since_time_period="2022",
            until_time_period="2023",
        )
    assert str(refused.value).startswith(
        "'XX' is not a reporter in the packaged CXT_FREE_ISO list (fetched "
        f"{fetched('cxt_free_iso'):%Y-%m-%d}). {UNSENT} "
    )
    assert not respx_mock.calls, "refused before any request"


@pytest.mark.parametrize(
    ("filters", "refused"),
    [
        ({"geo": ["AT", "XX"]}, ("geo", "XX")),
        ({"geo": "XX", "unit": "NO_SUCH_UNIT"}, ("geo", "XX")),
        ({"unit": "NO_SUCH_UNIT", "geo": "XX"}, ("unit", "NO_SUCH_UNIT")),
        ({"time": "2023", "MILKITEM": "NO_SUCH_ITEM"}, ("MILKITEM", "NO_SUCH_ITEM")),
    ],
    ids=["a-list", "geo-first", "unit-first", "a-key-in-capitals"],
)
def test_get_data_refuses_the_first_code_that_a_codelist_lacks(
    respx_mock: respx.MockRouter, filters: dict[str, Any], refused: tuple[str, str]
) -> None:
    """One refusal names the first problem it finds, in the caller's order: the first key
    whose code its codelist lacks, and in a list its first such code (sdk-core ADR-0061,
    decision 7). A dimension code is compared without case, as the Statistics API takes it
    ("DIMENSION_CODE and VALUE are case-insensitive", api-statistics.md), and named as the
    caller wrote it."""
    with pytest.raises(UnknownCode) as error:
        get_data("apro_mk_cola", filters=filters)
    assert (error.value.param, error.value.value) == refused
    assert not respx_mock.calls, "refused before any request"


def test_get_data_sends_a_checked_code_as_given(replay_fixture: ReplayFixture) -> None:
    """A code is compared with its codelist without case, as the Statistics API compares it,
    and sent, recorded in ``meta.request`` and named in ``meta.names`` as the caller gave it
    (conventions §5; sdk-core ADR-0067, decision 2). NOT RECORDED: the recorded answer to
    ``geo=AT`` served at the URL of ``GEO=at``, which Eurostat answers alike, since
    "DIMENSION_CODE and VALUE are case-insensitive" (api-statistics.md) (conventions §10,
    kind 3)."""
    url = recorded_url("apro_mk_cola_AT_2022_2023").replace("&geo=AT&", "&GEO=at&")
    route = replay_fixture(GET_DATA, "apro_mk_cola_AT_2022_2023", url=url)
    result = get_data("apro_mk_cola", filters={"GEO": "at", "time": ["2022", "2023"]})
    assert sent_urls(route) == [url]
    assert result.meta.request["filters"] == {"GEO": "at", "time": ["2022", "2023"]}
    assert result.meta.names == {"GEO": {"at": label("geo", "AT")}}


def test_get_data_checks_the_dimensions_that_one_codelist_of_its_base_feeds() -> None:
    """The keys checked before the request, by the base that serves the dataset: the twelve
    codelists of the main base, one for each of its dimensions, and of the Comext base
    ``reporter``, ``flow`` and ``indicators``. ``product``, which CXT_PRODCOM2_SOLD,
    CXT_PRODCOM2_TOTAL and CXT_NC feed, and ``partner``, the ``param`` of no packaged list,
    go unchecked, and so does a key of one base on a dataset of the other, ``freq`` on a
    ``DS-`` dataset among them, whose CXT_FREQ is not packaged (conventions §5: "A code
    sent under a coding system the packaged list does not hold goes unchecked")."""
    main = {
        origin.param: codelist
        for codelist, origin in params.CODELISTS.items()
        if origin.base_url == BASE_URL
    }
    assert len(main) == 12
    checked = tasks.CHECKED_FILTERS
    assert checked == {
        BASE_URL: main,
        COMEXT_BASE_URL: {
            "indicators": "CXT_INDICATORS",
            "reporter": "CXT_FREE_ISO",
            "flow": "CXT_EU_FLUX",
        },
    }


def test_get_data_sends_a_product_unchecked(replay_fixture: ReplayFixture) -> None:
    """``product`` is the ``param`` of three packaged codelists, so its code is sent
    unchecked, and a cube without a cell answers it with ``NotFoundError``, after the
    request. NOT RECORDED: the recorded empty cube of ``DS-059358_unknown_code`` served at
    the URL of an unlisted product with the reporter AT, which Eurostat answers alike, since
    it answers a code that matches nothing with an empty cube, as that recording holds for
    ``reporter=XX`` (conventions §10, kind 3)."""
    url = recorded_url("DS-059358_unknown_code").replace(
        "&reporter=XX&product=10411200&", "&reporter=AT&product=NO_SUCH_PRODUCT&"
    )
    route = replay_fixture(GET_DATA, "DS-059358_unknown_code", url=url)
    with pytest.raises(NotFoundError) as refused:
        get_data(
            "DS-059358",
            filters={"reporter": "AT", "product": "NO_SUCH_PRODUCT"},
            since_time_period="2022",
            until_time_period="2023",
        )
    assert sent_urls(route) == [url]
    assert not isinstance(refused.value, InvalidRequestError)


def test_get_data_answers_a_cube_without_a_cell_with_not_found(
    replay_fixture: ReplayFixture,
) -> None:
    """Recorded on the Comext base: DS-059359 for the reporter AT, the product 20158000 and
    the indicator PRODVAL, codes that CXT_FREE_ISO, CXT_PRODCOM2_TOTAL and CXT_INDICATORS
    hold, answered with a cube that holds no cell, size 0 on ``indicators``, since
    DS-059359 serves no PRODVAL (``docs/upstream/OBSERVED.md``, "A code that matches nothing
    answers an empty cube"). The check passes the codes, and a task of one record
    answers no data with ``NotFoundError``, which names the dataset and the filters sent
    (sdk-core ADR-0061, decision 6; conventions §5; the maintainer's decision of 2026-11-27
    on https://github.com/xippios/sdk-eurostat/issues/82)."""
    case = "DS-059359_AT_20158000_indicator_not_in_dataset"
    route = replay_fixture(GET_DATA, case)
    with pytest.raises(NotFoundError) as refused:
        get_data(
            "DS-059359",
            filters={"reporter": "AT", "product": "20158000", "indicators": "PRODVAL"},
            since_time_period="2022",
            until_time_period="2023",
        )
    assert sent_urls(route) == [recorded_url(case)]
    assert str(refused.value) == (
        "Eurostat holds no data for get_data(dataset_code='DS-059359', filters={'reporter': "
        "'AT', 'product': '20158000', 'indicators': 'PRODVAL'}, since_time_period='2022', "
        "until_time_period='2023'): the request was sent, and its cube has no cell with a "
        "value or a status. A code that the dataset does not use, or a period that Eurostat "
        "has not released, answers so, and the cube of a call without that filter lists the "
        "codes of each dimension."
    )
    assert UNSENT not in str(refused.value)


@pytest.mark.anyio
async def test_get_data_tool_answers_a_refused_code_as_text(respx_mock: respx.MockRouter) -> None:
    text = await mcp_call_text(
        server, "eurostat_get_data", {"dataset_code": "apro_mk_cola", "filters": {"geo": "XX"}}
    )
    assert text.startswith("error: UnknownCode: 'XX' is not a geo in the packaged GEO list")
    assert not respx_mock.calls


def test_get_data_unknown_dataset(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, "unknown_dataset")
    with pytest.raises(NotFoundError, match="NO_SUCH_DATASET"):
        tasks.get_data("no_such_dataset")
    assert sent_urls(route) == [recorded_url("unknown_dataset")]


def test_get_data_unknown_dimension(replay_fixture: ReplayFixture) -> None:
    replay_fixture(GET_DATA, "unknown_dimension")
    with pytest.raises(InvalidRequestError, match="INVALID_QUERY_DIMENSION"):
        tasks.get_data("apro_mk_cola", filters={"nosuchdim": "AT"})


@pytest.mark.parametrize("level", [GeoLevel.COUNTRY, "country"], ids=["member", "plain"])
def test_get_data_geo_with_geo_level(replay_fixture: ReplayFixture, level: str) -> None:
    """A plain string is accepted where the enumeration is expected, and sent as it."""
    route = replay_fixture(GET_DATA, "geo_with_geo_level")
    with pytest.raises(InvalidRequestError, match="cannot be set at the same time"):
        tasks.get_data("apro_mk_cola", filters={"geo": "AT"}, geo_level=cast(GeoLevel, level))
    assert sent_urls(route) == [recorded_url("geo_with_geo_level")]


def test_get_data_takes_lang_as_a_plain_string(replay_fixture: ReplayFixture) -> None:
    case = "apro_mk_cola_AT_2022_2023"
    route = replay_fixture(GET_DATA, case)
    result = tasks.get_data(
        "apro_mk_cola", filters={"geo": "AT", "time": ["2022", "2023"]}, lang=cast(Lang, "EN")
    )
    assert sent_urls(route) == [recorded_url(case)]
    assert result.meta.request["lang"] == "EN"
    assert type(result.meta.request["lang"]) is str, "meta.request holds the plain value"


def recorded_cube(case: str) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(
        load_fixture(FIXTURES / GET_DATA / f"{case}.json").response.body
    )
    return body


def test_get_data_in_french_by_geo_level_alone(replay_fixture: ReplayFixture) -> None:
    """``geo_level`` without a ``geo`` filter selects the codes of that level, and ``lang``
    gives the labels in French: the cube holds every country Eurostat answered, each label
    as it sent it."""
    case = "apro_mk_cola_PRD_country_last_1_fr"
    route = replay_fixture(GET_DATA, case)
    filters = {"milkitem": "PRD", "dairyprod": "D1110D", "unit": "THS_T"}
    result = tasks.get_data(
        "apro_mk_cola",
        filters=filters,
        last_time_period=1,
        geo_level=GeoLevel.COUNTRY,
        lang=Lang.FR,
    )
    assert sent_urls(route) == [recorded_url(case)]
    assert recorded_url(case).endswith(
        "/apro_mk_cola?format=JSON&lang=FR&milkitem=PRD&dairyprod=D1110D&unit=THS_T"
        "&lastTimePeriod=1&geoLevel=country"
    )
    body = recorded_cube(case)
    geo = result.data.dimension["geo"].category
    assert geo.index == body["dimension"]["geo"]["category"]["index"]
    assert geo.label == body["dimension"]["geo"]["category"]["label"]
    assert len(geo.index) > 1, "every country, no geo filter"
    assert result.data.dimension["time"].category.index == {"2025": 0}
    assert result.data.label == body["label"]
    assert result.meta.vintage == body["updated"]
    assert result.meta.request == {
        "dataset_code": "apro_mk_cola",
        "filters": filters,
        "lang": "FR",
        "last_time_period": 1,
        "geo_level": "country",
    }


def test_get_data_a_monthly_dataset_in_german(replay_fixture: ReplayFixture) -> None:
    """A monthly dataset of the main base, apro_ec_poulm, in German: its periods are
    months, and its labels are the German ones Eurostat sent."""
    case = "apro_ec_poulm_DE_last_2_de"
    route = replay_fixture(GET_DATA, case)
    result = tasks.get_data(
        "apro_ec_poulm", filters={"geo": "DE"}, last_time_period=2, lang=Lang.DE
    )
    assert sent_urls(route) == [recorded_url(case)]
    assert recorded_url(case).endswith("/apro_ec_poulm?format=JSON&lang=DE&geo=DE&lastTimePeriod=2")
    body = recorded_cube(case)
    months = list(result.data.dimension["time"].category.index)
    assert months == list(body["dimension"]["time"]["category"]["index"])
    assert len(months) == 2
    assert all(re.fullmatch(r"\d{4}-\d{2}", month) for month in months), "monthly periods"
    assert result.data.dimension["geo"].category.label == {"DE": "Deutschland"}
    assert result.data.label == body["label"]
    assert result.meta.published_at == datetime.fromisoformat(body["updated"])
    assert result.meta.request == {
        "dataset_code": "apro_ec_poulm",
        "filters": {"geo": "DE"},
        "lang": "DE",
        "last_time_period": 2,
    }


@pytest.mark.parametrize(
    ("argument", "value"), [("lang", "en"), ("lang", "IT"), ("geo_level", "region")]
)
def test_get_data_refuses_a_value_outside_the_enumeration(
    respx_mock: respx.MockRouter, argument: str, value: str
) -> None:
    with pytest.raises(InvalidRequestError, match=f"{argument}={value!r} is not one of") as refused:
        tasks.get_data("apro_mk_cola", filters={"geo": "AT"}, **{argument: cast(Any, value)})
    assert str(refused.value).endswith(f"'. {UNSENT}")
    assert not respx_mock.calls, "refused before any request"


@pytest.mark.parametrize(
    ("filters", "times", "named"),
    [
        ({"time": "2023"}, {"last_time_period": 2}, "filters['time'], last_time_period"),
        ({"time": "2023"}, {"since_time_period": "2020"}, "filters['time'], since_time_period"),
        ({"TIME": "2023"}, {"until_time_period": "2023"}, "filters['TIME'], until_time_period"),
        ({"time": "2023", "time_period": "2022"}, {}, "filters['time'], filters['time_period']"),
        (
            {},
            {"since_time_period": "2020", "last_time_period": 2},
            "since_time_period, last_time_period",
        ),
        (
            {},
            {"until_time_period": "2023", "last_time_period": 2},
            "until_time_period, last_time_period",
        ),
        (
            {},
            {"since_time_period": "2020", "until_time_period": "2023", "last_time_period": 2},
            "since_time_period, until_time_period, last_time_period",
        ),
    ],
)
def test_get_data_refuses_more_than_one_time_parameter(
    respx_mock: respx.MockRouter, filters: dict[str, str], times: dict[str, Any], named: str
) -> None:
    """api-statistics.md, "The Time parameter": "Using more than one Time parameter in the
    same query is not accepted. The only exception is using both sinceTimePeriod and
    untilTimePeriod." Refused before any request (sdk-core ADR-0007), so nothing is replayed,
    and the refusal says so (conventions §5)."""
    with pytest.raises(InvalidRequestError) as refused:
        tasks.get_data("apro_mk_cola", filters={"geo": "AT", **filters}, **times)
    assert str(refused.value) == (
        f"{named}: the Statistics API does not accept more than one time parameter in a "
        f"query; the one exception is since_time_period with until_time_period. {UNSENT}"
    )
    assert not respx_mock.calls, "refused before any request"


def test_documented_shape_get_data_refuses_an_asynchronous_answer(
    respx_mock: respx.MockRouter,
) -> None:
    """Documented shape, read verbatim from the snapshot at test time; neither recorded nor
    hand-written: the asynchronous answer of api-statistics.md. Eurostat answers it as an
    ``error`` array (``tests/test_client.py``,
    ``test_statistics_api_asynchronous_answer_is_refused_as_recorded``;
    ``docs/upstream/OBSERVED.md``, "The asynchronous answer comes as an `error` array");
    this test stays for the documented ``warning`` (conventions §10, kind 1)."""
    documented = next(
        line.strip()
        for line in (GUIDE / "api-statistics.md").read_text(encoding="utf-8").splitlines()
        if line.startswith('{"warning"')
    )
    respx_mock.route(
        method="GET",
        host="ec.europa.eu",
        path="/eurostat/api/dissemination/statistics/1.0/data/apro_ec_poulm",
    ).mock(return_value=httpx.Response(200, content=documented.encode("utf-8")))
    with pytest.raises(InvalidRequestError, match="asynchronously") as refused:
        tasks.get_data("apro_ec_poulm")
    assert "send the same request again later" in str(refused.value)
    assert "fewer codes per dimension" in str(refused.value)


@pytest.mark.parametrize(
    "filters",
    [{"format": "XML"}, {"LANG": "FR"}, {"geoLevel": "country"}, {"lastTimePeriod": "2"}],
)
def test_get_data_refuses_a_parameter_as_a_filter(
    respx_mock: respx.MockRouter, filters: dict[str, str]
) -> None:
    with pytest.raises(
        InvalidRequestError, match="is a parameter of the Statistics API"
    ) as refused:
        tasks.get_data("apro_mk_cola", filters=filters)
    assert str(refused.value).endswith(f"are arguments of get_data. {UNSENT}")
    assert not respx_mock.calls, "refused before any request"


def test_get_data_refuses_an_empty_list_of_codes(respx_mock: respx.MockRouter) -> None:
    with pytest.raises(InvalidRequestError, match="lists no code") as refused:
        tasks.get_data("apro_mk_cola", filters={"geo": []})
    assert str(refused.value) == (
        "filters['geo'] lists no code: give one code or several, or leave the dimension out "
        f"to get all of its codes. {UNSENT}"
    )
    assert not respx_mock.calls


def test_get_data_keeps_an_updated_without_zone_as_a_naive_published_at(
    respx_mock: respx.MockRouter,
) -> None:
    """NOT RECORDED: the recorded cube with ``updated`` stripped of its zone in memory, a
    form Eurostat was not seen to send; ``published_at`` keeps it as printed, no zone invented, with
    ``published_at_naive`` set, and the text stays the vintage (sdk-core ADR-0041 decision 2;
    conventions §10, kind 4)."""
    fixture = load_fixture(FIXTURES / GET_DATA / "apro_mk_cola_AT_2022_2023.json")
    body: dict[str, Any] = json.loads(fixture.response.body)
    body["updated"] = "2026-10-05T23:00:00"
    respx_mock.route(method="GET", host="ec.europa.eu").mock(
        return_value=httpx.Response(200, json=body)
    )
    result = tasks.get_data("apro_mk_cola", filters={"geo": "AT", "time": ["2022", "2023"]})
    assert result.meta.published_at == datetime(2026, 10, 5, 23, 0)
    assert result.meta.published_at.tzinfo is None
    assert result.meta.published_at_naive is True
    assert result.meta.vintage == "2026-10-05T23:00:00"


@pytest.mark.anyio
async def test_get_data_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    case = "apro_mk_cola_AT_2022_2023"
    route = replay_fixture(GET_DATA, case)
    payload = await mcp_call(
        server,
        "eurostat_get_data",
        {
            "dataset_code": "apro_mk_cola",
            "filters": {"geo": "AT", "time": ["2022", "2023"]},
            "lang": "EN",
        },
    )
    assert sent_urls(route) == [recorded_url(case)]
    assert payload["meta"]["request"]["lang"] == "EN"
    assert payload["data"]["id"] == ["freq", "milkitem", "dairyprod", "unit", "geo", "time"]
    assert payload["data"]["class_"] == "dataset"
    assert payload["data"]["value"]["40"] == 3247.05
    assert payload["meta"]["endpoint"] == "getData"
    assert payload["meta"]["vintage"] == "2026-10-05T23:00:00+0200"
    assert payload["meta"]["published_at"] == "2026-10-05T23:00:00+02:00"
    assert payload["meta"]["published_at_naive"] is False


@pytest.mark.anyio
async def test_get_data_tool_schema_lists_the_enumerations() -> None:
    """The MCP schema carries ``Lang`` and ``GeoLevel`` as enumerations of strings, so an
    agent sees the valid values; the tool validates a string against them. Each argument's
    text under ``Args:`` stands in its property, and the tool's description stops before
    ``Args:`` (sdk-core ADR-0063, decision 9)."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    schema = tools["eurostat_get_data"].input_schema
    assert schema["properties"]["lang"] == {
        "$ref": "#/$defs/Lang",
        "default": "EN",
        "description": 'Language of the labels: ``"EN"`` (the default), ``"FR"`` or ``"DE"``.',
    }
    assert "Language of the labels" not in (tools["eurostat_get_data"].description or "")
    assert schema["$defs"]["Lang"]["enum"] == ["EN", "FR", "DE"]
    assert schema["$defs"]["GeoLevel"]["enum"] == [
        "aggregate",
        "country",
        "nuts1",
        "nuts2",
        "nuts3",
        "city",
    ]


def test_get_data_route_end_to_end(replay_fixture: ReplayFixture) -> None:
    """A mapping parameter makes the route a POST with a JSON body (sdk-core ADR-0007)."""
    case = "apro_mk_cola_AT_2022_2023"
    route = replay_fixture(GET_DATA, case)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answer = http.post(
            "/eurostat/get_data",
            json={
                "dataset_code": "apro_mk_cola",
                "filters": {"geo": "AT", "time": ["2022", "2023"]},
                "lang": "EN",
            },
        )
    assert answer.status_code == 200
    assert sent_urls(route) == [recorded_url(case)]
    assert answer.json()["meta"]["request"]["lang"] == "EN"
    assert answer.json()["meta"]["request"]["filters"] == {"geo": "AT", "time": ["2022", "2023"]}


def test_list_dataflows_route_end_to_end(respx_mock: respx.MockRouter) -> None:
    """The router serves the list of dataflows as a GET, its one argument in the query, and
    answers from the packaged list without a request (sdk-core ADR-0007)."""
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answer = http.get("/eurostat/list_dataflows", params={"search": "DS-045409"})
    assert answer.status_code == 200
    assert [row["id"] for row in answer.json()["data"]] == ["DS-045409"]
    assert answer.json()["meta"]["request"] == {"search": "DS-045409"}
    assert not respx_mock.calls


def test_list_folders_route_end_to_end(respx_mock: respx.MockRouter) -> None:
    """The router serves the folders as a GET, its one argument in the query, and answers from
    the packaged list without a request (sdk-core ADR-0007)."""
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answer = http.get("/eurostat/list_folders", params={"search": MILK})
    assert answer.status_code == 200
    assert [row["code"] for row in answer.json()["data"]] == [MILK_FOLDER]
    assert answer.json()["meta"]["request"] == {"search": MILK}
    assert not respx_mock.calls


def test_get_data_route_answers_a_refusal_with_422(replay_fixture: ReplayFixture) -> None:
    replay_fixture(GET_DATA, "unknown_dimension")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answer = http.post(
            "/eurostat/get_data",
            json={"dataset_code": "apro_mk_cola", "filters": {"nosuchdim": "AT"}},
        )
    assert answer.status_code == 422
    assert "INVALID_QUERY_DIMENSION" in answer.text


# The Comext base: a DS- dataset is requested on COMEXT_BASE_URL (prefixed-datasets.md),
# through the same client; the fixtures mirror the main base's.

PRODCOM = "DS-059358_AT_10411200_2022_2023"
FISH_OIL = {"reporter": "AT", "product": "10411200"}
"""DS-059358 (Prodcom: sold production, exports and imports) for Austria and product
10411200, fats and oils of fish or marine mammals (NACE 10.41)."""
COMEXT_STATISTICS = f"{COMEXT_BASE_URL}/statistics/1.0/data"


def test_get_data_ds_059358_on_the_comext_base(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, PRODCOM)
    before = datetime.now(UTC)
    result = tasks.get_data(
        "DS-059358", filters=FISH_OIL, since_time_period="2022", until_time_period="2023"
    )
    after = datetime.now(UTC)
    assert sent_urls(route) == [recorded_url(PRODCOM)]
    assert recorded_url(PRODCOM) == (
        "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/"
        "DS-059358?format=JSON&lang=EN&reporter=AT&product=10411200&sinceTimePeriod=2022"
        "&untilTimePeriod=2023"
    ), "the Comext host and path, the code as given"
    cube = result.data
    assert cube.id == ["freq", "reporter", "product", "indicators", "time"]
    assert cube.size == [1, 1, 1, 23, 2]
    assert result.meta.source == "eurostat"
    assert result.meta.endpoint == "getData"
    assert result.meta.published_at == datetime(2026, 10, 20, 11, 0, tzinfo=CEST)
    assert result.meta.published_at == cube.updated
    assert result.meta.published_at_naive is False
    assert result.meta.vintage == "2026-10-20T11:00:00+0200" == recorded_updated(PRODCOM)
    assert result.meta.request == {
        "dataset_code": "DS-059358",
        "filters": FISH_OIL,
        "lang": "EN",
        "since_time_period": "2022",
        "until_time_period": "2023",
    }
    assert_time_between(result.meta.retrieved_at, before, after)
    values = {(o.codes["indicators"], o.codes["time"]): o.value for o in cube.observations()}
    assert values[("QNTUNIT", "2022")] == "KG", "a unit among the measures, as printed"
    assert values[("SCQNTFLAG", "2023")] == values[("SCVALFLAG", "2023")] == ":E"
    assert {value for value in values.values() if isinstance(value, str)} == {"KG", ":E"}
    assert values[("EXPVAL", "2022")] == 349477
    assert isinstance(values[("EXPVAL", "2022")], int), "an integer stays an integer"


def test_get_data_unknown_ds_dataset(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, "DS-000000_unknown_dataset")
    with pytest.raises(NotFoundError, match=r"DS-000000 \(DATA_FLOW:ALL,1\.0\) is not available"):
        tasks.get_data("DS-000000")
    assert sent_urls(route) == [recorded_url("DS-000000_unknown_dataset")]
    assert recorded_url("DS-000000_unknown_dataset").startswith(f"{COMEXT_STATISTICS}/DS-000000?")


TOO_BIG_GEO = "DS-059358_unknown_dimension_too_big"
DATAFLOW = "dataflow_query"
TOO_LARGE_REFUSAL = (
    "GET /eurostat/api/comext/dissemination/statistics/1.0/data/DS-059358 would return "
    "151,971,120 records; upstream serves at most 5,000,000 per call. Eurostat estimates "
    "an extraction in cells and refuses one over its limit: narrow the query with fewer "
    "codes per dimension or a shorter period."
)
"""``classify``'s refusal of the recorded ``EXTRACTION_TOO_BIG`` of DS-059358."""


def recorded_dataflow_url(case: str) -> str:
    return load_fixture(FIXTURES / DATAFLOW / f"{case}.json").request.url


def test_get_data_names_a_filter_that_is_no_dimension_of_a_ds_dataset(
    replay_fixture: ReplayFixture,
) -> None:
    """Recorded on the Comext base: ``geo=AT`` alone on DS-059358, which has no ``geo``,
    refused as too large, an estimate of the whole dataset judged before the dimensions
    (``docs/upstream/OBSERVED.md``, "The Comext base judges a query's size before its
    dimensions"), and the dataset's dataflow. The task reads the dataflow, one request more,
    and refuses the filter by its name with the dimensions it may take, as
    ``InvalidRequestError`` and no longer ``QueryTooLarge``
    (https://github.com/xippios/sdk-eurostat/issues/44)."""
    query = replay_fixture(GET_DATA, TOO_BIG_GEO)
    dataflow = replay_fixture(DATAFLOW, "DS-059358")
    with pytest.raises(InvalidRequestError) as refused:
        tasks.get_data("DS-059358", filters={"geo": "AT"})
    assert sent_urls(query) == [recorded_url(TOO_BIG_GEO)]
    assert sent_urls(dataflow) == [recorded_dataflow_url("DS-059358")]
    assert recorded_dataflow_url("DS-059358") == (
        f"{COMEXT_BASE_URL}/sdmx/2.1/dataflow/ESTAT/DS-059358/1.0?references=children"
    )
    assert not isinstance(refused.value, QueryTooLarge)
    assert str(refused.value) == (
        "DS-059358 has no dimension 'geo', which get_data(dataset_code='DS-059358', "
        "filters={'geo': 'AT'}) filters on: its dimensions are freq, reporter, product and "
        "indicators, and time filters its periods. The query was sent, and Eurostat refused it "
        "as too large without naming the filter; its dataflow was then asked of Eurostat to "
        "learn its dimensions."
    )
    assert isinstance(refused.value.__cause__, QueryTooLarge), "the refusal it replaces"


def test_get_data_names_the_first_filter_that_is_no_dimension_in_the_caller_s_order(
    replay_fixture: ReplayFixture,
) -> None:
    """A filter that names a dimension in another case, ``Freq``, is one of them, as the
    Statistics API reads a filter's name, and a time filter addresses the time dimension;
    the first that names none is refused. The refusal recorded for ``geo=AT`` alone is
    served for these filters at its own path, since the dataset's one frequency and one
    year leave an estimate over the limit, and the dataflow as recorded; the test reads no
    count of the refusal (conventions §10, kind 3)."""
    replay_fixture(GET_DATA, TOO_BIG_GEO)
    dataflow = replay_fixture(DATAFLOW, "DS-059358")
    with pytest.raises(InvalidRequestError) as refused:
        tasks.get_data(
            "DS-059358",
            filters={"Freq": "A", "time": "2023", "partner": "DE", "geo": "AT"},
        )
    assert len(sent_urls(dataflow)) == 1
    assert str(refused.value).startswith("DS-059358 has no dimension 'partner', which get_data(")


def test_get_data_keeps_the_refusal_as_too_large_where_every_filter_is_a_dimension(
    replay_fixture: ReplayFixture,
) -> None:
    """``freq=A``, the one frequency DS-059358 holds, narrows nothing, so Eurostat estimates
    it as the whole dataset: the refusal recorded for ``geo=AT`` alone is served for it at
    its own path, and the dataflow as recorded (conventions §10, kind 3). Every filter names
    a dimension, so Eurostat's refusal stands, after the dataflow was read."""
    query = replay_fixture(GET_DATA, TOO_BIG_GEO)
    dataflow = replay_fixture(DATAFLOW, "DS-059358")
    with pytest.raises(QueryTooLarge) as refused:
        tasks.get_data("DS-059358", filters={"freq": "A"})
    assert len(sent_urls(query)) == len(sent_urls(dataflow)) == 1
    assert str(refused.value) == TOO_LARGE_REFUSAL


@pytest.mark.parametrize(
    "filters",
    [None, {"time": "2023"}, {"TIME_PERIOD": ["2022", "2023"]}],
    ids=["none", "time", "time_period"],
)
def test_get_data_reads_no_dataflow_without_a_filter_on_a_dimension(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter, filters: dict[str, Any] | None
) -> None:
    """A query without a filter, or with a time filter alone, holds no filter that could name
    no dimension: the refusal stands and no dataflow is asked. The refusal recorded for
    ``geo=AT`` alone, an estimate of the whole dataset, is served for these queries at its
    own path, each over the limit as one year of the dataset is; the test reads no count of
    it (conventions §10, kind 3)."""
    query = replay_fixture(GET_DATA, TOO_BIG_GEO)
    with pytest.raises(QueryTooLarge):
        tasks.get_data("DS-059358", filters=filters)
    assert len(sent_urls(query)) == 1
    assert len(respx_mock.calls) == 1, "no dataflow asked"


def test_get_data_keeps_the_refusal_where_the_dataflow_cannot_be_read(
    replay_fixture: ReplayFixture,
) -> None:
    """Where the dataflow's request fails, Eurostat's refusal of the query stands: the
    recorded SOAP fault of an unknown dataflow, served at DS-059358's dataflow behind the
    SDMX 2.1 API's one gateway, and the refusal recorded for ``geo=AT`` alone at its own path
    (conventions §10, kind 3)."""
    replay_fixture(GET_DATA, TOO_BIG_GEO)
    dataflow = replay_fixture(DATAFLOW, "unknown_dataset", url=recorded_dataflow_url("DS-059358"))
    with pytest.raises(QueryTooLarge) as refused:
        tasks.get_data("DS-059358", filters={"geo": "AT"})
    assert len(sent_urls(dataflow)) == 1
    assert str(refused.value) == TOO_LARGE_REFUSAL


def test_get_data_names_a_filter_that_is_no_dimension_of_a_queued_ds_query(
    replay_fixture: ReplayFixture,
) -> None:
    """The asynchronous answer recorded for DS-059341 served at DS-059358's data path, the
    Statistics API's one answer to a query it queues whatever the dataset, and DS-059358's
    dataflow as recorded (conventions §10, kind 3): a queued query is read as a query too
    large is, and its filter that names no dimension refused by its name."""
    replay_fixture(
        GET_DATA,
        "DS-059341_AT_DE_15071090_cn8_on_hs_flow",
        url=f"{COMEXT_STATISTICS}/DS-059358",
    )
    replay_fixture(DATAFLOW, "DS-059358")
    with pytest.raises(InvalidRequestError) as refused:
        tasks.get_data("DS-059358", filters={"reporter": "AT", "geo": "AT"})
    assert not isinstance(refused.value, AsynchronousResponse)
    assert "Eurostat would answer it asynchronously without naming the filter" in str(refused.value)
    assert str(refused.value).startswith("DS-059358 has no dimension 'geo', which get_data(")


def test_get_data_refuses_a_small_query_s_unknown_dimension_as_eurostat_does(
    replay_fixture: ReplayFixture,
) -> None:
    """Recorded on the Comext base: ``geo=AT`` on DS-059358 beside a reporter, a product and
    two years, a slice under the limit, refused with fault 150 naming ``GEO``
    (``docs/upstream/OBSERVED.md``, "The Comext base judges a query's size before its
    dimensions"). Eurostat names the filter itself, so no dataflow is asked."""
    case = "DS-059358_AT_10411200_geo"
    route = replay_fixture(GET_DATA, case)
    with pytest.raises(InvalidRequestError, match='Dimension "GEO" is not defined') as refused:
        tasks.get_data(
            "DS-059358",
            filters={**FISH_OIL, "geo": "AT"},
            since_time_period="2022",
            until_time_period="2023",
        )
    assert sent_urls(route) == [recorded_url(case)]
    assert str(refused.value).startswith("Eurostat refused the query GET ")


def recorded_geo(case: str) -> list[str]:
    """The ``geo`` codes of the recorded request, in their order."""
    return httpx.URL(recorded_url(case)).params.get_list("geo")


LONG_URL = {"freq": "A", "indic_de": "JAN", "time": "2022"}
"""demo_r_gind3 (population on 1 January by NUTS 3 region), the population of 2022; the
recordings add the ``geo`` codes of the packaged GEO."""


def test_get_data_answers_a_url_of_15130_characters(replay_fixture: ReplayFixture) -> None:
    """Recorded on the main base: demo_r_gind3 with 1,500 ``geo`` codes, a URL of 15,130
    characters, answered with its cube (``docs/upstream/OBSERVED.md``, "A URL too long is
    answered with a page of Eurostat's network")."""
    case = "demo_r_gind3_1500_geo"
    route = replay_fixture(GET_DATA, case)
    codes = recorded_geo(case)
    assert len(codes) == 1500
    result = tasks.get_data("demo_r_gind3", filters={**LONG_URL, "geo": codes})
    assert sent_urls(route) == [recorded_url(case)]
    assert len(recorded_url(case)) == 15_130
    assert result.data.id[-2:] == ["geo", "time"]
    assert len(result.meta.names["geo"]) == 1500


def test_get_data_refuses_a_url_of_25170_characters_in_words(
    replay_fixture: ReplayFixture,
) -> None:
    """Recorded on the main base: the same query with 2,504 ``geo`` codes, a URL of 25,170
    characters, refused with a page of Eurostat's network at HTTP 400; the refusal names the
    length of the URL sent and is ``InvalidRequestError``, where it was an ``UpstreamError``
    (https://github.com/xippios/sdk-eurostat/issues/48)."""
    case = "demo_r_gind3_2504_geo"
    route = replay_fixture(GET_DATA, case)
    with pytest.raises(InvalidRequestError) as refused:
        tasks.get_data("demo_r_gind3", filters={**LONG_URL, "geo": recorded_geo(case)})
    assert sent_urls(route) == [recorded_url(case)]
    assert "the URL sent was 25,170 characters long" in str(refused.value)
    assert "ec.europa.eu" not in str(refused.value)


@pytest.mark.anyio
async def test_get_data_ds_059358_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, PRODCOM)
    payload = await mcp_call(
        server,
        "eurostat_get_data",
        {
            "dataset_code": "DS-059358",
            "filters": FISH_OIL,
            "since_time_period": "2022",
            "until_time_period": "2023",
        },
    )
    assert sent_urls(route) == [recorded_url(PRODCOM)]
    assert payload["data"]["id"] == ["freq", "reporter", "product", "indicators", "time"]
    assert payload["data"]["value"]["12"] == "KG", "QNTUNIT 2022, text as printed"
    assert payload["data"]["value"]["43"] == ":E", "SCQNTFLAG 2023"
    assert payload["data"]["value"]["6"] == 349477, "EXPVAL 2022, a number"
    assert payload["meta"]["endpoint"] == "getData"
    assert payload["meta"]["vintage"] == "2026-10-20T11:00:00+0200"
    assert payload["meta"]["published_at"] == "2026-10-20T11:00:00+02:00"
    assert payload["meta"]["request"]["dataset_code"] == "DS-059358"
    assert payload["meta"]["names"] == {"reporter": {"AT": label("cxt_free_iso", "AT")}}, (
        "product, which three codelists feed, names no code"
    )


# The list tasks answer from the packaged files under src/xippios/eurostat/reference/,
# written by scripts/refresh_reference.py: no fixture and no request. The expected values
# are read from the files themselves, so a refresh changes the data and not the tests.

REFERENCE = Path(__file__).parents[1] / "src" / "xippios" / "eurostat" / "reference"


def packaged_file(name: str) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads((REFERENCE / f"{name}.json").read_text(encoding="utf-8"))
    return payload


def index_record(name: str) -> dict[str, Any]:
    records = packaged_file("lists")["lists"]
    return next(record for record in records if record["name"] == name)


def fetched(name: str) -> datetime:
    return datetime.fromisoformat(packaged_file(name)["fetched"])


TOC_DATE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
"""How the table of contents prints ``lastUpdate`` and ``lastModified``, ``"02.10.2026"``."""


def toc_date(text: str) -> date:
    """A packaged leaf's date: the table of contents' print, day first, or an ISO date, the
    form ``dump_upstream`` writes a ``date`` in, which a refresh on this model packages."""
    printed = TOC_DATE.fullmatch(text)
    if printed is None:
        return date.fromisoformat(text)
    day, month, year = printed.groups()
    return date(int(year), int(month), int(day))


def toc_record(record: dict[str, Any]) -> dict[str, Any]:
    """A packaged leaf as ``Dataset.dump_upstream`` gives it back: its dates in ISO, and
    ``metadata_html`` ``None`` where a table of contents packaged before the field holds
    no such key."""
    return (
        {"metadata_html": None}
        | record
        | {name: toc_date(record[name]).isoformat() for name in ("lastUpdate", "lastModified")}
    )


DATAFLOWS = "comext_dataflows"
"""The packaged list of the Comext base's dataflows, ``reference/comext_dataflows.json``."""

MILK = "Milk and milk products"
"""A folder of the table of contents, the one the samples of ``tests/fixtures/files/toc/``
keep."""

MILK_FOLDER = "apro_mk"
"""That folder's code."""


def folder_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = packaged_file("folders")["records"]
    return records


def flow_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = packaged_file(DATAFLOWS)["records"]
    return records


def flow_annotation(record: dict[str, Any], kind: str, member: str) -> str:
    """The ``member`` of the annotation ``kind`` of a packaged dataflow, as upstream sent it."""
    annotations = record["extension"]["annotation"]
    value: str = next(item[member] for item in annotations if item["type"] == kind)
    return value


def row_codes(rows: list[Dataset]) -> list[str]:
    """Each leaf's ``code``."""
    return [row.code for row in rows]


def folders_of(path: str) -> list[str]:
    return [part.strip().casefold() for part in path.split(" > ")] if path else []


def test_list_datasets_answers_the_whole_table_of_contents() -> None:
    result = list_datasets()
    raw = packaged_file("toc")
    leaves = result.data
    assert len(raw["records"]) == index_record("toc")["count"] == len(leaves)
    assert [leaf.dump_upstream() for leaf in leaves[:50]] == [
        toc_record(record) for record in raw["records"][:50]
    ]
    assert {leaf.type for leaf in leaves} == {LeafType.DATASET, LeafType.TABLE}
    assert all(leaf.path for leaf in leaves), "every leaf sits in a folder"


def test_list_datasets_answers_the_leaves_alone() -> None:
    """``list_datasets`` answers the records of one kind, the leaves of the table of
    contents, and the Comext base's dataflows are ``list_dataflows``'s (conventions §1;
    sdk-core ADR-0061, decision 3)."""
    assert all(isinstance(leaf, Dataset) for leaf in list_datasets().data)
    assert list_datasets(search="DS-045409").data == []
    assert list_datasets(search="EU trade since 1988").data == []
    assert "list_dataflows" in tasks.FIND_A_DATASET, "a refused dataset names both lists"


def test_list_dataflows_answers_the_comext_dataflows_under_their_own_names() -> None:
    """The DS- datasets of the Comext base, which its table of contents does not hold, one
    per dataflow of the packaged list of its dataflows, in its order, each as its dataflow:
    its ``id`` and ``label``, and the annotations it is found by under their types' names,
    each value as Eurostat prints it, a time read with its zone and nothing derived from it
    (conventions §3; sdk-core ADR-0060, decisions 1 and 8)."""
    result = list_dataflows()
    records = flow_records()
    flows = result.data
    assert len(records) == index_record(DATAFLOWS)["count"] == len(flows)
    assert all(isinstance(flow, ComextDataflow) for flow in flows)
    for flow, record in zip(flows, records, strict=True):
        assert isinstance(flow, ComextDataflow)
        assert set(flow.model_dump()) == {
            "id",
            "label",
            "dissemination_object_type",
            "update_data",
            "update_structure",
            "esms_html",
        }
        assert flow.id == record["extension"]["id"]
        assert flow.id.startswith("DS-")
        assert flow.label == record["label"]
        printed = flow_annotation(record, "DISSEMINATION_OBJECT_TYPE", "title")
        assert flow.dissemination_object_type == printed == "DATASET", "as printed"
        updated = datetime.fromisoformat(flow_annotation(record, "UPDATE_DATA", "date"))
        modified = datetime.fromisoformat(flow_annotation(record, "UPDATE_STRUCTURE", "date"))
        assert (flow.update_data, flow.update_structure) == (updated, modified)
        assert flow.update_data is not None
        assert flow.update_data.utcoffset() == updated.utcoffset() is not None, "its zone"
        assert flow.esms_html == flow_annotation(record, "ESMS_HTML", "href")


def test_list_dataflows_search_finds_the_comext_trade_dataset() -> None:
    """``search`` reads a dataflow's ``id`` and ``label``, by core's ``matches`` (sdk-core
    ADR-0061, decision 2): ``"DS-"`` finds the Comext and Prodcom datasets, DS-045409 among
    them, and a part of a label finds its dataflow."""
    result = list_dataflows(search="DS-")
    flows = result.data
    assert [record["extension"]["id"] for record in flow_records()] == [f.id for f in flows]
    trade = next(flow for flow in flows if flow.id == "DS-045409")
    assert trade.label == "EU trade since 1988 by HS2-4-6 and CN8"
    assert trade.esms_html is not None
    assert trade.esms_html.startswith("https://ec.europa.eu/eurostat/cache/metadata/")
    assert list_dataflows(search="eu trade since 1988").data == [trade], "by its label"
    assert list_dataflows(search="ds-045409").data == [trade], "ignoring case"
    assert result.meta.request == {"search": "DS-"}


def test_list_dataflows_search_without_a_match_is_empty_and_each_call_a_new_list() -> None:
    assert list_dataflows(search="no dataset is called this").data == []
    first = list_dataflows(search="DS-045409")
    first.data.clear()
    assert list_dataflows(search="DS-045409").data


def test_list_datasets_carries_the_link_to_a_leaf_s_explanation() -> None:
    """A leaf keeps the table of contents' ``metadata`` in the ``html`` format, the page that
    explains the dataset (https://github.com/xippios/sdk-eurostat/issues/40)."""
    cola = list_datasets(search="apro_mk_cola").data[0]
    assert isinstance(cola, Dataset)
    assert (
        cola.metadata_html == "https://ec.europa.eu/eurostat/cache/metadata/en/apro_anip_esms.htm"
    )


def test_list_datasets_answers_a_table_s_short_description_and_folder() -> None:
    """The pre-defined table ``tag00041`` carries its short description in English, and the
    code of the folder it stands in, though the tree lists it under a dataset of that folder;
    a dataset has no short description (https://github.com/xippios/sdk-eurostat/issues/155)."""
    (table,) = list_datasets(search="tag00041").data
    (record,) = [r for r in packaged_file("toc")["records"] if r["code"] == "tag00041"]
    assert table.type == LeafType.TABLE
    assert table.short_description == record["shortDescription"]
    assert "raw milk production on farms" in (table.short_description or "")
    assert table.folder == record["folder"] == MILK_FOLDER
    (cola,) = list_datasets(search="apro_mk_cola").data
    assert (cola.short_description, cola.folder) == (None, MILK_FOLDER)


def test_list_datasets_answers_each_leaf_s_source() -> None:
    """A leaf carries its ``source``, the institution that Eurostat names for its data, as the
    package holds it: Eurostat on ``apro_mk_cola``, and another on some leaves
    (https://github.com/xippios/sdk-eurostat/issues/169)."""
    leaves = list_datasets().data
    assert [leaf.source for leaf in leaves] == [
        r["source"] for r in packaged_file("toc")["records"]
    ]
    (cola,) = list_datasets(search="apro_mk_cola").data
    assert cola.source == "Eurostat"
    assert {leaf.source for leaf in leaves} > {"Eurostat"}, "another institution on some"


def test_list_datasets_search_reads_none_of_the_added_fields() -> None:
    """A search answers the leaves it answered before the three fields joined: it reads a leaf's
    code, title and ``path``, so a word of ``tag00041``'s short description alone, the code
    of its folder and its source do not find it."""
    (table,) = list_datasets(search="tag00041").data
    word = "buffaloes"
    assert word in (table.short_description or "")
    assert table.source == "Eurostat"
    for search in (word, MILK_FOLDER, "eurostat"):
        found = list_datasets(search=search).data
        assert all(search in f"{leaf.code} {leaf.title} {leaf.path}".casefold() for leaf in found)
        assert table not in found


KEYS_OF_0_5_0 = (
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
)
"""What 0.5.0 packaged of a leaf, in its order: ``Dataset`` has gained fields since."""


@pytest.mark.parametrize(
    "search", [None, "milk", "APRO_MK", MILK, "Eurostat", "European Environment Agency"]
)
def test_a_caller_of_0_5_0_gets_the_records_it_had(search: str | None) -> None:
    """The leaves that 0.5.0 answers from the same table of contents, those whose code, title or
    ``path`` holds the text, in the tree's order and each with the ten fields it had, in their
    order before the added ones, so the added fields are a patch (sdk-core
    ``docs/conventions.md`` §12)."""
    text = (search or "").casefold()
    answered = [leaf.dump_upstream() for leaf in list_datasets(search=search).data]
    assert [list(leaf.items())[: len(KEYS_OF_0_5_0)] for leaf in answered] == [
        [(key, record[key]) for key in KEYS_OF_0_5_0]
        for record in packaged_file("toc")["records"]
        if any(text in record[name].casefold() for name in ("code", "title", "path"))
    ]


def test_list_folders_answers_every_folder_of_the_tree() -> None:
    """Each folder of the table of contents, in the tree's order, as the package holds it: its
    code, its English title and the code of the folder above it
    (https://github.com/xippios/sdk-eurostat/issues/154)."""
    result = list_folders()
    folders = result.data
    assert len(folders) == index_record("folders")["count"]
    assert all(isinstance(folder, Folder) for folder in folders)
    assert [folder.dump_upstream() for folder in folders] == folder_records()
    assert all(set(folder.model_dump()) == {"code", "title", "parent"} for folder in folders)
    tops = {folder.title for folder in folders if folder.parent is None}
    assert tops == {leaf.path.split(" > ")[0] for leaf in list_datasets().data}


def test_list_folders_finds_a_folder_and_list_datasets_the_leaves_in_it() -> None:
    """A folder is found by its title, with the code of the folder above it, and the leaves
    that ``list_datasets`` answers for that title name the folder, or one under it."""
    (milk,) = list_folders(search=MILK).data
    assert (milk.code, milk.title, milk.parent) == (MILK_FOLDER, MILK, "apro_anip")
    under = {folder.code for folder in list_folders().data if folder.parent == milk.code}
    leaves = list_datasets(search=MILK).data
    assert {leaf.folder for leaf in leaves} == {milk.code} | under
    cola = next(leaf for leaf in leaves if leaf.code == "apro_mk_cola")
    assert cola.path.endswith(f" > {milk.title}")
    assert cola.folder == milk.code


def test_list_folders_search_reads_the_three_fields_ignoring_case() -> None:
    """``search`` keeps a folder whose code, title or ``parent`` holds the text, by core's
    ``matches`` (sdk-core ADR-0061, decision 2), so a folder's code answers the folder and
    those right under it, one step down the tree."""
    result = list_folders(search="APRO_MK")
    expected = [
        record
        for record in folder_records()
        if any("apro_mk" in (record[name] or "").casefold() for name in ("code", "title", "parent"))
    ]
    assert [folder.dump_upstream() for folder in result.data] == expected
    assert result.data[0].code == MILK_FOLDER
    assert any(folder.parent == MILK_FOLDER for folder in result.data), "a folder under it"
    assert result.meta.request == {"search": "APRO_MK"}
    assert list_folders(search="no folder is called this").data == []


def test_list_folders_returns_a_new_list_each_call() -> None:
    first = list_folders(search=MILK)
    first.data.clear()
    assert list_folders(search=MILK).data


def test_list_folders_takes_no_argument_but_search_and_says_that_it_filters() -> None:
    """The table of contents takes no parameter, so ``search`` is the one argument, as on
    ``list_datasets`` (sdk-core ADR-0061, decision 4), and the docstring says that the package
    filters after the fetch and names the three fields it reads (decision 2)."""
    assert list(inspect.signature(list_folders).parameters) == ["search"]
    with pytest.raises(TypeError):
        list_folders(parent=MILK_FOLDER)  # type: ignore[call-arg]
    doc = inspect.getdoc(tasks.list_folders_async)
    assert doc is not None
    description, args = doc.split("Args:", 1)
    assert "the package filters after the fetch" in " ".join(description.split())
    assert all(name in args for name in ("code", "title", "``parent``"))


def test_list_folders_meta_is_the_table_of_contents() -> None:
    """The folders come from the answer that holds the leaves, so both tasks state the same
    operation, fetch and release (sdk-core ADR-0041, decisions 1 and 2)."""
    result = list_folders()
    assert result.meta == list_datasets().meta
    assert result.meta.endpoint == packaged_file("folders")["endpoint"] == "catalogue/toc/xml"
    assert result.meta.retrieved_at == fetched("folders")
    assert result.meta.vintage == index_record("folders")["creationDate"]
    assert result.meta.published_at_naive is True
    assert list_folders(search=MILK).meta.request == {"search": MILK}


def test_list_datasets_takes_no_argument_but_search() -> None:
    """Eurostat's table of contents takes no parameter, and an argument that upstream does
    not take is one of five words, ``search`` on a list task (conventions §1; sdk-core
    ADR-0061, decision 4): the tree is searched by ``search``."""
    assert list(inspect.signature(list_datasets).parameters) == ["search"]
    with pytest.raises(TypeError):
        list_datasets(path=MILK)  # type: ignore[call-arg]


def test_list_dataflows_takes_no_argument_but_search() -> None:
    """The package's copy of the dataflow query's ``all`` takes no filter, so ``search`` is
    the one argument, as on ``list_datasets`` (conventions §1; sdk-core ADR-0061, decision
    4)."""
    assert list(inspect.signature(list_dataflows).parameters) == ["search"]
    assert list(inspect.signature(tasks.list_dataflows_async).parameters) == ["search"]
    with pytest.raises(TypeError):
        list_dataflows(detail="allstubs")  # type: ignore[call-arg]


def test_list_datasets_search_finds_the_leaves_below_a_folder() -> None:
    """``search`` reads a leaf's ``path`` beside its code and title, by core's ``matches``
    (sdk-core ADR-0061, decision 2): a folder's title answers the 20 leaves below "Milk and
    milk products", those in the folders under it too, in the tree's order, and several
    folders as ``path`` joins them answer the leaves below them."""
    result = list_datasets(search=MILK)
    expected = [
        record["code"]
        for record in packaged_file("toc")["records"]
        if MILK.casefold() in folders_of(record["path"])
    ]
    assert row_codes(result.data) == expected
    assert len(result.data) == 20
    assert "apro_mk_cola" in expected
    assert result.meta.request == {"search": MILK}
    joined = "Animal production > Milk and milk products"
    assert row_codes(list_datasets(search=joined).data) == expected


def test_list_datasets_says_that_it_filters_after_the_fetch() -> None:
    """The task's docstring says that the package filters after the fetch (conventions §2;
    sdk-core ADR-0061, decision 2), and so does the tool's description, its text before
    ``Args:``."""
    doc = inspect.getdoc(tasks.list_datasets_async)
    assert doc is not None
    description = doc.split("Args:", 1)[0]
    assert "the package filters after the fetch" in " ".join(description.split())
    assert "path" in doc.split("Args:", 1)[1], "search names the folders it reads"


def test_list_dataflows_says_that_it_filters_after_the_fetch() -> None:
    """The same for the list of the Comext base's dataflows (conventions §2; sdk-core
    ADR-0061, decision 2), whose ``search`` names the two fields it reads."""
    doc = inspect.getdoc(tasks.list_dataflows_async)
    assert doc is not None
    description, args = doc.split("Args:", 1)
    assert "the package filters after the fetch" in " ".join(description.split())
    assert "``id``" in args
    assert "``label``" in args


def test_list_datasets_meta_is_the_packaged_answer() -> None:
    """sdk-core ADR-0041 decision 1 and decision D4 of
    https://github.com/xippios/sdk-eurostat/pull/6: the file's fetched, the operation,
    creationDate as vintage and its naive time as published_at."""
    result = list_datasets()
    created = index_record("toc")["creationDate"]
    assert result.meta.source == "eurostat"
    assert result.meta.endpoint == "catalogue/toc/xml" == packaged_file("toc")["endpoint"]
    assert result.meta.retrieved_at == fetched("toc")
    assert result.meta.notes == [], "one list, so no note of a second"
    assert result.meta.vintage == created
    assert re.fullmatch(r"\d{8}T\d{4}", created)
    assert result.meta.published_at == datetime.strptime(created, "%Y%m%dT%H%M")
    assert result.meta.published_at.tzinfo is None
    assert result.meta.published_at_naive is True
    assert result.meta.request == {}
    assert result.meta.total is None


def test_list_dataflows_meta_is_the_packaged_answer() -> None:
    """sdk-core ADR-0041 decision 1: the file's ``fetched``, the operation it was fetched
    from, its full URL on the Comext base, the list's ``updated`` as printed as vintage and
    the same time with its zone as published_at (conventions §4)."""
    result = list_dataflows()
    updated = index_record(DATAFLOWS)["updated"]
    assert result.meta.source == "eurostat"
    assert (
        result.meta.endpoint
        == packaged_file(DATAFLOWS)["endpoint"]
        == ("https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/dataflow/ESTAT/all")
    )
    assert result.meta.retrieved_at == fetched(DATAFLOWS)
    assert result.meta.vintage == updated
    assert result.meta.published_at == datetime.fromisoformat(updated)
    assert result.meta.published_at.tzinfo is not None, "Eurostat prints its zone"
    assert result.meta.published_at_naive is False
    assert result.meta.request == {}
    assert result.meta.total is None
    assert result.meta.notes == []
    assert list_dataflows(search="DS-").meta.request == {"search": "DS-"}


def test_list_datasets_search_keeps_code_title_or_folders_ignoring_case() -> None:
    result = list_datasets(search="MILK")
    expected = [
        record
        for record in packaged_file("toc")["records"]
        if any("milk" in record[name].casefold() for name in ("code", "title", "path"))
    ]
    assert [leaf.dump_upstream() for leaf in result.data] == [
        toc_record(record) for record in expected
    ]
    assert "apro_mk_cola" in row_codes(result.data)
    assert result.meta.request == {"search": "MILK"}


def test_list_datasets_search_by_code() -> None:
    result = list_datasets(search="apro_mk_cola")
    assert row_codes(result.data) == ["apro_mk_cola"]
    cola = result.data[0]
    assert isinstance(cola, Dataset)
    assert cola.type == LeafType.DATASET
    assert cola.path.endswith(" > Milk and milk products")
    record = next(
        record for record in packaged_file("toc")["records"] if record["code"] == cola.code
    )
    assert cola.last_update == toc_date(record["lastUpdate"])
    assert cola.last_modified == toc_date(record["lastModified"])


def test_list_datasets_reads_the_dates_day_first() -> None:
    """A leaf's ``lastUpdate`` and ``lastModified``, printed ``"02.10.2026"``, are read into
    a ``date``, the type that keeps all that upstream sends, with no text beside it
    (https://github.com/xippios/sdk-usda-esr/issues/60, part 3; conventions §3). The
    samples of the table of contents fix the order (``tests/test_refresh_reference.py``),
    and the packaged table is read in it, or in the ISO form a refresh on this model
    packages."""
    records = packaged_file("toc")["records"]
    leaves = list_datasets().data
    assert all(isinstance(leaf.last_update, date) for leaf in leaves)
    assert all(isinstance(leaf.last_modified, date) for leaf in leaves)
    assert [leaf.last_update for leaf in leaves] == [toc_date(r["lastUpdate"]) for r in records]
    assert [leaf.last_modified for leaf in leaves] == [toc_date(r["lastModified"]) for r in records]


def test_list_datasets_search_without_a_match_is_empty() -> None:
    assert list_datasets(search="no dataset is called this").data == []


def test_list_datasets_returns_a_new_list_each_call() -> None:
    first = list_datasets(search="apro_mk_cola")
    first.data.clear()
    assert list_datasets(search="apro_mk_cola").data


@pytest.mark.parametrize("name", ["GEO", "geo", "Geo"])
def test_list_codes_geo(name: str) -> None:
    """The codelist's name is matched without case and recorded in ``meta.request`` as the
    caller gave it (sdk-core ``docs/conventions.md`` §5)."""
    result = list_codes(name)
    raw = packaged_file("geo")
    info = index_record("geo")
    assert [code.dump_upstream() for code in result.data] == raw["records"]
    assert all(isinstance(code, Code) for code in result.data)
    assert result.meta.endpoint == "sdmx/2.1/codelist/ESTAT/GEO" == raw["endpoint"]
    assert result.meta.retrieved_at == fetched("geo")
    assert result.meta.vintage == info["version"]
    assert result.meta.published_at == datetime.fromisoformat(info["LAST_UPDATED"])
    assert result.meta.published_at.utcoffset() is not None
    assert result.meta.published_at_naive is False
    assert result.meta.request == {"codelist": name, "lang": "EN"}
    assert result.meta.total is None


@pytest.mark.parametrize("codelist", params.CODELISTS)
def test_list_codes_serves_every_packaged_codelist(codelist: str) -> None:
    result = list_codes(codelist.lower())
    raw = packaged_file(codelist.lower())
    origin = params.CODELISTS[codelist]
    assert raw["param"] == origin.param, "the dimension code the Statistics API takes"
    assert len(result.data) == len(raw["records"]) == index_record(codelist.lower())["count"]
    path = f"sdmx/2.1/codelist/ESTAT/{codelist}"
    assert result.meta.endpoint == (
        path if origin.base_url == BASE_URL else f"{COMEXT_BASE_URL}/{path}"
    )
    assert result.meta.vintage == index_record(codelist.lower())["version"]
    last_updated = index_record(codelist.lower())["LAST_UPDATED"]
    assert result.meta.published_at == (
        None if last_updated is None else datetime.fromisoformat(last_updated)
    ), "CXT_EU_FLUX carries no LAST_UPDATED"
    assert result.meta.request == {"codelist": codelist.lower(), "lang": "EN"}


def test_list_codes_serves_the_comext_codelists() -> None:
    """CXT_INDICATORS whole, CXT_PRODCOM2_TOTAL and CXT_FREE_ISO searched, CXT_EU_FLUX
    whole: the Comext base's codelists are served as the main base's are, their endpoint
    the full URL; one without LAST_UPDATED has no published_at."""
    indicators = list_codes("CXT_INDICATORS")
    assert Code(code="PRODVAL", label="Sold production value, euro") in indicators.data
    assert indicators.meta.endpoint == (f"{COMEXT_BASE_URL}/sdmx/2.1/codelist/ESTAT/CXT_INDICATORS")
    assert indicators.meta.published_at == datetime.fromisoformat(
        index_record("cxt_indicators")["LAST_UPDATED"]
    )
    fertilisers = list_codes("cxt_prodcom2_total", search="Animal or vegetable fertilisers")
    assert [code.code for code in fertilisers.data] == ["20158000"]
    assert fertilisers.meta.request == {
        "codelist": "cxt_prodcom2_total",
        "search": "Animal or vegetable fertilisers",
        "lang": "EN",
    }
    austria = list_codes("cxt_free_iso", search="austria")
    assert Code(code="AT", label="Austria") in austria.data
    assert austria.meta.endpoint == f"{COMEXT_BASE_URL}/sdmx/2.1/codelist/ESTAT/CXT_FREE_ISO"
    flows = list_codes("CXT_EU_FLUX")
    assert [code.dump_upstream() for code in flows.data] == packaged_file("cxt_eu_flux")["records"]
    assert Code(code="1", label="IMPORT") in flows.data
    assert flows.meta.vintage == index_record("cxt_eu_flux")["version"]
    assert flows.meta.published_at is None
    assert flows.meta.published_at_naive is False


def test_list_codes_search_keeps_code_or_label_ignoring_case() -> None:
    result = list_codes("geo", search="austria")
    assert Code(code="AT", label="Austria") in result.data
    assert all("austria" in (code.label or "").casefold() for code in result.data)
    assert result.meta.request == {"codelist": "geo", "search": "austria", "lang": "EN"}
    units = list_codes("unit", search="ths_t")
    assert "THS_T" in {code.code for code in units.data}


def test_list_codes_finds_the_units_that_eurostat_added() -> None:
    """The packaged UNIT holds the two codes that Eurostat added after 0.5.0
    (https://github.com/xippios/sdk-eurostat/issues/152)."""
    units = list_codes("UNIT", search="C_RCH")
    assert {"C_RCH_M", "C_RCH_A"} <= {code.code for code in units.data}


CODE_LIST_QUERY = "code_list_query"
CODELISTS_URL = f"{BASE_URL}/sdmx/2.1/codelist/ESTAT"
COMEXT_CODELISTS_URL = f"{COMEXT_BASE_URL}/sdmx/2.1/codelist/ESTAT"


def recorded_codelist(case: str) -> tuple[str, dict[str, Any]]:
    """The URL of a recorded ``codeListQuery`` and the body it answered."""
    fixture = load_fixture(FIXTURES / CODE_LIST_QUERY / f"{case}.json")
    body: dict[str, Any] = json.loads(fixture.response.body)
    return fixture.request.url, body


def recorded_codes(case: str) -> list[dict[str, str]]:
    """The codes of a recorded codelist in its order, each with its label."""
    category = recorded_codelist(case)[1]["category"]
    return [{"code": code, "label": category["label"][code]} for code in category["index"]]


def recorded_last_updated(case: str) -> datetime:
    """The ``LAST_UPDATED`` of a recorded codelist."""
    annotations = recorded_codelist(case)[1]["extension"]["annotation"]
    return datetime.fromisoformat(
        next(item["title"] for item in annotations if item["type"] == "LAST_UPDATED")
    )


def serve_no_codelist(replay_fixture: ReplayFixture, url: str) -> respx.Route:
    """NOT RECORDED at ``url``: the main base's refusal of MILK_ITEMS, HTTP 404 with fault 100
    (``code_list_query/unknown_codelist.json``), for another id, as ``CXT_FREQ_main_base.json``
    is the same fault for CXT_FREQ, and, assumed alike within the one operation, on the Comext
    base and for a version that the codelist lacks (conventions §10, kind 3)."""
    return replay_fixture(CODE_LIST_QUERY, "unknown_codelist", url=url)


@pytest.mark.parametrize("lang", [Lang.EN, "EN"])
def test_list_codes_answers_a_packaged_codelist_in_english_without_a_request(
    respx_mock: respx.MockRouter, lang: Lang
) -> None:
    result = list_codes("milkitem", lang=lang)
    assert [code.dump_upstream() for code in result.data] == packaged_file("milkitem")["records"]
    assert result.meta.retrieved_at == fetched("milkitem")
    assert not respx_mock.calls


def test_list_codes_asks_eurostat_for_a_codelist_the_package_does_not_carry(
    replay_fixture: ReplayFixture,
) -> None:
    """The codelist is asked by its id in capitals, as Eurostat's data structures write it,
    and recorded as the caller gave it; its release metadata is the answer's."""
    case = "NA_ITEM"
    route = replay_fixture(CODE_LIST_QUERY, case)
    before = datetime.now(UTC)
    result = list_codes("na_item")
    url, body = recorded_codelist(case)
    assert sent_urls(route) == [url]
    assert [code.model_dump() for code in result.data] == recorded_codes(case)
    assert Code(code="B1G", label="Value added, gross") in result.data
    assert result.meta.source == "eurostat"
    assert result.meta.endpoint == "codeListQuery", "the operation's name, conventions §2"
    assert_time_between(result.meta.retrieved_at, before, datetime.now(UTC))
    assert result.meta.vintage == body["extension"]["version"]
    assert result.meta.published_at == recorded_last_updated(case)
    assert result.meta.published_at.utcoffset() is not None
    assert result.meta.published_at_naive is False
    assert result.meta.request == {"codelist": "na_item", "lang": "EN"}
    assert result.meta.total is None
    found = list_codes("na_item", search="value added")
    assert Code(code="B1G", label="Value added, gross") in found.data
    assert all("value added" in (code.label or "").casefold() for code in found.data)
    assert found.meta.request == {"codelist": "na_item", "search": "value added", "lang": "EN"}
    assert route.call_count == 1, "the search reads the cached answer"


def test_list_codes_gives_a_packaged_codelist_in_french(replay_fixture: ReplayFixture) -> None:
    """The user guide documents the codelist query's ``lang`` in lower case, ``en``, ``fr``
    and ``de`` (``sdmx2-1/structure-queries.md``)."""
    case = "FREQ_fr"
    route = replay_fixture(CODE_LIST_QUERY, case)
    result = list_codes("freq", lang=Lang.FR)
    assert sent_urls(route) == [recorded_codelist(case)[0]]
    assert sent_urls(route)[0].endswith("/FREQ?format=JSON&lang=fr")
    assert [code.model_dump() for code in result.data] == recorded_codes(case)
    assert Code(code="M", label="Mensuel") in result.data
    assert result.meta.endpoint == "codeListQuery"
    assert result.meta.request == {"codelist": "freq", "lang": "FR"}


def test_list_codes_gives_the_latest_version_in_german(replay_fixture: ReplayFixture) -> None:
    """``latest`` is the guide's keyword for the newest version, a segment of the path
    (``sdmx2-1/structure-queries.md``), so it asks past the package's copy, and the answer
    names the version that it is."""
    case = "FREQ_latest_de"
    route = replay_fixture(CODE_LIST_QUERY, case)
    result = list_codes("freq", lang=cast(Lang, "DE"), version="latest")
    assert sent_urls(route) == [recorded_codelist(case)[0]]
    assert Code(code="M", label="Monatlich") in result.data
    assert result.meta.endpoint == "codeListQuery"
    assert result.meta.vintage == recorded_codelist(case)[1]["extension"]["version"] != "latest"
    assert result.meta.request == {"codelist": "freq", "lang": "DE", "version": "latest"}


def test_list_codes_gives_a_version_that_eurostat_published_before(
    replay_fixture: ReplayFixture,
) -> None:
    """MILKITEM 3.0 holds FCA, PCA and PAT, which the packaged version no longer holds."""
    case = "MILKITEM_3.0"
    route = replay_fixture(CODE_LIST_QUERY, case)
    result = list_codes("milkitem", version="3.0")
    assert sent_urls(route) == [recorded_codelist(case)[0]]
    assert [code.model_dump() for code in result.data] == recorded_codes(case)
    dropped = {code.code for code in result.data} - {
        code.code for code in list_codes("milkitem").data
    }
    assert {"FCA", "PCA", "PAT"} <= dropped
    assert result.meta.endpoint == "codeListQuery"
    assert result.meta.vintage == "3.0"
    assert result.meta.published_at == recorded_last_updated(case)
    assert result.meta.request == {"codelist": "milkitem", "lang": "EN", "version": "3.0"}
    assert route.call_count == 1, "the packaged codelist is read without a request"


def test_list_codes_asks_the_comext_base_for_a_cxt_codelist(replay_fixture: ReplayFixture) -> None:
    """The main base is not asked: it answers CXT_FREQ with HTTP 404
    (``docs/upstream/OBSERVED.md``, "The main base does not serve the Comext base's
    CXT_FREQ"). The codelist names no last update."""
    case = "CXT_FREQ"
    route = replay_fixture(CODE_LIST_QUERY, case)
    result = list_codes("cxt_freq")
    assert sent_urls(route) == [recorded_codelist(case)[0]]
    assert [code.model_dump() for code in result.data] == recorded_codes(case)
    assert result.meta.endpoint == "codeListQuery", "on either base, conventions §2"
    assert (result.meta.vintage, result.meta.published_at) == ("1.0", None)
    assert result.meta.published_at_naive is False


@pytest.mark.parametrize(
    ("codelist", "first", "second"),
    [
        ("CXT_OTHER", COMEXT_CODELISTS_URL, CODELISTS_URL),
        ("OTHER", CODELISTS_URL, COMEXT_CODELISTS_URL),
    ],
)
def test_list_codes_asks_the_other_base_where_the_first_has_no_such_codelist(
    replay_fixture: ReplayFixture, codelist: str, first: str, second: str
) -> None:
    """Two requests at most, the second on the other base, and the same call again within the
    cache's lifetime sends nothing: the base that answered is asked first, and its answer
    comes from the cache (conventions §8). NOT RECORDED for these ids: the recorded CXT_FREQ
    answers for one that the rule of the prefix misses, since the test asserts which base is
    asked when (conventions §10, kind 3)."""
    missing = serve_no_codelist(replay_fixture, f"{first}/{codelist}")
    found = replay_fixture(CODE_LIST_QUERY, "CXT_FREQ", url=f"{second}/{codelist}")
    result = list_codes(codelist)
    assert (missing.call_count, found.call_count) == (1, 1)
    assert result.meta.endpoint == "codeListQuery"
    assert list_codes(codelist).meta.retrieved_at == result.meta.retrieved_at
    assert list_codes(codelist, search="a").meta.retrieved_at == result.meta.retrieved_at
    assert (missing.call_count, found.call_count) == (1, 1), "no request sent again"


def test_list_codes_asks_the_other_base_where_the_first_finds_no_results(
    respx_mock: respx.MockRouter, replay_fixture: ReplayFixture
) -> None:
    """``classify`` reads the fault table's "No results found" at HTTP 400 as ``NotFoundError``
    too, so the other base is asked after it. NOT RECORDED: composed from the table's row 100
    at HTTP 400 (``api-statistics.md``) in the recorded array form (conventions §10, kind 2),
    and the recorded CXT_FREQ for another id, since the test asserts which bases are asked
    (conventions §10, kind 3)."""
    fault = {
        "status": 400,
        "id": 100,
        "label": "No results found: The result from the query is empty.",
    }
    missing = respx_mock.get(f"{CODELISTS_URL}/OTHER").mock(
        return_value=httpx.Response(400, json={"error": [fault]})
    )
    found = replay_fixture(CODE_LIST_QUERY, "CXT_FREQ", url=f"{COMEXT_CODELISTS_URL}/OTHER")
    assert list_codes("other").data
    assert (missing.call_count, found.call_count) == (1, 1)


def test_list_codes_asks_no_other_base_after_a_400_without_a_fault(
    respx_mock: respx.MockRouter,
) -> None:
    """An HTTP 400 without a fault of Eurostat's is core's ``UpstreamError``, and the other
    base is not asked. NOT RECORDED: a body of no shape the API sends, to show that the
    package leaves it to core (conventions §10, kind 5)."""
    route = respx_mock.get(f"{CODELISTS_URL}/NA_ITEM").mock(
        return_value=httpx.Response(400, text="", headers={"content-type": "text/html"})
    )
    with pytest.raises(UpstreamError) as refused:
        list_codes("na_item")
    assert refused.value.status == 400
    assert route.call_count == len(respx_mock.calls) == 1


@pytest.mark.parametrize("body", ["", "<html><title>Not Found</title></html>"])
def test_list_codes_asks_the_other_base_after_a_404_without_a_fault(
    respx_mock: respx.MockRouter, body: str
) -> None:
    """The package maps no HTTP 404 that it has not seen Eurostat send: one without a fault is
    core's ``NotFoundError`` (conventions §6; sdk-core ADR-0031, decision 2), on which
    ``list_codes`` asks the other base, and after both its own refusal. NOT RECORDED: bodies
    of no shape the API sends, to show that the package leaves them to core (conventions
    §10, kind 5)."""
    page = {"content-type": "text/html"}
    first = respx_mock.get(f"{CODELISTS_URL}/NA_ITEM").mock(
        return_value=httpx.Response(404, text=body, headers=page)
    )
    second = respx_mock.get(f"{COMEXT_CODELISTS_URL}/NA_ITEM").mock(
        return_value=httpx.Response(404, text=body, headers=page)
    )
    with pytest.raises(NotFoundError, match="holds no codelist for list_codes"):
        list_codes("na_item")
    assert (first.call_count, second.call_count) == (1, 1)


def test_list_codes_names_the_closest_packaged_codelists_for_one_neither_base_has(
    replay_fixture: ReplayFixture,
) -> None:
    """Both bases are asked once, and the refusal says so (conventions §5). The main base's
    refusal of MILK_ITEMS is recorded, and the Comext base's is not."""
    main = replay_fixture(CODE_LIST_QUERY, "unknown_codelist")
    comext = serve_no_codelist(replay_fixture, f"{COMEXT_CODELISTS_URL}/MILK_ITEMS")
    with pytest.raises(NotFoundError) as refused:
        list_codes("milk_items")
    assert sent_urls(main) == [recorded_codelist("unknown_codelist")[0]]
    assert sent_urls(comext) == [f"{COMEXT_CODELISTS_URL}/MILK_ITEMS?format=JSON&lang=en"]
    assert str(refused.value) == (
        "Eurostat holds no codelist for list_codes(codelist='milk_items'): its main base and "
        "its Comext base were asked, and neither has it. Did you mean MILKITEM (Item of milk)? "
        f"{tasks.CODES_OF_A_DATASET}"
    )
    assert "list_dataset_codes (over MCP, the tool eurostat_list_dataset_codes)" in (
        tasks.CODES_OF_A_DATASET
    )


def test_list_codes_names_no_packaged_codelist_where_none_is_close(
    replay_fixture: ReplayFixture,
) -> None:
    serve_no_codelist(replay_fixture, f"{CODELISTS_URL}/QQQ")
    serve_no_codelist(replay_fixture, f"{COMEXT_CODELISTS_URL}/QQQ")
    with pytest.raises(NotFoundError) as refused:
        list_codes("qqq")
    assert "Did you mean" not in str(refused.value)


def test_list_codes_names_the_closest_packaged_codelists_beside_a_version(
    replay_fixture: ReplayFixture,
) -> None:
    """The id may be wrong or the version, so the refusal says what to do for each."""
    serve_no_codelist(replay_fixture, f"{CODELISTS_URL}/GOE/29.0")
    serve_no_codelist(replay_fixture, f"{COMEXT_CODELISTS_URL}/GOE/29.0")
    with pytest.raises(NotFoundError) as refused:
        list_codes("goe", version="29.0")
    assert str(refused.value) == (
        "Eurostat holds no codelist for list_codes(codelist='goe', version='29.0'): its main "
        "base and its Comext base were asked, and neither has it. Did you mean GEO "
        "(Geopolitical entity (reporting))? Leave version out for a codelist's latest version. "
        f"{tasks.CODES_OF_A_DATASET}"
    )


@pytest.mark.parametrize(
    ("arguments", "call", "advice"),
    [
        (
            {"version": "99.0"},
            "version='99.0'",
            "leave version out for its copy, or give version='latest' for Eurostat's newest.",
        ),
        ({"version": "latest"}, "version='latest'", "leave version out for its copy."),
        ({"lang": "FR"}, "lang='FR'", "leave lang out for its copy."),
        (
            {"lang": "FR", "version": "99.0"},
            "lang='FR', version='99.0'",
            "leave lang and version out for its copy, or give version='latest' for Eurostat's "
            "newest.",
        ),
    ],
)
def test_list_codes_names_the_packaged_copy_of_a_codelist_neither_base_has_as_asked(
    replay_fixture: ReplayFixture, arguments: dict[str, Any], call: str, advice: str
) -> None:
    """The package carries GEO, so the refusal asks for no other id: it names the copy that
    the call without these arguments answers."""
    version = arguments.get("version")
    path = "GEO" if version is None else f"GEO/{version}"
    serve_no_codelist(replay_fixture, f"{CODELISTS_URL}/{path}")
    serve_no_codelist(replay_fixture, f"{COMEXT_CODELISTS_URL}/{path}")
    with pytest.raises(NotFoundError) as refused:
        list_codes("geo", **arguments)
    assert str(refused.value) == (
        f"Eurostat holds no codelist for list_codes(codelist='geo', {call}): its main base and "
        "its Comext base were asked, and neither has it. The package carries GEO "
        f"{index_record('geo')['version']} with English labels: {advice}"
    )


@pytest.mark.parametrize("codelist", ["", " ", ".", "..", "all", "ALL"])
def test_list_codes_refuses_a_name_that_no_path_holds_or_that_asks_for_every_codelist(
    respx_mock: respx.MockRouter, codelist: str
) -> None:
    """``codelist/ESTAT/`` and ``codelist/ESTAT/all`` ask for every codelist of Eurostat
    ("The keyword 'all' can be used as a wildcard", ``sdmx2-1/structure-queries.md``), and a
    URL resolves a dot segment away."""
    with pytest.raises(InvalidRequestError, match=r"^codelist=") as refused:
        list_codes(codelist)
    assert UNSENT in str(refused.value)
    assert not respx_mock.calls


@pytest.mark.parametrize("version", ["", ".", "..", "all"])
def test_list_codes_refuses_a_version_that_names_none(
    respx_mock: respx.MockRouter, version: str
) -> None:
    with pytest.raises(InvalidRequestError, match=r"^version=") as refused:
        list_codes("geo", version=version)
    assert "or 'latest' for Eurostat's newest" in str(refused.value)
    assert UNSENT in str(refused.value)
    assert not respx_mock.calls


def test_list_codes_refuses_another_language(respx_mock: respx.MockRouter) -> None:
    with pytest.raises(InvalidRequestError, match=r"^lang='IT' is not one of 'EN', 'FR', 'DE'"):
        list_codes("geo", lang=cast(Lang, "IT"))
    assert not respx_mock.calls


def test_list_codes_refuses_a_last_update_it_cannot_read(respx_mock: respx.MockRouter) -> None:
    """NOT RECORDED: the recorded FREQ in French with its ``LAST_UPDATED`` changed in memory to
    a text that is no time (conventions §10, kind 4)."""
    url, body = recorded_codelist("FREQ_fr")
    for item in body["extension"]["annotation"]:
        if item["type"] == "LAST_UPDATED":
            item["title"] = "yesterday"
    respx_mock.get(url).mock(return_value=httpx.Response(200, json=body))
    with pytest.raises(ValidationError, match="codeListQuery"):
        list_codes("freq", lang=Lang.FR)


@pytest.mark.anyio
async def test_list_datasets_tool_cuts_the_whole_list_with_its_note() -> None:
    payload = await mcp_call(server, "eurostat_list_datasets", {})
    cap = tasks.MCP_CAPS["list_datasets"]
    shown = len(payload["data"])
    total = index_record("toc")["count"]
    assert 0 < shown <= cap.max_rows
    assert cap.paged, "a packaged table: a continuation sends upstream no request"
    assert payload["note"] == (
        f"showing {shown} of {total} rows (cap: {cap.max_rows} rows or {cap.max_bytes} bytes); "
        "pass search, a part of the code, the title or the folders (apro_mk, milk, Milk and "
        f"milk products), to see the rest; continue with offset={shown}"
    )
    assert payload["meta"]["vintage"] == index_record("toc")["creationDate"]
    assert payload["meta"]["published_at_naive"] is True


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("tool", "arguments", "record"),
    [
        ("eurostat_list_datasets", {}, "toc"),
        ("eurostat_list_folders", {}, "folders"),
        ("eurostat_list_codes", {"codelist": "geo"}, "geo"),
    ],
)
async def test_a_list_tool_continues_at_its_offset_without_a_request(
    respx_mock: respx.MockRouter, tool: str, arguments: dict[str, Any], record: str
) -> None:
    """The list tools answer these from packaged tables, so their caps are paged (sdk-core
    ADR-0047): the note of a cut answer names the ``offset`` to continue with, and the
    next page runs the task again and sends nothing."""
    first = await mcp_call(server, tool, arguments)
    shown = len(first["data"])
    second = await mcp_call(server, tool, {**arguments, "offset": shown})
    total = index_record(record)["count"]
    assert second["note"].startswith(f"showing rows {shown + 1} to ")
    assert f" of {total}" in second["note"]
    assert second["data"][0] != first["data"][0]
    assert not respx_mock.calls, "a continuation sends upstream no request"


@pytest.mark.anyio
async def test_the_codes_tool_continues_a_live_codelist_from_the_cache(
    respx_mock: respx.MockRouter,
) -> None:
    """A cut answer of a codelist asked live continues without a request, since the client's
    cache holds it (conventions §8). NOT RECORDED: the recorded CXT_FREQ with 2,000 codes in
    memory (conventions §10, kind 4)."""
    url, body = recorded_codelist("CXT_FREQ")
    codes = [f"C{n:04}" for n in range(2000)]
    body["category"] = {"index": codes, "label": {code: f"Label {code}" for code in codes}}
    route = respx_mock.get(url).mock(return_value=httpx.Response(200, json=body))
    arguments = {"codelist": "cxt_freq"}
    first = await mcp_call(server, "eurostat_list_codes", arguments)
    shown = len(first["data"])
    assert first["note"].endswith(f"continue with offset={shown}")
    second = await mcp_call(server, "eurostat_list_codes", arguments | {"offset": shown})
    assert second["data"][0]["code"] == codes[shown]
    assert route.call_count == 1, "the continuation sends nothing"


@pytest.mark.anyio
async def test_the_codes_tool_continues_a_codelist_of_the_second_base_without_a_request(
    respx_mock: respx.MockRouter, replay_fixture: ReplayFixture
) -> None:
    """A codelist that only the second base asked has costs the first base's refusal once:
    the continuation asks the base that answered, whose answer the cache holds, and sends
    Eurostat no request (conventions §8; sdk-core ADR-0061, decision 9). NOT RECORDED: the
    recorded CXT_FREQ with 2,000 codes in memory, served for another id (conventions §10,
    kind 4), after the main base's recorded refusal of another id (kind 3)."""
    serve_no_codelist(replay_fixture, f"{CODELISTS_URL}/OTHER")
    _, body = recorded_codelist("CXT_FREQ")
    codes = [f"C{n:04}" for n in range(2000)]
    body["category"] = {"index": codes, "label": {code: f"Label {code}" for code in codes}}
    respx_mock.get(f"{COMEXT_CODELISTS_URL}/OTHER").mock(
        return_value=httpx.Response(200, json=body)
    )
    first = await mcp_call(server, "eurostat_list_codes", {"codelist": "other"})
    shown = len(first["data"])
    assert len(respx_mock.calls) == 2, "the first base's refusal, then the second's answer"
    second = await mcp_call(server, "eurostat_list_codes", {"codelist": "other", "offset": shown})
    assert second["data"][0]["code"] == codes[shown]
    assert len(respx_mock.calls) == 2, "the continuation sends nothing"


def test_list_codes_names_the_package_s_copy_as_the_default_version() -> None:
    """Eurostat's own default is the latest version, and the package's, ``None``, answers its
    copy of a packaged codelist, fetched at ``meta.retrieved_at``, by its packaged lists' rule
    (sdk-core ADR-0041, decision 1): the docstring says so, and that ``"latest"`` asks
    Eurostat (conventions §2; sdk-core ADR-0060, decision 8)."""
    assert inspect.signature(list_codes).parameters["version"].default is None
    doc = inspect.getdoc(tasks.list_codes_async)
    assert doc is not None
    version = " ".join(doc.split("version:", 1)[1].split())
    assert "None, the default, answers the package's copy" in version
    assert "meta.retrieved_at" in version
    assert "Eurostat's own default" in version
    assert '"latest"' in version


@pytest.mark.anyio
async def test_list_datasets_tool_end_to_end() -> None:
    payload = await mcp_call(server, "eurostat_list_datasets", {"search": "apro_mk_cola"})
    assert "note" not in payload
    assert [leaf["code"] for leaf in payload["data"]] == ["apro_mk_cola"]
    assert set(payload["data"][0]) == {
        "code",
        "type",
        "title",
        "path",
        "last_update",
        "last_modified",
        "data_start",
        "data_end",
        "values",
        "metadata_html",
        "short_description",
        "folder",
        "source",
    }
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", payload["data"][0]["last_update"]), "an ISO date"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", payload["data"][0]["last_modified"])
    assert payload["meta"]["endpoint"] == "catalogue/toc/xml"
    assert payload["meta"]["request"] == {"search": "apro_mk_cola"}


@pytest.mark.anyio
async def test_list_folders_tool_cuts_the_whole_list_and_finds_a_folder() -> None:
    """The tool answers a folder with its three fields, and cuts the whole tree with a note
    that names ``search`` and the ``offset`` to continue with (conventions §8)."""
    payload = await mcp_call(server, "eurostat_list_folders", {"search": MILK})
    assert "note" not in payload
    assert payload["data"] == [{"code": MILK_FOLDER, "title": MILK, "parent": "apro_anip"}]
    assert payload["meta"]["endpoint"] == "catalogue/toc/xml"
    cap = tasks.MCP_CAPS["list_folders"]
    whole = await mcp_call(server, "eurostat_list_folders", {})
    shown = len(whole["data"])
    assert whole["note"] == (
        f"showing {shown} of {index_record('folders')['count']} rows (cap: {cap.max_rows} rows "
        f"or {cap.max_bytes} bytes); pass search, a part of the code, of the title or of the "
        "code of the folder above (apro_mk, milk), to see the rest; continue with "
        f"offset={shown}"
    )


@pytest.mark.anyio
async def test_list_dataflows_tool_serves_the_whole_list_and_a_page_of_it() -> None:
    """The tool answers the packaged list whole, under its paged cap, whose note names
    ``search``: a continuation reads the same packaged list and sends nothing (conventions
    §8; sdk-core ADR-0047)."""
    cap = tasks.MCP_CAPS["list_dataflows"]
    assert cap.paged
    assert cap.note == "pass search, a part of the id or of the label (DS-, trade), to see the rest"
    payload = await mcp_call(server, "eurostat_list_dataflows", {})
    assert "note" not in payload
    assert [row["id"] for row in payload["data"]] == [
        record["extension"]["id"] for record in flow_records()
    ]
    assert payload["meta"]["endpoint"] == packaged_file(DATAFLOWS)["endpoint"]
    assert payload["meta"]["vintage"] == index_record(DATAFLOWS)["updated"]
    assert payload["meta"]["published_at_naive"] is False
    second = await mcp_call(server, "eurostat_list_dataflows", {"offset": 1})
    assert second["data"] == payload["data"][1:]


@pytest.mark.anyio
async def test_list_dataflows_tool_serves_a_comext_dataflow_with_its_times() -> None:
    """A DS- dataset over MCP: its dataflow's fields under their own names and its times as
    ISO 8601 with the zone Eurostat prints."""
    payload = await mcp_call(server, "eurostat_list_dataflows", {"search": "DS-045409"})
    (trade,) = payload["data"]
    assert payload["meta"]["request"] == {"search": "DS-045409"}
    record = next(r for r in flow_records() if r["extension"]["id"] == "DS-045409")
    assert trade["id"] == "DS-045409"
    assert trade["label"] == record["label"]
    assert trade["dissemination_object_type"] == "DATASET"
    updated = datetime.fromisoformat(flow_annotation(record, "UPDATE_DATA", "date"))
    assert datetime.fromisoformat(trade["update_data"]) == updated
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}", trade["update_data"])
    assert trade["esms_html"] == flow_annotation(record, "ESMS_HTML", "href")
    assert "notes" not in payload["meta"], "one list, so no note of a second"


@pytest.mark.anyio
async def test_list_codes_tool_cuts_geo_with_its_note() -> None:
    payload = await mcp_call(server, "eurostat_list_codes", {"codelist": "geo"})
    cap = tasks.MCP_CAPS["list_codes"]
    shown = len(payload["data"])
    total = index_record("geo")["count"]
    assert 0 < shown <= cap.max_rows < total
    assert cap.paged, "a packaged table: a continuation sends upstream no request"
    assert payload["note"] == (
        f"showing {shown} of {total} rows (cap: {cap.max_rows} rows or {cap.max_bytes} bytes); "
        "pass search, a part of the code or of the label (AT, austria), to see the rest; "
        f"continue with offset={shown}"
    )
    assert payload["meta"]["vintage"] == index_record("geo")["version"]
    assert payload["meta"]["request"] == {"codelist": "geo", "lang": "EN"}


@pytest.mark.anyio
async def test_list_codes_tool_answers_unit_whole() -> None:
    """UNIT, the largest codelist of the main base but GEO, fits the cap: 1,000 rows
    within 64 KB."""
    payload = await mcp_call(server, "eurostat_list_codes", {"codelist": "UNIT"})
    assert "note" not in payload
    assert len(payload["data"]) == index_record("unit")["count"]
    assert payload["meta"]["request"] == {"codelist": "UNIT", "lang": "EN"}


def test_the_text_on_the_result_caps_counts_unit_as_packaged() -> None:
    """The text under ``MCP_CAPS`` gives the number of UNIT's codes, so a refresh that moves
    it fails here until the text follows."""
    source = Path(tasks.__file__).read_text(encoding="utf-8")
    text = " ".join(source.partition("\nMCP_CAPS")[2].split('"""')[1].split())
    assert re.findall(r"UNIT's ([\d,]+) codes", text) == [f"{index_record('unit')['count']:,}"]


@pytest.mark.anyio
async def test_list_codes_tool_answers_the_refusal_as_text(
    replay_fixture: ReplayFixture,
) -> None:
    serve_no_codelist(replay_fixture, f"{CODELISTS_URL}/GOE")
    serve_no_codelist(replay_fixture, f"{COMEXT_CODELISTS_URL}/GOE")
    text = await mcp_call_text(server, "eurostat_list_codes", {"codelist": "goe"})
    assert text.startswith("error: NotFoundError: Eurostat holds no codelist for list_codes(")
    assert "Did you mean GEO" in text


def test_list_codes_route_end_to_end(replay_fixture: ReplayFixture) -> None:
    """Scalar parameters make the route a GET with query parameters (sdk-core ADR-0007), and a
    codelist that neither base has is HTTP 404 there (conventions §5)."""
    serve_no_codelist(replay_fixture, f"{CODELISTS_URL}/GOE")
    serve_no_codelist(replay_fixture, f"{COMEXT_CODELISTS_URL}/GOE")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answer = http.get("/eurostat/list_codes", params={"codelist": "geo", "search": "austria"})
        refused = http.get("/eurostat/list_codes", params={"codelist": "goe"})
    assert answer.status_code == 200
    assert {"code": "AT", "label": "Austria"} in answer.json()["data"]
    assert answer.json()["meta"]["vintage"] == index_record("geo")["version"]
    assert refused.status_code == 404


DATA_QUERY = "data_query"
MILK_SLICE = "apro_mk_cola_AT_THS_T_2022_2023"
MILK_SLICE_GZ = "apro_mk_cola_AT_THS_T_2022_2023_compressed"
MILK_KEY = "A...THS_T.AT"
DATA_URL = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data"
PRODCOM_SLICE = "DS-059358_A_AT_10411200_2022_2023"
PRODCOM_SLICE_GZ = "DS-059358_A_AT_10411200_2022_2023_compressed"
PRODCOM_KEY = "A.AT.10411200."
"""DS-059358's key: freq A, reporter AT, product 10411200, every indicator."""
COMEXT_DATA_URL = f"{COMEXT_BASE_URL}/sdmx/2.1/data"


def recorded_data(case: str) -> Fixture:
    return load_fixture(FIXTURES / DATA_QUERY / f"{case}.json")


def data_query_row(parameter: str) -> str:
    """The row of ``parameter`` in the table of sdmx2-1/data-query.md, as one line."""
    page = (GUIDE / "sdmx2-1" / "data-query.md").read_text(encoding="utf-8")
    return next(line for line in page.splitlines() if line.startswith(f"| {parameter} |"))


def leftovers(directory: Path) -> list[str]:
    """What a download left in ``directory``: nothing, after a refusal."""
    return sorted(path.name for path in directory.iterdir())


def test_download_dataset_apro_mk_cola(replay_fixture: ReplayFixture, tmp_path: Path) -> None:
    route = replay_fixture(DATA_QUERY, MILK_SLICE_GZ)
    recorded = recorded_data(MILK_SLICE_GZ)
    dest = tmp_path / "milk.csv.gz"
    before = datetime.now(UTC)
    result = download_dataset(
        "apro_mk_cola",
        MILK_KEY,
        start_period="2022",
        end_period="2023",
        format=DataFormat.SDMX_CSV,
        compressed=True,
        dest=dest,
    )
    after = datetime.now(UTC)
    assert sent_urls(route) == [recorded.request.url], "one exchange on the wire"
    assert recorded.request.url.endswith(
        f"/apro_mk_cola/{MILK_KEY}?format=SDMX-CSV&startPeriod=2022&endPeriod=2023&compressed=true"
    )
    downloaded = result.data
    assert isinstance(downloaded, Downloaded)
    assert downloaded.path == dest
    assert dest.read_bytes() == recorded.response.content, "the gzip file as Eurostat sent it"
    assert downloaded.bytes == len(recorded.response.content)
    assert downloaded.content_type == "application/vnd.sdmx.data+csv;version=1.0.0"
    assert downloaded.filename == "estat_apro_mk_cola_filtered_en.csv.gz"
    assert downloaded.etag is None
    assert downloaded.last_modified is None
    assert_time_between(downloaded.retrieved_at, before, after)
    assert leftovers(tmp_path) == ["milk.csv.gz"], "no temporary file left"
    meta = result.meta
    assert meta.source == "eurostat"
    assert meta.endpoint == "dataQuery"
    assert meta.retrieved_at == downloaded.retrieved_at
    assert meta.vintage == "05/10/26 23:00:00", "LAST UPDATE as printed"
    assert meta.published_at == datetime(2026, 10, 5, 23, 0)
    assert meta.published_at == next(parse_sdmx_csv(dest)).last_update
    assert meta.published_at.tzinfo is None
    assert meta.published_at_naive is True
    assert meta.request == {
        "flow_ref": "apro_mk_cola",
        "key": MILK_KEY,
        "start_period": "2022",
        "end_period": "2023",
        "format": "SDMX-CSV",
        "compressed": True,
    }
    assert meta.request["key"] != REDACTED, (
        "the SDMX series key is data (sdk-core ADR-0040 decision 6)"
    )
    assert meta.total is None


@pytest.mark.parametrize(
    ("cube", "sample"),
    [
        ("apro_mk_cola_AT_2022_2023", MILK_SLICE),
        (PRODCOM, PRODCOM_SLICE),
        ("DS-045409_AT_DE_15071090_2023", "DS-045409_M_AT_DE_15071090_2023"),
    ],
    ids=["main", "comext", "comext-trade"],
)
def test_download_dataset_reads_last_update_day_first(cube: str, sample: str) -> None:
    """The recorded pairs fix the order: the JSON-stat answer's ``updated`` and the
    SDMX-CSV answer's ``LAST UPDATE`` of one dataset, recorded the same day, are one time,
    the CSV's printed day first and without the zone, on either base (apro_mk_cola's
    05/10/26, DS-059358's 20/10/26, DS-045409's 16/10/26). The sample, handed to the parser
    straight, is an input of the test, not an answer from Eurostat."""
    updated = datetime.fromisoformat(recorded_updated(cube))
    printed = next(parse_sdmx_csv(FIXTURES / "files" / "sdmx-csv" / f"{sample}.csv"))
    assert printed.last_update == updated.replace(tzinfo=None)


def test_download_dataset_ds_059358_on_the_comext_base(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    route = replay_fixture(DATA_QUERY, PRODCOM_SLICE_GZ)
    recorded = recorded_data(PRODCOM_SLICE_GZ)
    dest = tmp_path / "fish_oil.csv.gz"
    result = download_dataset(
        "DS-059358",
        PRODCOM_KEY,
        start_period="2022",
        end_period="2023",
        format=DataFormat.SDMX_CSV,
        compressed=True,
        dest=dest,
    )
    assert sent_urls(route) == [recorded.request.url], "one exchange on the wire"
    assert recorded.request.url == (
        f"{COMEXT_DATA_URL}/DS-059358/{PRODCOM_KEY}?format=SDMX-CSV&startPeriod=2022"
        "&endPeriod=2023&compressed=true"
    ), "the Comext host and path, the code as given"
    assert dest.read_bytes() == recorded.response.content, "the gzip file as Eurostat sent it"
    assert result.data.bytes == len(recorded.response.content)
    assert result.data.content_type == "application/vnd.sdmx.data+csv;version=1.0.0"
    assert result.data.filename == "estat_ds-059358_filtered_en.csv.gz"
    assert leftovers(tmp_path) == ["fish_oil.csv.gz"]
    rows = list(parse_sdmx_csv(dest))
    assert {tuple(row.dimensions) for row in rows} == {
        ("freq", "reporter", "product", "indicators")
    }
    assert all(row.attributes == {} and row.obs_flag is None for row in rows), "no attribute"
    values = {(row.dimensions["indicators"], row.time_period): row for row in rows}
    assert values[("QNTUNIT", "2022")].obs_value == "KG", "a unit among the measures, as printed"
    assert values[("SCQNTFLAG", "2023")].obs_value == values[("SCVALFLAG", "2023")].obs_value
    assert values[("SCQNTFLAG", "2023")].obs_value == ":E"
    texts = {row.obs_value for row in rows if row.obs_value_number is None}
    assert texts == {"KG", ":E"}, "the texts that read as no number"
    assert values[("EXPVAL", "2022")].obs_value == "349477"
    assert values[("EXPVAL", "2022")].obs_value_number == Decimal("349477")
    meta = result.meta
    assert meta.endpoint == "dataQuery"
    assert meta.vintage == "20/10/26 11:00:00", "LAST UPDATE as printed"
    assert meta.published_at == datetime(2026, 10, 20, 11, 0) == rows[0].last_update
    assert meta.published_at_naive is True
    assert meta.request == {
        "flow_ref": "DS-059358",
        "key": PRODCOM_KEY,
        "start_period": "2022",
        "end_period": "2023",
        "format": "SDMX-CSV",
        "compressed": True,
    }


def test_download_dataset_without_a_key_downloads_the_whole_dataset(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """A download without a key asks for ``data/{flowRef}`` alone, every code of every
    dimension, and writes the whole dataset as Eurostat sent it (``docs/upstream/OBSERVED.md``,
    "A data query without a key answered a whole dataset at once"); ``key`` is recorded as
    the empty string sent."""
    case = "sdg_13_70a"
    route = replay_fixture(DATA_QUERY, case)
    recorded = recorded_data(case)
    dest = tmp_path / "whole.csv"
    result = download_dataset("sdg_13_70a", format=DataFormat.SDMX_CSV, dest=dest)
    assert sent_urls(route) == [recorded.request.url]
    assert recorded.request.url == f"{DATA_URL}/sdg_13_70a?format=SDMX-CSV"
    assert dest.read_bytes() == recorded.response.content
    rows = list(parse_sdmx_csv(dest))
    assert {row.dataflow for row in rows} == {"ESTAT:SDG_13_70A(1.0)"}
    assert len({row.dimensions["geo"] for row in rows}) > 1, "every geo"
    assert len({row.time_period for row in rows}) > 1, "every period"
    assert result.meta.published_at == rows[0].last_update
    assert result.meta.request == {
        "flow_ref": "sdg_13_70a",
        "key": "",
        "format": "SDMX-CSV",
        "compressed": False,
    }


def test_download_dataset_sends_last_n_observations_and_quotes_the_key(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``+`` and the dots stay in the key, ``lastNObservations`` follows ``format``, and the
    file holds the last two observations of each series, one series per code the ``+``
    joins."""
    case = "apro_mk_cola_PRD_D1110D_THS_T_AT_DE_last_2"
    route = replay_fixture(DATA_QUERY, case)
    recorded = recorded_data(case)
    key = "A.PRD.D1110D.THS_T.AT+DE"
    dest = tmp_path / "last.csv"
    result = download_dataset(
        "apro_mk_cola", key, last_n_observations=2, format=DataFormat.SDMX_CSV, dest=dest
    )
    assert sent_urls(route) == [recorded.request.url]
    assert (
        recorded.request.url == f"{DATA_URL}/apro_mk_cola/{key}?format=SDMX-CSV&lastNObservations=2"
    )
    rows = list(parse_sdmx_csv(dest))
    periods: dict[str, list[str | None]] = {}
    for row in rows:
        periods.setdefault(row.dimensions["geo"], []).append(row.time_period)
    assert sorted(periods) == ["AT", "DE"], "the two codes of the key"
    assert all(len(found) == 2 for found in periods.values()), "two observations each"
    assert result.meta.request == {
        "flow_ref": "apro_mk_cola",
        "key": key,
        "last_n_observations": 2,
        "format": "SDMX-CSV",
        "compressed": False,
    }


def test_download_dataset_answers_an_empty_file_without_a_release(
    respx_mock: respx.MockRouter, tmp_path: Path
) -> None:
    """NOT RECORDED: the recorded plain answer cut to its header line in memory, served
    with its recorded headers: a file without a row has no ``LAST UPDATE`` to read
    (conventions §10, kind 4)."""
    recorded = recorded_data(MILK_SLICE)
    header = recorded.response.content.split(b"\r\n", 1)[0] + b"\r\n"
    respx_mock.route(method="GET", host="ec.europa.eu").mock(
        return_value=httpx.Response(200, headers=recorded.response.headers, content=header)
    )
    result = download_dataset(
        "apro_mk_cola", MILK_KEY, format=DataFormat.SDMX_CSV, dest=tmp_path / "empty.csv"
    )
    assert result.data.bytes == len(header)
    assert result.meta.vintage is None
    assert result.meta.published_at is None
    assert result.meta.published_at_naive is False


def test_download_dataset_refuses_a_last_update_it_cannot_read(
    respx_mock: respx.MockRouter, tmp_path: Path
) -> None:
    """NOT RECORDED: the recorded plain answer with its LAST UPDATE printed year first in
    memory, served with its recorded headers (conventions §10, kind 4). The file is written
    and stays at ``dest``; the parser's refusal names the row and the form expected, never
    the text."""
    recorded = recorded_data(MILK_SLICE)
    body = recorded.response.content.replace(b"05/10/26 23:00:00", b"2026-10-05 23:00:00")
    respx_mock.route(method="GET", host="ec.europa.eu").mock(
        return_value=httpx.Response(200, headers=recorded.response.headers, content=body)
    )
    dest = tmp_path / "milk.csv"
    with pytest.raises(ValidationError) as refused:
        download_dataset("apro_mk_cola", MILK_KEY, format=DataFormat.SDMX_CSV, dest=dest)
    assert str(refused.value).startswith("eurostat sdmx-csv line 2: ")
    assert "LAST UPDATE is not printed as dd/mm/yy HH:MM:SS" in str(refused.value)
    assert "2026-10-05" not in str(refused.value), "no value in the text"
    assert dest.read_bytes() == body, "the file stays at dest"
    assert leftovers(tmp_path) == ["milk.csv"]


@pytest.mark.parametrize("key", [".", ".."])
def test_download_dataset_refuses_a_dot_segment_key(
    respx_mock: respx.MockRouter, tmp_path: Path, key: str
) -> None:
    with pytest.raises(InvalidRequestError, match='pass key="" for every code') as refused:
        download_dataset("apro_mk_cola", key, dest=tmp_path / "f.csv.gz")
    assert str(refused.value).endswith(f'pass key="" for every code of every dimension. {UNSENT}')
    assert not respx_mock.calls, "refused before any request"


def test_download_dataset_refuses_a_directory_or_a_missing_one(
    respx_mock: respx.MockRouter, tmp_path: Path
) -> None:
    """Core's own text (``check_dest``, which ``AsyncClient.download`` calls), as the
    taxonomy's refusal, saying that nothing was sent (conventions §5)."""
    with pytest.raises(InvalidRequestError) as directory:
        download_dataset("apro_mk_cola", MILK_KEY, dest=tmp_path)
    assert str(directory.value) == f"dest is a directory; name the file to write. {UNSENT}"
    with pytest.raises(InvalidRequestError) as missing:
        download_dataset("apro_mk_cola", MILK_KEY, dest=tmp_path / "no" / "f.csv.gz")
    assert str(missing.value) == f"dest's directory does not exist; create it first. {UNSENT}"
    assert not respx_mock.calls, "refused before any request"


def test_download_dataset_defaults_to_eurostat_s_own_request() -> None:
    """Each setting of the data query defaults to Eurostat's own (conventions §2; sdk-core
    ADR-0060, decision 8): no ``format``, for SDMX-ML 2.1 Generic, "supported by default",
    no ``compressed``, which asks for the gzip file, and no other parameter, as the user
    guide's table has them (``sdmx2-1/data-query.md``)."""
    parameters = inspect.signature(download_dataset).parameters
    wrapper = inspect.signature(api.sdmx.data_query).parameters
    assert parameters["format"].default is None is wrapper["format"].default
    assert parameters["compressed"].default is False is wrapper["compressed"].default
    assert "than SDMX-ML 2.1 Generic, which is supported by default" in data_query_row("format")
    assert data_query_row("compressed") == (
        "| compressed | To get responses in .gz compressed format |"
    )
    added = [
        "provider_ref",
        "first_n_observations",
        "detail",
        "return_data",
        "lang",
        "label",
    ]
    assert all(parameters[name].default is None for name in added)


WADL_MEDIA_TYPES = {
    None: "application/vnd.sdmx.genericdata+xml;version=2.1",
    DataFormat.SDMX_2_1_STRUCTURED: "application/vnd.sdmx.structurespecificdata+xml;version=2.1",
    DataFormat.TSV: "text/tab-separated-values",
}
"""The media type of each form that is not recorded, as the WADL lists ``dataQuery``'s
representations (``docs/upstream/api/sdmx-rest.wadl``)."""


@pytest.mark.parametrize(
    ("form", "name"),
    [
        (None, "SDMX-ML 2.1 Generic, Eurostat's default form"),
        (DataFormat.SDMX_2_1_STRUCTURED, "SDMX-ML 2.1 Structure Specific Data"),
        (DataFormat.TSV, "TSV"),
    ],
    ids=["default", "structured", "tsv"],
)
def test_download_dataset_writes_a_form_it_reads_no_release_of(
    respx_mock: respx.MockRouter, tmp_path: Path, form: DataFormat | None, name: str
) -> None:
    """Eurostat's default form, SDMX-ML 2.1 Generic, its structure-specific form and TSV are
    written as Eurostat sends them, and the package reads no release from them, so
    ``meta.vintage`` and ``meta.published_at`` are ``None`` and a note says why. NOT
    RECORDED: the recorded plain SDMX-CSV answer served under the media type that the WADL
    lists for the form, its ``Content-Type`` replaced in memory, at the URL of the form; the
    test asserts what the package sends and does, not what Eurostat answers (conventions §10,
    kind 4)."""
    recorded = recorded_data(MILK_SLICE)
    headers = [
        *((name, value) for name, value in recorded.response.headers if name != "content-type"),
        ("content-type", WADL_MEDIA_TYPES[form]),
    ]
    route = respx_mock.route(method="GET", host="ec.europa.eu").mock(
        return_value=httpx.Response(200, headers=headers, content=recorded.response.content)
    )
    dest = tmp_path / "slice"
    result = download_dataset(
        "apro_mk_cola", MILK_KEY, start_period="2022", end_period="2023", format=form, dest=dest
    )
    settings = {} if form is None else {"format": form.value}
    asked = "" if form is None else f"format={form.value}&"
    assert sent_urls(route) == [
        f"{DATA_URL}/apro_mk_cola/{MILK_KEY}?{asked}startPeriod=2022&endPeriod=2023"
    ], "no compressed by default"
    assert dest.read_bytes() == recorded.response.content, "the file as Eurostat sent it"
    assert result.data.content_type == WADL_MEDIA_TYPES[form]
    assert (result.meta.vintage, result.meta.published_at) == (None, None)
    assert result.meta.published_at_naive is False
    assert result.meta.notes == [
        f"The release is read from an SDMX-CSV or JSON-stat file alone, and this file is {name}, "
        "written as Eurostat sent it: meta.vintage and meta.published_at are None."
    ]
    assert result.meta.request == {
        "flow_ref": "apro_mk_cola",
        "key": MILK_KEY,
        "start_period": "2022",
        "end_period": "2023",
        "compressed": False,
        **settings,
    }


@pytest.mark.parametrize(
    ("key", "provider_ref"),
    [("", "ESTAT"), (MILK_KEY, ""), (MILK_KEY, "."), (MILK_KEY, "..")],
    ids=["no-key", "empty", "dot", "dots"],
)
def test_download_dataset_refuses_a_provider_without_a_key(
    respx_mock: respx.MockRouter, tmp_path: Path, key: str, provider_ref: str
) -> None:
    """``providerRef`` is the path's segment after the key (``data/{flowRef}/{key}/
    {providerRef}``, the WADL), so it takes a key, and a provider that a URL keeps."""
    with pytest.raises(InvalidRequestError, match="providerRef is the path's segment") as refused:
        download_dataset("apro_mk_cola", key, provider_ref=provider_ref, dest=tmp_path / "f")
    assert str(refused.value).endswith(f"no dot segment. {UNSENT}")
    assert not respx_mock.calls, "refused before any request"


@pytest.mark.parametrize(
    ("argument", "value"),
    [
        ("format", "SDMX_2.1_GENERIC"),
        ("format", "CSV"),
        ("detail", "keys"),
        ("return_data", "all"),
        ("lang", "fr"),
        ("label", "code"),
    ],
)
def test_download_dataset_refuses_a_value_outside_its_value_set(
    respx_mock: respx.MockRouter, tmp_path: Path, argument: str, value: str
) -> None:
    """A plain string is taken where it is one of the value set's, as for ``get_data``, and
    any other refused before the request, naming the values."""
    with pytest.raises(InvalidRequestError, match=f"{argument}={value!r} is not one of") as refused:
        download_dataset(
            "apro_mk_cola", MILK_KEY, dest=tmp_path / "f", **{argument: cast(Any, value)}
        )
    assert str(refused.value).endswith(f"'. {UNSENT}")
    assert not respx_mock.calls, "refused before any request"


SETTINGS: list[tuple[str, dict[str, Any], str]] = [
    ("first_1", {"first_n_observations": 1}, "&firstNObservations=1"),
    ("serieskeysonly", {"detail": Detail.SERIESKEYSONLY}, "&detail=serieskeysonly"),
    ("return_all", {"return_data": ReturnData.ALL}, "&returnData=ALL"),
    ("fr", {"lang": Lang.FR}, "&lang=fr"),
    ("label_both", {"label": Label.BOTH}, "&label=both"),
    ("provider_ESTAT", {"provider_ref": "ESTAT"}, ""),
    ("json", {"format": DataFormat.JSON}, ""),
]
"""Each setting of the data query, each recorded alone on apro_mk_cola's slice, sent without
``compressed``: the case, the call's argument and what it adds to the query."""
SAME_SLICE = f"{MILK_SLICE}_provider_ESTAT"
"""The slice recorded with ``providerRef`` ESTAT, the agency of every dataflow, whose file
the other settings are compared with."""


def download_slice(tmp_path: Path, **settings: Any) -> tuple[Path, Any]:
    """apro_mk_cola's slice, Austria in thousand tonnes in 2022 and 2023, downloaded plain
    as SDMX-CSV, or in the form ``settings`` names, with ``settings``: the call that recorded
    each case of ``SETTINGS``."""
    dest = tmp_path / "slice"
    result = download_dataset(
        "apro_mk_cola",
        MILK_KEY,
        start_period="2022",
        end_period="2023",
        dest=dest,
        **({"format": DataFormat.SDMX_CSV} | settings),
    )
    return dest, result


def recorded_rows(case: str, tmp_path: Path) -> list[models.SdmxCsvRow]:
    """The rows of the recorded SDMX-CSV answer ``case``, written to a file as it came. The
    recorded body, handed to the parser straight, is an input of the test, not an answer from
    Eurostat."""
    path = tmp_path / f"{case}.csv"
    path.write_bytes(recorded_data(case).response.content)
    return list(parse_sdmx_csv(path))


@pytest.mark.parametrize(("case", "settings", "added"), SETTINGS, ids=[row[0] for row in SETTINGS])
def test_download_dataset_sends_each_setting_as_recorded(
    replay_fixture: ReplayFixture,
    tmp_path: Path,
    case: str,
    settings: dict[str, Any],
    added: str,
) -> None:
    """Each setting sends the recorded URL, its parameter after the periods in the order
    the data query builds them, ``providerRef`` as the path's segment after the key; the
    file is the answer as Eurostat sent it, and ``meta.request`` holds the setting by its
    value (https://github.com/xippios/sdk-eurostat/issues/39)."""
    name = f"{MILK_SLICE}_{case}"
    route = replay_fixture(DATA_QUERY, name)
    recorded = recorded_data(name)
    dest, result = download_slice(tmp_path, **settings)
    form = settings.get("format", DataFormat.SDMX_CSV).value
    provider = f"/{settings['provider_ref']}" if "provider_ref" in settings else ""
    assert sent_urls(route) == [recorded.request.url]
    assert recorded.request.url == (
        f"{DATA_URL}/apro_mk_cola/{MILK_KEY}{provider}?format={form}"
        f"&startPeriod=2022&endPeriod=2023{added}"
    )
    assert dest.read_bytes() == recorded.response.content, "the file as Eurostat sent it"
    assert result.data.bytes == len(recorded.response.content)
    assert result.meta.endpoint == "dataQuery"
    assert result.meta.request == {
        "flow_ref": "apro_mk_cola",
        "key": MILK_KEY,
        "start_period": "2022",
        "end_period": "2023",
        "format": "SDMX-CSV",
        "compressed": False,
        **{name: getattr(value, "value", value) for name, value in settings.items()},
    }
    assert all(type(value) in {str, int, bool} for value in result.meta.request.values())


def test_download_dataset_first_n_observations_keeps_each_series_first(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``first_n_observations=1`` answers each series of the slice once, with its first
    observation, the row of the same series and period in the file without it."""
    replay_fixture(DATA_QUERY, f"{MILK_SLICE}_first_1")
    dest, _ = download_slice(tmp_path, first_n_observations=1)
    rows = list(parse_sdmx_csv(dest))
    whole = recorded_rows(SAME_SLICE, tmp_path)
    first: dict[tuple[str, ...], models.SdmxCsvRow] = {}
    for row in whole:
        first.setdefault(tuple(row.dimensions.values()), row)
    assert rows == list(first.values())


def test_download_dataset_series_keys_only_writes_the_series_alone(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``detail=serieskeysonly`` writes each series' key without a period, a value or an
    attribute, which ``parse_sdmx_csv`` reads; the release still comes from LAST UPDATE."""
    replay_fixture(DATA_QUERY, f"{MILK_SLICE}_serieskeysonly")
    dest, result = download_slice(tmp_path, detail="serieskeysonly")
    rows = list(parse_sdmx_csv(dest))
    assert all(row.time_period is None and row.obs_value is None for row in rows)
    assert all(row.attributes == {} for row in rows)
    whole = recorded_rows(SAME_SLICE, tmp_path)
    assert [tuple(row.dimensions.items()) for row in rows] == list(
        dict.fromkeys(tuple(row.dimensions.items()) for row in whole)
    )
    assert result.meta.published_at == rows[0].last_update
    assert result.meta.vintage is not None


def test_download_dataset_return_data_all_adds_the_series_without_data(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``return_data="ALL"`` writes the series without data or flag beside those with, each
    of the latter as the file without it has it."""
    replay_fixture(DATA_QUERY, f"{MILK_SLICE}_return_all")
    dest, _ = download_slice(tmp_path, return_data="ALL")
    rows = list(parse_sdmx_csv(dest))
    whole = recorded_rows(SAME_SLICE, tmp_path)
    assert all(row in rows for row in whole)
    added = [row for row in rows if row not in whole]
    assert added, "series without data"
    assert all(not row.obs_value and not row.obs_flag for row in added)


def test_download_dataset_lang_sends_the_upstream_spelling(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``lang`` takes ``Lang``'s values, as ``get_data`` does, and sends the data query's
    spelling, ``en``, ``fr`` or ``de`` (the Open API document); Eurostat names the file in
    that language."""
    replay_fixture(DATA_QUERY, f"{MILK_SLICE}_fr")
    _, result = download_slice(tmp_path, lang="FR")
    assert result.data.filename == "estat_apro_mk_cola_filtered_fr.csv"
    assert result.meta.request["lang"] == "FR"


def test_download_dataset_label_both_writes_what_eurostat_writes(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``label="both"`` writes each dimension's code and name in one cell, joined by a
    colon, under the same header (``docs/upstream/OBSERVED.md``, "A data query with
    `label=both` writes a code and its name in one column"); ``parse_sdmx_csv`` reads each
    cell as written."""
    replay_fixture(DATA_QUERY, f"{MILK_SLICE}_label_both")
    dest, _ = download_slice(tmp_path, label="both")
    rows = list(parse_sdmx_csv(dest))
    whole = recorded_rows(SAME_SLICE, tmp_path)
    assert len(rows) == len(whole)
    for labelled, coded in zip(rows, whole, strict=True):
        assert list(labelled.dimensions) == list(coded.dimensions)
        for dimension, cell in labelled.dimensions.items():
            code, _, name = cell.partition(":")
            assert code == coded.dimensions[dimension]
            assert name, dimension
        assert labelled.attributes == coded.attributes
        assert (labelled.time_period, labelled.obs_value) == (coded.time_period, coded.obs_value)


def test_download_dataset_in_json_stat_reads_its_release_from_updated(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``format="JSON"`` writes the JSON-stat dataset, which ``parse_json_stat`` reads
    whole, and the release is its ``updated``, as printed and with Eurostat's zone. The route
    replays the recorded answer. The same body, handed to ``Cube`` straight for the dataset
    expected, is an input of the test, not an answer from Eurostat."""
    case = f"{MILK_SLICE}_json"
    replay_fixture(DATA_QUERY, case)
    dest, result = download_slice(tmp_path, format="JSON")
    assert result.data.content_type == "application/json"
    assert result.data.filename == "estat_apro_mk_cola_filtered_en.json"
    assert parse_json_stat(dest) == [Cube.model_validate_json(recorded_data(case).response.content)]
    printed = json.loads(recorded_data(case).response.body)["updated"]
    assert result.meta.vintage == printed
    assert result.meta.published_at == datetime.fromisoformat(printed)
    assert result.meta.published_at_naive is False


def test_download_dataset_in_json_stat_refuses_an_updated_it_cannot_read(
    respx_mock: respx.MockRouter, tmp_path: Path
) -> None:
    """NOT RECORDED: the recorded JSON-stat answer with its ``updated`` printed day first in
    memory, served with its recorded headers (conventions §10, kind 4). The file is written
    and stays at ``dest``; the refusal names the file and the member, never the text."""
    recorded = recorded_data(f"{MILK_SLICE}_json")
    document = json.loads(recorded.response.body)
    document["updated"] = "05.11.2026 11:00"
    body = json.dumps(document).encode()
    respx_mock.route(method="GET", host="ec.europa.eu").mock(
        return_value=httpx.Response(200, headers=recorded.response.headers, content=body)
    )
    with pytest.raises(ValidationError) as refused:
        download_slice(tmp_path, format="JSON")
    assert str(refused.value) == "eurostat: slice has an updated that is not an ISO 8601 time"
    assert (tmp_path / "slice").read_bytes() == body, "the file stays at dest"


def test_download_dataset_in_json_stat_asks_for_the_plain_file_by_default(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``compressed`` defaults to ``False``, Eurostat's own default, in either form: a
    JSON-stat download that leaves it out sends the recorded URL, without ``compressed``."""
    case = f"{MILK_SLICE}_json"
    route = replay_fixture(DATA_QUERY, case)
    result = download_dataset(
        "apro_mk_cola",
        MILK_KEY,
        start_period="2022",
        end_period="2023",
        format=DataFormat.JSON,
        dest=tmp_path / "slice",
    )
    assert sent_urls(route) == [recorded_data(case).request.url]
    assert recorded_data(case).request.url.endswith("?format=JSON&startPeriod=2022&endPeriod=2023")
    assert result.meta.request["compressed"] is False


def test_download_dataset_in_json_stat_asks_for_gzip_with_compressed(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``compressed=True`` sends ``compressed=true`` in either form, as the user guide
    documents the parameter for the data query without naming a form (``data-query.md``).
    NOT RECORDED: the recorded plain JSON-stat answer served at the URL with
    ``compressed=true`` added; the test asserts only what was sent (conventions §10,
    kind 3)."""
    case = f"{MILK_SLICE}_json"
    url = f"{recorded_data(case).request.url}&compressed=true"
    route = replay_fixture(DATA_QUERY, case, url=url)
    download_dataset(
        "apro_mk_cola",
        MILK_KEY,
        start_period="2022",
        end_period="2023",
        format=DataFormat.JSON,
        compressed=True,
        dest=tmp_path / "slice",
    )
    assert sent_urls(route) == [url]
    assert url.endswith("?format=JSON&startPeriod=2022&endPeriod=2023&compressed=true")


ASYNCHRONOUS_SDMX = "DS-045409_asynchronous"
TOO_BIG = "DS-045409_too_big_413"


def test_download_dataset_refuses_an_asynchronous_answer(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """Recorded on the Comext base: DS-045409, the whole monthly flow, is answered with the
    envelope that queues it (``asynchronous-api.md``, "Step 1: Initial request"), at HTTP
    200 with ``application/xml``. ``classify`` refuses it from the headers alone, before
    the body reaches a file, and a file at ``dest`` stays as it was; the recording replaces
    the test of the user guide's documented body (conventions §10). It queued one
    extraction on Eurostat's side that nobody fetches
    (https://github.com/xippios/sdk-eurostat/pull/12)."""
    route = replay_fixture(DATA_QUERY, ASYNCHRONOUS_SDMX)
    dest = tmp_path / "trade.csv.gz"
    dest.write_bytes(b"an earlier download")
    with pytest.raises(AsynchronousResponse) as refused:
        download_dataset(
            "DS-045409", "M.....", format=DataFormat.SDMX_CSV, compressed=True, dest=dest
        )
    assert sent_urls(route) == [recorded_data(ASYNCHRONOUS_SDMX).request.url]
    assert str(refused.value) == (
        "Eurostat answered GET /eurostat/api/comext/dissemination/sdmx/2.1/data/DS-045409/"
        f"M..... with application/xml, not SDMX-CSV: {QUEUED}"
    )
    assert dest.read_bytes() == b"an earlier download", "dest untouched"
    assert leftovers(tmp_path) == ["trade.csv.gz"], "no temporary file left"


QUEUED = (
    "a data query the SDMX API will treat asynchronously is answered with an XML envelope "
    "that queues it, and this package does not poll asynchronous answers: the SDMX API "
    "prepares the file meanwhile and answers the same request with it once it is ready, and "
    "it queues a query of any size while a caller is over its fair-use thresholds, so send "
    "the same request again later, or narrow the query with fewer codes per dimension or a "
    "shorter period."
)
"""How the refusal of a queued download goes on after its media type."""


def test_download_dataset_refuses_a_queued_query_saying_to_send_it_again_later(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """Recorded on the Comext base: DS-045409's annual flow of every product from Austria to
    Czechia in hundreds of kilograms, queued with its envelope; the same request sent again
    later was answered with the file (``docs/upstream/OBSERVED.md``, "A queued data query
    sent again later is answered with the file"), so the refusal says to send it again
    later before it says to narrow it (https://github.com/xippios/sdk-eurostat/issues/45).
    ``AsynchronousResponse`` is an ``InvalidRequestError``, as the refusal was."""
    case = "DS-045409_queued"
    route = replay_fixture(DATA_QUERY, case)
    key = "A.AT.CZ..2.QUANTITY_IN_100KG"
    with pytest.raises(AsynchronousResponse) as refused:
        download_dataset(
            "DS-045409",
            key,
            format=DataFormat.SDMX_CSV,
            compressed=True,
            dest=tmp_path / "trade.csv.gz",
        )
    assert sent_urls(route) == [recorded_data(case).request.url]
    assert recorded_data(case).request.url == (
        f"{COMEXT_DATA_URL}/DS-045409/{key}?format=SDMX-CSV&compressed=true"
    )
    assert isinstance(refused.value, InvalidRequestError)
    assert str(refused.value) == (
        f"Eurostat answered GET /eurostat/api/comext/dissemination/sdmx/2.1/data/DS-045409/{key} "
        f"with application/xml, not SDMX-CSV: {QUEUED}"
    )
    assert leftovers(tmp_path) == []


def test_documented_shape_download_dataset_refuses_a_code_the_dataset_lacks(
    respx_mock: respx.MockRouter, tmp_path: Path
) -> None:
    """Documented shape, read verbatim from the snapshot at test time; neither recorded nor
    hand-written: the FAQ's SOAP fault 150 at HTTP 400 for its example data query, whose
    ``GEO`` code ``EU27`` the dataset does not hold (``api-faq.md``, "Case 2: Invalid
    query"), served at that query under ``application/xml`` (conventions §10, kind 1). A
    download reads an error's body for its text, and the refusal is ``InvalidRequestError``
    with the fault, where it was an ``UpstreamError``; ``dest`` stays untouched."""
    faq = (GUIDE.parent / "api-faq.md").read_text(encoding="utf-8")
    fault = re.search(r"```xml\n(.*?)\n```", faq.split("#### Case 2: Invalid query", 1)[1], re.S)
    assert fault is not None
    route = respx_mock.route(
        method="GET",
        host="ec.europa.eu",
        path="/eurostat/api/dissemination/sdmx/2.1/data/ISOC_CI_ID_H/A.H_IPC.PC_HH.TOTAL.EU27",
    ).mock(
        return_value=httpx.Response(
            400, content=fault[1].encode("utf-8"), headers={"content-type": "application/xml"}
        )
    )
    dest = tmp_path / "isoc.csv.gz"
    with pytest.raises(InvalidRequestError) as refused:
        download_dataset("ISOC_CI_ID_H", "A.H_IPC.PC_HH.TOTAL.EU27", dest=dest)
    assert route.called
    assert str(refused.value) == (
        "Eurostat refused the query GET /eurostat/api/dissemination/sdmx/2.1/data/ISOC_CI_ID_H/"
        "A.H_IPC.PC_HH.TOTAL.EU27 with HTTP 400 (fault 150: INVALID_QUERY_DIMENSION_VALUE: "
        "Query is invalid as per its structure's definition. The following values for "
        "dimension are not allowed: GEO=EU27.)."
    )
    assert leftovers(tmp_path) == []


def test_download_dataset_refuses_an_extraction_too_big(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """Recorded on the Comext base: the SOAP fault ``EXTRACTION_TOO_BIG`` at HTTP 413 for
    five reporters and one partner over every product, monthly, for a year; a download
    reads an error's body for the error's text, and it is core's ``QueryTooLarge``
    (conventions §5). The recording replaces the test of the user guide's documented body
    (conventions §10)."""
    route = replay_fixture(DATA_QUERY, TOO_BIG)
    key = "M.AT+DE+FR+IT+NL.US..."
    with pytest.raises(QueryTooLarge) as refused:
        download_dataset(
            "DS-045409",
            key,
            start_period="2023",
            end_period="2023",
            format=DataFormat.SDMX_CSV,
            compressed=True,
            dest=tmp_path / "t.csv.gz",
        )
    assert sent_urls(route) == [recorded_data(TOO_BIG).request.url]
    assert recorded_data(TOO_BIG).request.url == (
        f"{COMEXT_DATA_URL}/DS-045409/{key}?format=SDMX-CSV&startPeriod=2023&endPeriod=2023"
        "&compressed=true"
    ), "the plus signs and dots of the key as sent"
    assert str(refused.value) == (
        f"GET /eurostat/api/comext/dissemination/sdmx/2.1/data/DS-045409/{key} would return "
        "13,344,840 records; upstream serves at most 5,000,000 per call. Eurostat estimates an "
        "extraction in cells and refuses one over its limit: narrow the query with fewer codes "
        "per dimension or a shorter period."
    )
    assert leftovers(tmp_path) == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("flow", "case", "key", "filename"),
    [
        ("apro_mk_cola", MILK_SLICE, MILK_KEY, "estat_apro_mk_cola_filtered_en.csv"),
        ("DS-059358", PRODCOM_SLICE, PRODCOM_KEY, "estat_ds-059358_filtered_en.csv"),
    ],
    ids=["main", "comext"],
)
async def test_data_query_downloads_the_plain_answer(
    replay_fixture: ReplayFixture, tmp_path: Path, flow: str, case: str, key: str, filename: str
) -> None:
    """The wrapper with ``format`` SDMX-CSV and without ``compressed``: the plain recording,
    CSV as Eurostat sends it, on either base."""
    route = replay_fixture(DATA_QUERY, case)
    recorded = recorded_data(case)
    dest = tmp_path / "slice.csv"
    downloaded = await api.sdmx.data_query(
        flow, dest, key=key, start_period="2022", end_period="2023", format="SDMX-CSV"
    )
    assert sent_urls(route) == [recorded.request.url]
    assert dest.read_bytes() == recorded.response.content
    assert downloaded.filename == filename
    assert [row.time_period for row in parse_sdmx_csv(dest)][:2] == ["2022", "2023"]


@pytest.mark.anyio
async def test_code_list_query_answers_the_parsed_codelist(replay_fixture: ReplayFixture) -> None:
    """``api.sdmx.code_list_query`` answers core's ``Answer`` of the parsed codelist, and
    ``base_url`` sends it to the Comext base."""
    case = "CXT_FREQ"
    route = replay_fixture(CODE_LIST_QUERY, case)
    answer = await api.sdmx.code_list_query(
        "ESTAT", "CXT_FREQ", lang="en", base_url=COMEXT_BASE_URL
    )
    assert sent_urls(route) == [recorded_codelist(case)[0]]
    assert isinstance(answer, Answer)
    assert isinstance(answer.payload, models.Codelist)
    assert answer.payload.last_updated is None


@pytest.mark.anyio
async def test_code_list_query_refuses_a_codelist_the_base_does_not_serve(
    replay_fixture: ReplayFixture,
) -> None:
    """The main base does not serve CXT_FREQ, which the Comext base does
    (``docs/upstream/OBSERVED.md``, "The main base does not serve the Comext base's
    CXT_FREQ")."""
    case = "CXT_FREQ_main_base"
    route = replay_fixture(CODE_LIST_QUERY, case)
    with pytest.raises(NotFoundError, match=r"CXT_FREQ \(CODE_LIST:ESTAT,\*\) is not available"):
        await api.sdmx.code_list_query("ESTAT", "CXT_FREQ", lang="en")
    assert sent_urls(route) == [recorded_codelist(case)[0]]


DATAFLOW_QUERY = "dataflow_query"


@pytest.mark.anyio
async def test_dataflow_query_json_answers_the_comext_base_s_list_of_dataflows(
    replay_fixture: ReplayFixture,
) -> None:
    """``api.sdmx.dataflow_query_json`` sends ``dataflowQuery`` with ``format=JSON``: on the
    Comext base for ``resourceID`` ``all``, the list of its eleven datasets, each a dataflow
    with its id, label and annotations as Eurostat sends them."""
    case = "comext_all"
    route = replay_fixture(DATAFLOW_QUERY, case)
    recorded = load_fixture(FIXTURES / DATAFLOW_QUERY / f"{case}.json")
    answer = await api.sdmx.dataflow_query_json("ESTAT", "all", base_url=COMEXT_BASE_URL)
    assert sent_urls(route) == [recorded.request.url]
    assert recorded.request.url == f"{COMEXT_BASE_URL}/sdmx/2.1/dataflow/ESTAT/all?format=JSON"
    assert isinstance(answer, Answer)
    collection = answer.payload
    assert isinstance(collection, models.DataflowCollection)
    body = json.loads(recorded.response.body)
    assert collection.updated == body["updated"]
    assert [flow.extension.id for flow in collection.link.item] == [
        item["extension"]["id"] for item in body["link"]["item"]
    ]
    assert "DS-045409" in {flow.extension.id for flow in collection.link.item}
    assert collection.link.item[0].dump_upstream()["label"] == body["link"]["item"][0]["label"]


@pytest.mark.anyio
async def test_dataflow_query_json_sends_a_ds_code_to_the_comext_base(
    respx_mock: respx.MockRouter,
) -> None:
    """Without ``base_url`` a DS- code goes to the Comext base, every other to the main one,
    by ``_client.url_for``; ``version`` and ``lang`` are sent as given. NOT RECORDED: the
    recorded collection served at other paths, where the test asserts only what was sent
    (conventions §10, kind 3)."""
    body = load_fixture(FIXTURES / DATAFLOW_QUERY / "comext_all.json").response.body
    comext = respx_mock.get(f"{COMEXT_BASE_URL}/sdmx/2.1/dataflow/ESTAT/DS-045409/1.0").mock(
        return_value=httpx.Response(200, content=body.encode())
    )
    main = respx_mock.get(f"{BASE_URL}/sdmx/2.1/dataflow/ESTAT/APRO_MK_COLA").mock(
        return_value=httpx.Response(200, content=body.encode())
    )
    await api.sdmx.dataflow_query_json("ESTAT", "DS-045409", version="1.0")
    await api.sdmx.dataflow_query_json("ESTAT", "APRO_MK_COLA", lang="de")
    assert sent_urls(comext) == [
        f"{COMEXT_BASE_URL}/sdmx/2.1/dataflow/ESTAT/DS-045409/1.0?format=JSON"
    ]
    assert sent_urls(main) == [
        f"{BASE_URL}/sdmx/2.1/dataflow/ESTAT/APRO_MK_COLA?format=JSON&lang=de"
    ]


TASKS = [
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
"""The four tasks that the boundary of a source package left this one, the two of a
dataset's structure (https://github.com/xippios/sdk-eurostat/issues/105), the list of
the Comext base's dataflows, the folders of the table of contents
(https://github.com/xippios/sdk-eurostat/issues/154) and the two of the navigation tree
(https://github.com/xippios/sdk-eurostat/issues/168)."""

TOOLS = {
    "eurostat_get_data",
    "eurostat_get_dataset_structure",
    "eurostat_list_categories",
    "eurostat_list_categorisations",
    "eurostat_list_codes",
    "eurostat_list_dataflows",
    "eurostat_list_dataset_codes",
    "eurostat_list_datasets",
    "eurostat_list_folders",
}
"""The tools of the nine tasks that are not bulk tasks."""


@pytest.mark.anyio
async def test_the_package_serves_ten_tasks_and_nine_tools() -> None:
    """The slices (``get_series``, ``get_latest_period``, ``get_cross_section``), the
    production and trade tasks (``get_sold_production``, ``get_total_production``,
    ``get_trade``, ``get_trade_hs``, ``download_trade``) and the lists cut from one codelist
    (``list_cn8``, ``list_hs``, ``list_products``) left with their caps and ``models.Freq``,
    each a task that fixes filters over one upstream operation (sdk-core ADR-0060, decision
    8). The package re-exports exactly the tasks, and the MCP server lists their tools."""
    assert sorted(tasks.__all__) == TASKS
    assert sorted(set(xippios.eurostat.__all__) - {"__version__"}) == TASKS
    assert set(tasks.MCP_CAPS) == {
        "list_categories",
        "list_categorisations",
        "list_codes",
        "list_dataflows",
        "list_dataset_codes",
        "list_datasets",
        "list_folders",
    }
    assert {tool.name for tool in await server.list_tools()} == TOOLS
    assert "eurostat_list_dataflows" in tasks.MCP_INSTRUCTIONS
    assert "eurostat_list_folders" in tasks.MCP_INSTRUCTIONS
    assert "Freq" not in models.__all__
    assert not hasattr(models, "Freq")


ARGUMENTS: dict[str, tuple[list[str], list[str]]] = {
    "get_data": (
        ["dataset_code"],
        [
            "filters",
            "lang",
            "since_time_period",
            "until_time_period",
            "last_time_period",
            "geo_level",
        ],
    ),
    "download_dataset": (
        ["flow_ref", "key"],
        [
            "provider_ref",
            "start_period",
            "end_period",
            "first_n_observations",
            "last_n_observations",
            "detail",
            "return_data",
            "lang",
            "label",
            "format",
            "compressed",
            "dest",
        ],
    ),
    "list_codes": (["codelist"], ["search", "lang", "version"]),
    "list_datasets": ([], ["search"]),
    "list_dataflows": ([], ["search"]),
    "list_folders": ([], ["search"]),
    "get_dataset_structure": (["dataset_code"], ["lang"]),
    "list_categories": ([], ["search"]),
    "list_categorisations": ([], ["search"]),
    "list_dataset_codes": (["dataset_code"], ["dimension", "search", "lang"]),
}
"""Each task's arguments by position, in the order of upstream's path, then those by name."""


@pytest.mark.parametrize("name", TASKS)
def test_a_task_takes_upstreams_names_the_record_first_and_the_filters_by_name(name: str) -> None:
    """An argument that upstream takes keeps the name of the parameter the task sends:
    ``getData``'s ``datasetCode``, ``dataQuery``'s ``flowRef``, ``startPeriod`` and
    ``endPeriod``, snake-cased, and ``list_codes`` keeps ``codelist``, the name under which
    it looks up its packaged lists (sdk-core ADR-0061, decision 4; the maintainer's decision
    of 2026-11-27 on https://github.com/xippios/sdk-eurostat/issues/82). The arguments that
    identify a record stand first, by position, in the order of upstream's path, and every
    optional filter and every argument of the package's own is keyword-only (decision 5;
    https://github.com/xippios/sdk-usda-esr/issues/60, part 1). A task and its async twin
    take the same."""
    positional, named = ARGUMENTS[name]
    for fn in (getattr(tasks, name), getattr(tasks, f"{name}_async")):
        parameters = list(inspect.signature(fn).parameters.values())
        assert [
            p.name for p in parameters if p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        ] == (positional)
        assert [p.name for p in parameters if p.kind is inspect.Parameter.KEYWORD_ONLY] == named
        assert len(parameters) == len(positional) + len(named), "no other kind of argument"


def test_get_data_refuses_filters_by_position(respx_mock: respx.MockRouter) -> None:
    """A call of 0.3.0 that passes ``filters`` second, by position, fails before anything is
    sent: ``filters`` is an optional filter, so it is keyword-only (sdk-core ADR-0061,
    decision 5)."""
    with pytest.raises(TypeError, match="positional argument"):
        cast(Any, tasks.get_data)("apro_mk_cola", {"geo": "AT"})
    with pytest.raises(TypeError, match="positional argument"):
        cast(Any, tasks.list_codes)("geo", "austria")
    assert not respx_mock.calls


@pytest.mark.anyio
async def test_get_data_tool_takes_dataset_code() -> None:
    """Over MCP a tool takes its arguments by name, so its schema carries the new name and
    no other: ``dataset_code``, required, and ``dataset`` no longer (sdk-core ADR-0061,
    decision 5: "Over MCP and HTTP nothing changes" but the names)."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    schema = tools["eurostat_get_data"].input_schema
    assert schema["required"] == ["dataset_code"]
    assert list(schema["properties"])[:2] == ["dataset_code", "filters"]
    assert "dataset" not in schema["properties"]
    text = await mcp_call_text(server, "eurostat_get_data", {"dataset": "apro_mk_cola"})
    assert text.startswith("error: ")
    assert "dataset_code" in text


BULK = ["download_dataset"]


def test_bulk_tasks_are_no_tool_and_no_route() -> None:
    """Bulk tasks: ``BULK_TASKS`` names them, so core's adapters skip them (sdk-core ADR-0040
    decision 4); the family check (``tests/test_family.py``) serves ``tasks.__all__``
    minus them."""
    assert set(BULK) <= set(tasks.__all__)
    assert set(BULK) == set(tasks.BULK_TASKS)
    paths = {route.path for route in router.routes if isinstance(route, APIRoute)}
    assert "/eurostat/get_data" in paths
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        for name in BULK:
            assert f"/eurostat/{name}" not in paths
            assert http.post(f"/eurostat/{name}", json={}).status_code == 404
            assert http.get(f"/eurostat/{name}").status_code == 404


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("name", "arguments"),
    [("download_dataset", {"flow_ref": "apro_mk_cola"})],
)
async def test_bulk_tasks_are_no_mcp_tool(
    respx_mock: respx.MockRouter, name: str, arguments: dict[str, Any]
) -> None:
    names = {tool.name for tool in await server.list_tools()}
    assert f"eurostat_{name}" not in names
    assert "eurostat_get_data" in names
    with pytest.raises(AssertionError, match=f"Unknown tool: eurostat_{name}"):
        await mcp_call(server, f"eurostat_{name}", arguments)
    assert not respx_mock.calls


@pytest.mark.anyio
async def test_get_data_wrapper_answers_the_cube_with_its_printed_update(
    replay_fixture: ReplayFixture,
) -> None:
    """``api.statistics.get_data`` answers core's ``Answer``: the cube with its ``updated`` as
    Eurostat printed it, which ``meta.vintage`` holds, and when it was retrieved."""
    case = "apro_mk_cola_AT_2022_2023"
    replay_fixture(GET_DATA, case)
    answer = await api.statistics.get_data(
        "apro_mk_cola", lang=Lang.EN, filters={"geo": "AT", "time": ["2022", "2023"]}
    )
    assert isinstance(answer, Answer)
    assert isinstance(answer.payload, api.statistics.PrintedCube)
    assert isinstance(answer.payload.cube, Cube)
    assert answer.payload.updated == recorded_updated(case)
    assert answer.retrieved_at.tzinfo is not None


def test_the_api_keeps_no_pair_of_its_own() -> None:
    """Core's ``Answer`` takes the place of the wrappers' own pairs (conventions §15)."""
    assert not hasattr(api.statistics, "DataAnswer")
    assert not hasattr(api.sdmx, "CodelistAnswer")


def test_the_server_takes_its_instructions_from_the_tasks_module() -> None:
    """The rendered ``mcp.py`` holds no line of the package: core builds the server from
    ``tasks.py``, its ``MCP_INSTRUCTIONS`` among what it declares (sdk-core ADR-0063,
    decision 7)."""
    assert server.instructions == tasks.MCP_INSTRUCTIONS
    assert tasks.MCP_INSTRUCTIONS.startswith("Eurostat dissemination API via xippios.")


def test_the_package_holds_no_empty_stub() -> None:
    """``enums.py`` held the scaffold's ``__all__ = []`` and no enum, since every packaged
    list is a table, and leaves (https://github.com/xippios/sdk-template/issues/300)."""
    assert importlib.util.find_spec("xippios.eurostat.enums") is None
