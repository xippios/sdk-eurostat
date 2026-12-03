"""``classify`` against the recorded refusals and the documented ones, on both bases.

Recorded on the main base: under ``tests/fixtures/get_data/`` an unknown dataset, an unknown
dimension and ``geo`` with ``geoLevel``, all with ``error`` as an array, the empty cube
of an unknown code, and the page of Eurostat's network at HTTP 400 for a URL of 2,504 ``geo``
codes; under ``tests/fixtures/data_query/`` two SDMX-CSV answers, plain and
``compressed=true``. Recorded on the Comext base, mirroring them: under ``get_data/`` the
Prodcom cube ``DS-059358``, an unknown ``DS-`` dataset (HTTP 404, the same ``error``
array), a filter on a dimension ``DS-059358`` lacks, which the Comext base refuses as too
large when the query is over the limit (HTTP 413, an ``error`` array with id 413,
``EXTRACTION_TOO_BIG``) and with the main base's fault 150 at HTTP 400 when it is not, the
Statistics API's asynchronous answer (HTTP 413, an ``error`` array with id 413 labelled
``ASYNCHRONOUS_RESPONSE``, DS-059341's answer to a CN8 code the dataset does not serve)
and the empty cube of an unknown reporter; under ``data_query/`` two SDMX-CSV answers of
``DS-059358``, two envelopes that queue an asynchronous answer (``DS-045409``, the whole
monthly flow and an annual flow of every product between two countries: HTTP 200,
``application/xml``, status ``SUBMITTED``) and the SOAP fault ``EXTRACTION_TOO_BIG`` at
HTTP 413 (``DS-045409``, five reporters and one partner for a year). Each recording's
``recorded_at`` gives its day, and what it shows of Eurostat stands in
``docs/upstream/OBSERVED.md`` with its probe: "The Comext base judges a query's size before
its dimensions", "The asynchronous answer comes as an `error` array", "A URL too long is
answered with a page of Eurostat's network", "A data query to be queued answers HTTP 200
with its envelope" and "A queued data query sent again later is answered with the file".
The two SDMX answers replace the tests that served the user guide's documented bodies
(conventions §10). Not recorded, two kinds of tests serve answers the service was not seen
to send:

- ``test_documented_shape_*`` read a documented body verbatim from the snapshot's user
  guide at test time, so it is neither recorded nor hand-written: the Statistics API's
  asynchronous ``warning`` and the single-object ``error`` the guide shows for ``geo``
  with ``geoLevel`` (``api-statistics.md``), and the SDMX API's SOAP fault 150 at HTTP 400
  for a data query's code that the dataset does not hold (``api-faq.md``). Eurostat answers
  the first two in another shape, the ``error`` arrays above, and each documented shape
  keeps its test (conventions §10; ``docs/upstream/OBSERVED.md``, "The asynchronous answer
  comes as an `error` array" and "The refusal of `geo` with `geoLevel` comes as an array").
- ``test_fault_table_*`` compose a body from a row of the fault table
  (``api-statistics.md``), read at test time, in the recorded ``error`` array form or in the
  documented SOAP form: the guide documents the fault codes, not their bodies (faults 100,
  140 and 150 at HTTP 400).
"""

import json
import re
from pathlib import Path

import httpx
import pytest
from xippios.core import (
    InvalidRequestError,
    NotFoundError,
    QueryTooLarge,
    error_from_response,
)
from xippios.core.client import MemoryCache
from xippios.core.testing import load_fixture, response_from_fixture

from xippios.eurostat import _client, params
from xippios.eurostat._client import (
    BASE_URL,
    COMEXT_BASE_URL,
    DATA_MEDIA_TYPES,
    ENV_VARS,
    RATE_LIMIT,
    READ_TIMEOUT,
    SDMX_DATA_PATHS,
    classify,
    codelist_bases,
    config,
    url_for,
)
from xippios.eurostat.errors import AsynchronousResponse

FIXTURES = Path(__file__).parent / "fixtures" / "get_data"
SDMX_FIXTURES = Path(__file__).parent / "fixtures" / "data_query"
USER_GUIDE = Path(__file__).parents[1] / "docs" / "upstream" / "user-guide"
GUIDE = USER_GUIDE / "api-detailed-guidelines"
DATA_URL = f"{BASE_URL}/statistics/1.0/data/apro_mk_cola?format=JSON&lang=EN"
WHERE = "GET /eurostat/api/dissemination/statistics/1.0/data/apro_mk_cola"
SDMX_URL = f"{BASE_URL}/sdmx/2.1/data/ef_m_farmleg?format=SDMX-CSV&compressed=true"
COMEXT_WHERE = "GET /eurostat/api/comext/dissemination"


def recorded(case: str) -> httpx.Response:
    return response_from_fixture(load_fixture(FIXTURES / f"{case}.json"))


def recorded_sdmx(case: str) -> httpx.Response:
    return response_from_fixture(load_fixture(SDMX_FIXTURES / f"{case}.json"))


def downloaded(case: str, content_type: str | None = None) -> httpx.Response:
    """The recorded SDMX exchange as a download hands it to ``classify``: its status and
    headers, the body unread (sdk-core ADR-0040, decision 1). ``content_type`` replaces
    the recorded ``Content-Type`` in memory, ``""`` removes it."""
    fixture = load_fixture(SDMX_FIXTURES / f"{case}.json")
    headers = [
        (name, value)
        for name, value in fixture.response.headers
        if content_type is None or name.lower() != "content-type"
    ]
    if content_type:
        headers.append(("content-type", content_type))
    return httpx.Response(
        fixture.response.status,
        headers=headers,
        stream=httpx.ByteStream(fixture.response.content),
        request=httpx.Request("GET", fixture.request.url),
    )


def documented_line(page: str, start: str) -> str:
    """The line of the snapshot's ``page`` that starts with ``start``, backticks removed."""
    for line in (GUIDE / page).read_text(encoding="utf-8").splitlines():
        text = line.strip().strip("`")
        if text.startswith(start):
            return text
    raise AssertionError(f"{page} has no line starting {start!r}")


def documented_fault_row(code: int, status: int) -> tuple[str, str]:
    """The fault table row of ``api-statistics.md`` for ``code`` at ``status``: its name and
    description, e.g. ``("No results found", "The result from the query is empty.")``."""
    text = (GUIDE / "api-statistics.md").read_text(encoding="utf-8")
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if (
            len(cells) == 3
            and cells[0].startswith(f"{code} ")
            and cells[1].startswith(f"{status} ")
        ):
            return cells[0].removeprefix(f"{code} "), cells[2]
    raise AssertionError(f"api-statistics.md has no fault table row {code} at HTTP {status}")


ASYNCHRONOUS = documented_line("api-statistics.md", '{"warning"')
GEO_AND_GEO_LEVEL = documented_line("api-statistics.md", '{"error"')


def documented_invalid_query() -> tuple[str, str]:
    """The FAQ's "Case 2: Invalid query" (``api-faq.md``): its example data query's URL and
    the SOAP fault it shows for it, verbatim, the block between the fences."""
    case = (
        (USER_GUIDE / "api-faq.md")
        .read_text(encoding="utf-8")
        .split("#### Case 2: Invalid query", 1)[1]
    )
    url = re.search(r"<(https://\S+/sdmx/2\.1/data/\S+)>", case)
    fault = re.search(r"```xml\n(.*?)\n```", case, re.DOTALL)
    assert url is not None
    assert fault is not None
    return url[1], fault[1]


def answer(
    status: int, body: str, content_type: str = "application/json", url: str = DATA_URL
) -> httpx.Response:
    """NOT RECORDED: an answer with a body the snapshot documents, at ``status``."""
    return httpx.Response(
        status,
        content=body.encode("utf-8"),
        headers={"content-type": content_type},
        request=httpx.Request("GET", url),
    )


def unread(status: int, body: str, content_type: str, url: str = SDMX_URL) -> httpx.Response:
    """NOT RECORDED: an answer whose body is not read, as a download hands it to
    ``classify``: its status and headers only (sdk-core ADR-0040, decision 1)."""
    return httpx.Response(
        status,
        headers={"content-type": content_type},
        stream=httpx.ByteStream(body.encode("utf-8")),
        request=httpx.Request("GET", url),
    )


def assert_host_and_query_free(error: Exception) -> None:
    text = str(error)
    assert "ec.europa.eu" not in text
    assert "format=JSON" not in text


def test_config() -> None:
    assert config.classify is classify
    assert isinstance(config.cache, MemoryCache), "core's backend, its default lifetime"
    assert config.cache_max_bytes == 16 * 1024 * 1024, (
        "twice core's bound, for the largest codelist in French (sdk-core ADR-0040 decision 3)"
    )
    assert RATE_LIMIT.per_minute == 30
    assert RATE_LIMIT.capacity == 1


def test_the_read_timeout_is_twice_the_minute_the_guide_names() -> None:
    """The user guide says that a large cube "can take up to one minute" (``api.md``), the
    family's read timeout, so the client waits twice that for the next bytes of an answer
    (sdk-core ``ClientConfig.read_timeout``; https://github.com/xippios/sdk-eurostat/issues/48)."""
    guide = (USER_GUIDE / "api-getting-started" / "api.md").read_text(encoding="utf-8")
    assert "this can take up to one minute" in guide
    assert READ_TIMEOUT == 120.0
    assert config.read_timeout == READ_TIMEOUT


def test_env_vars_name_no_variable() -> None:
    """The variables a host reads from the package contract: none, as the API is open."""
    assert ENV_VARS == ()


def test_the_client_declares_no_key_variable() -> None:
    """A source without a key declares no key's variable: ``ENV_VARS`` names what a host
    sets (https://github.com/xippios/sdk-template/issues/300)."""
    assert not hasattr(_client, "API_KEY_ENV")
    assert "API_KEY_ENV" not in _client.__all__


def test_url_for_requests_a_ds_code_on_the_comext_base() -> None:
    """Upstream's rule (prefixed-datasets.md): a "DS- prefixed dataset code" is served on
    the Comext base, as an absolute URL the client sends as it is; every other code keeps
    the path, which the client joins onto the main base as before."""
    assert BASE_URL == "https://ec.europa.eu/eurostat/api/dissemination"
    assert COMEXT_BASE_URL == "https://ec.europa.eu/eurostat/api/comext/dissemination"
    prodcom = "/statistics/1.0/data/DS-059358"
    assert url_for("DS-059358", prodcom) == (
        "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-059358"
    )
    trade = "/sdmx/2.1/data/DS-045409/M.AT.US.1201.1.?format=SDMX-CSV&compressed=true"
    assert url_for("DS-045409", trade) == f"{COMEXT_BASE_URL}{trade}"
    milk = "/statistics/1.0/data/apro_mk_cola"
    assert url_for("apro_mk_cola", milk) == milk, "the main base's path, unchanged"
    assert url_for("ds-059358", "/statistics/1.0/data/ds-059358") == (
        "/statistics/1.0/data/ds-059358"
    ), "the prefix as upstream writes it; the code is never folded"


@pytest.mark.parametrize("resource_id", params.CODELISTS)
def test_codelist_bases_asks_a_packaged_codelist_on_its_own_base_first(resource_id: str) -> None:
    """The rule agrees with the base that each packaged codelist was fetched on, and names
    both, so a codelist that the first lacks is asked on the other."""
    bases = codelist_bases(resource_id)
    assert bases[0] == params.CODELISTS[resource_id].base_url
    assert set(bases) == {BASE_URL, COMEXT_BASE_URL}


def test_sdmx_data_paths_are_both_bases() -> None:
    assert SDMX_DATA_PATHS == (
        "/eurostat/api/dissemination/sdmx/2.1/data/",
        "/eurostat/api/comext/dissemination/sdmx/2.1/data/",
    )


def test_unknown_dataset_is_not_found() -> None:
    error = classify(recorded("unknown_dataset"))
    assert isinstance(error, NotFoundError)
    assert str(error) == (
        "Eurostat answered GET /eurostat/api/dissemination/statistics/1.0/data/"
        "no_such_dataset with HTTP 404 (fault 100: ERR_NOT_FOUND_4: NO_SUCH_DATASET "
        "(DATA_FLOW:ALL,1.0) is not available for dissemination.)."
    )
    assert error.source == "eurostat"


def test_unknown_dimension_is_refused() -> None:
    error = classify(recorded("unknown_dimension"))
    assert isinstance(error, InvalidRequestError)
    assert str(error) == (
        f"Eurostat refused the query {WHERE} with HTTP 400 (fault 150: "
        "INVALID_QUERY_DIMENSION: Query is invalid as per its structure's definition. "
        'Dimension "NOSUCHDIM" is not defined).'
    )
    assert_host_and_query_free(error)


def test_geo_with_geo_level_is_refused_as_recorded() -> None:
    error = classify(recorded("geo_with_geo_level"))
    assert isinstance(error, InvalidRequestError)
    assert "fault 400: 'geo' parameter and 'geoLevel' parameter cannot be set" in str(error)


def test_documented_shape_geo_with_geo_level_object_is_refused() -> None:
    """Documented shape, read verbatim from the snapshot at test time; neither recorded nor
    hand-written: one ``error`` object, its status as text, no id (conventions §10, kind 1)."""
    assert GEO_AND_GEO_LEVEL.startswith('{"error":{"status":"400","label":')
    error = classify(answer(400, GEO_AND_GEO_LEVEL))
    assert isinstance(error, InvalidRequestError)
    assert str(error) == (
        f"Eurostat refused the query {WHERE} with HTTP 400 ('geo' parameter and "
        "'geoLevel' parameter cannot be set at the same time. Please choose one or the "
        "other.)."
    )


def test_fault_table_no_results_at_400_is_not_found() -> None:
    """NOT RECORDED: composed from the fault table's row in the recorded array form, "100
    No results found | 400 Bad request | The result from the query is empty.", its name
    and description as the label. Upstream signals absence: ``NotFoundError``
    (conventions §10, kind 2)."""
    name, description = documented_fault_row(100, 400)
    assert (name, description) == ("No results found", "The result from the query is empty.")
    body = json.dumps({"error": [{"status": 400, "id": 100, "label": f"{name}: {description}"}]})
    error = classify(answer(400, body))
    assert isinstance(error, NotFoundError)
    assert str(error) == (
        f"Eurostat answered {WHERE} with HTTP 400 (fault 100: No results found: The result "
        "from the query is empty.)."
    )


@pytest.mark.parametrize(("code", "status"), [(140, 400), (150, 400)])
def test_fault_table_syntax_and_semantic_errors_are_refused(code: int, status: int) -> None:
    """NOT RECORDED: composed from the fault table's row in the recorded array form; the
    140 and 150 rows at HTTP 400 stay refusals (conventions §10, kind 2)."""
    name, description = documented_fault_row(code, status)
    body = json.dumps(
        {"error": [{"status": status, "id": code, "label": f"{name}: {description}"}]}
    )
    assert isinstance(classify(answer(status, body)), InvalidRequestError)


def test_documented_shape_a_soap_fault_at_400_is_refused() -> None:
    """Documented shape, read verbatim from the snapshot at test time; neither recorded nor
    hand-written: the SOAP fault 150 at HTTP 400 that the FAQ shows for its example data
    query, whose ``GEO`` code the dataset does not hold (``api-faq.md``, "Case 2: Invalid
    query"), served at that query's URL under ``application/xml``, the media type of the
    recorded SOAP fault of an unknown dataflow (conventions §10, kind 1). The caller has to
    change the query: ``InvalidRequestError`` with the fault, where core's status mapping
    gave an ``UpstreamError``."""
    url, fault = documented_invalid_query()
    assert fault.startswith('<S:Fault xmlns:S="http://schemas.xmlsoap.org/soap/envelope/">')
    error = classify(answer(400, fault, "application/xml", url))
    assert isinstance(error, InvalidRequestError)
    assert str(error) == (
        "Eurostat refused the query GET /eurostat/api/dissemination/sdmx/2.1/data/ISOC_CI_ID_H/"
        "A.H_IPC.PC_HH.TOTAL.EU27 with HTTP 400 (fault 150: INVALID_QUERY_DIMENSION_VALUE: "
        "Query is invalid as per its structure's definition. The following values for "
        "dimension are not allowed: GEO=EU27.)."
    )
    assert_host_and_query_free(error)


@pytest.mark.parametrize(
    ("code", "refusal"),
    [(100, NotFoundError), (140, InvalidRequestError), (150, InvalidRequestError)],
)
def test_fault_table_in_the_soap_form_at_400(code: int, refusal: type[Exception]) -> None:
    """NOT RECORDED: composed from the fault table's row at HTTP 400 in the SOAP form that
    the FAQ documents for the SDMX API, its ``faultcode`` the row's code and its
    ``faultstring`` the row's name and description (conventions §10, kind 2). A SOAP fault
    reads as an ``error`` member does: "No results found" is absence, ``NotFoundError``, and
    the syntax and semantic errors are refusals."""
    name, description = documented_fault_row(code, 400)
    url, fault = documented_invalid_query()
    body = re.sub(r"<faultcode>\d+</faultcode>", f"<faultcode>{code}</faultcode>", fault)
    body = re.sub(
        r"<faultstring>.*?</faultstring>",
        f"<faultstring>{name}: {description}</faultstring>",
        body,
        flags=re.DOTALL,
    )
    error = classify(answer(400, body, "application/xml", url))
    assert type(error) is refusal
    assert f"with HTTP 400 (fault {code}: {name}: {description})." in str(error)


def test_a_page_at_400_is_refused_with_the_length_of_the_url() -> None:
    """Recorded on the main base: demo_r_gind3 with 2,504 ``geo`` codes, a URL of 25,170
    characters, answered with HTTP 400 and a page of Eurostat's network under ``text/html``,
    no fault of its API (``docs/upstream/OBSERVED.md``, "A URL too long is answered with a
    page of Eurostat's network"). ``InvalidRequestError`` names the length of the URL sent,
    and neither its host nor its query, where core's status mapping gave an
    ``UpstreamError``."""
    response = recorded("demo_r_gind3_2504_geo")
    assert response.status_code == 400
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert len(str(response.request.url)) == 25_170
    error = classify(response)
    assert isinstance(error, InvalidRequestError)
    assert str(error) == (
        "Eurostat answered GET /eurostat/api/dissemination/statistics/1.0/data/demo_r_gind3 "
        "with HTTP 400 and a page that is no answer of its API (text/html): the URL sent was "
        "25,170 characters long, and Eurostat's network refuses a URL over a length that its "
        "user guide does not state: send fewer codes in one request, or leave a dimension "
        "unfiltered and keep the codes wanted from the answer."
    )
    assert_host_and_query_free(error)


def test_a_page_at_400_names_the_length_of_the_url_on_any_path() -> None:
    """NOT RECORDED as such: the recorded page served in memory at a data query's URL of the
    Comext base, behind Eurostat's one network (conventions §10, kind 3); the length is that
    of the URL sent there."""
    page = recorded("demo_r_gind3_2504_geo")
    url = f"{COMEXT_BASE_URL}/sdmx/2.1/data/DS-045409/A.AT.CZ..2.QUANTITY_IN_100KG"
    moved = httpx.Response(
        page.status_code,
        headers=page.headers,
        content=page.content,
        request=httpx.Request("GET", url),
    )
    error = classify(moved)
    assert isinstance(error, InvalidRequestError)
    assert f"the URL sent was {len(url)} characters long" in str(error)


@pytest.mark.parametrize("body", ["", "<html><title>Bad Request</title></html>"])
def test_a_page_at_400_that_is_not_the_network_s_refusal_falls_through_to_core(body: str) -> None:
    """NOT RECORDED: an HTML page at HTTP 400 that does not name ``invalid_request``, a body
    of no shape upstream sends (conventions §10, kind 5): it says nothing of the URL, so it
    stays core's."""
    assert classify(answer(400, body, "text/html; charset=utf-8")) is None


def test_the_comext_base_refuses_a_small_query_s_unknown_dimension_with_fault_150() -> None:
    """Recorded on the Comext base: ``geo=AT`` on DS-059358 beside ``reporter=AT`` and
    ``product=10411200``, a slice under Eurostat's limit, answered as the main base answers
    a dimension the dataset lacks, HTTP 400 and fault 150 naming it
    (``docs/upstream/OBSERVED.md``, "The Comext base judges a query's size before its
    dimensions"): Eurostat does not ignore the filter."""
    error = classify(recorded("DS-059358_AT_10411200_geo"))
    assert isinstance(error, InvalidRequestError)
    assert not isinstance(error, QueryTooLarge)
    assert str(error) == (
        f"Eurostat refused the query {COMEXT_WHERE}/statistics/1.0/data/DS-059358 with HTTP 400 "
        "(fault 150: INVALID_QUERY_DIMENSION: Query is invalid as per its structure's "
        'definition. Dimension "GEO" is not defined).'
    )
    assert_host_and_query_free(error)


@pytest.mark.parametrize("status", [200, 413])
def test_documented_shape_asynchronous_answer_is_refused(status: int) -> None:
    """Documented shape, read verbatim from the snapshot at test time; neither recorded nor
    hand-written: Eurostat answers the Statistics API's asynchronous answer as an ``error``
    array (the test after this one; ``docs/upstream/OBSERVED.md``, "The asynchronous answer
    comes as an `error` array"), and this test stays for the documented ``warning``
    (conventions §10, kind 1). The guide names no HTTP status for it: both are read."""
    assert ASYNCHRONOUS.startswith('{"warning":{"status":413, "label":"ASYNCHRONOUS_RESPONSE.')
    error = classify(answer(status, ASYNCHRONOUS))
    assert isinstance(error, AsynchronousResponse)
    assert isinstance(error, InvalidRequestError)
    text = str(error)
    assert text.startswith(f"Eurostat will answer {WHERE} asynchronously (ASYNCHRONOUS_RESPONSE.")
    assert "this package does not poll asynchronous answers" in text
    assert text.endswith(
        "this package does not poll asynchronous answers: the Statistics API prepares the "
        "answer meanwhile and does not say when it is ready: send the same request again "
        "later, or narrow the query with fewer codes per dimension or a shorter period."
    )
    assert "since_time_period" not in text, "classify serves every task: no task's names"
    assert_host_and_query_free(error)


ASYNCHRONOUS_RECORDED = "DS-059341_AT_DE_15071090_cn8_on_hs_flow"
ASYNCHRONOUS_REFUSAL = (
    f"Eurostat will answer {COMEXT_WHERE}/statistics/1.0/data/DS-059341 asynchronously "
    "(ASYNCHRONOUS_RESPONSE. Your request will be treated asynchronously. Please try again "
    "later.), and this package does not poll asynchronous answers: the Statistics API "
    "prepares the answer meanwhile and does not say when it is ready: send the same request "
    "again later, or narrow the query with fewer codes per dimension or a shorter period."
)
"""``classify``'s refusal of the recorded asynchronous answer."""


def test_statistics_api_asynchronous_answer_is_refused_as_recorded() -> None:
    """Recorded on the Comext base: DS-059341's answer to a CN8 code the dataset does not
    serve, HTTP 413 with an ``error`` array whose id is 413, as ``EXTRACTION_TOO_BIG``'s is,
    and whose label starts ``ASYNCHRONOUS_RESPONSE`` (``docs/upstream/OBSERVED.md``, "The
    asynchronous answer comes as an `error` array"). The label makes it the asynchronous
    refusal, checked before the HTTP 413 one: send the request again later, or narrow it;
    never "too large"."""
    response = recorded(ASYNCHRONOUS_RECORDED)
    assert response.status_code == 413
    fault = response.json()["error"][0]
    assert (fault["status"], fault["id"]) == (413, 413)
    assert fault["label"].startswith("ASYNCHRONOUS_RESPONSE")
    error = classify(response)
    assert isinstance(error, AsynchronousResponse)
    assert str(error) == ASYNCHRONOUS_REFUSAL
    assert "too large" not in str(error)
    assert_host_and_query_free(error)


def test_statistics_api_asynchronous_error_array_is_refused_at_any_status() -> None:
    """NOT RECORDED: the recorded body, as recorded, served at HTTP 200 in memory: the
    label decides, at any status, as for the documented ``warning`` (conventions §10,
    kind 4)."""
    body = recorded(ASYNCHRONOUS_RECORDED).text
    url = f"{COMEXT_BASE_URL}/statistics/1.0/data/DS-059341?format=JSON&lang=EN"
    error = classify(answer(200, body, url=url))
    assert isinstance(error, InvalidRequestError)
    assert str(error) == ASYNCHRONOUS_REFUSAL


def test_extraction_too_big_is_query_too_large() -> None:
    """Recorded on the Comext base: the SDMX API's SOAP fault ``EXTRACTION_TOO_BIG`` at
    HTTP 413, which a download reads for the error's text. It is core's ``QueryTooLarge``
    (conventions §5), its count and its limit read from the ``faultstring``, "estimated
    13344840 rows, max authorised is 5000000"."""
    error = classify(recorded_sdmx("DS-045409_too_big_413"))
    assert isinstance(error, QueryTooLarge)
    assert (error.count, error.limit) == (13_344_840, 5_000_000)
    where = f"{COMEXT_WHERE}/sdmx/2.1/data/DS-045409/M.AT+DE+FR+IT+NL.US..."
    assert error.request == where
    assert str(error) == (
        f"{where} would return 13,344,840 records; upstream serves at most 5,000,000 per "
        "call. Eurostat estimates an extraction in cells and refuses one over its limit: "
        "narrow the query with fewer codes per dimension or a shorter period."
    )
    assert "again later" not in str(error), "too large is not a matter of waiting"
    assert error.source == "eurostat"
    assert_host_and_query_free(error)


def test_statistics_api_too_big_is_query_too_large_on_the_comext_base() -> None:
    """Recorded on the Comext base: a filter on a dimension ``DS-059358`` lacks (``geo``)
    alone is answered with HTTP 413 and an ``error`` array whose id is 413
    (``EXTRACTION_TOO_BIG``), not with the fault 150 at HTTP 400 that a smaller query
    gets; the estimate, 151,971,120 rows, is that of the whole dataset, judged before the
    dimensions (``docs/upstream/OBSERVED.md``, "The Comext base judges a query's size
    before its dimensions"). ``classify`` cannot tell it from a query too large: it is
    core's ``QueryTooLarge``, its count and its limit read from the fault's label, and
    ``get_data`` names the filter after it."""
    response = recorded("DS-059358_unknown_dimension_too_big")
    assert response.status_code == 413
    assert '"label": "EXTRACTION_TOO_BIG' in response.text
    error = classify(response)
    assert isinstance(error, QueryTooLarge)
    assert (error.count, error.limit) == (151_971_120, 5_000_000)
    assert str(error) == (
        f"{COMEXT_WHERE}/statistics/1.0/data/DS-059358 would return 151,971,120 records; "
        "upstream serves at most 5,000,000 per call. Eurostat estimates an extraction in "
        "cells and refuses one over its limit: narrow the query with fewer codes per "
        "dimension or a shorter period."
    )
    assert_host_and_query_free(error)


def test_a_too_big_answer_without_a_count_is_query_too_large() -> None:
    """NOT RECORDED: the recorded SOAP fault with its ``faultstring`` cut to its label, a
    form Eurostat was not seen to send (conventions §10, kind 4). Without a count in
    upstream's text the refusal names none, and the limit is the user guide's 5,000,000
    cells (``asynchronous-api.md``)."""
    fixture = load_fixture(SDMX_FIXTURES / "DS-045409_too_big_413.json")
    body = re.sub(
        r"<faultstring>[^<]*</faultstring>",
        "<faultstring>EXTRACTION_TOO_BIG</faultstring>",
        fixture.response.body,
    )
    response = httpx.Response(
        413,
        headers=fixture.response.headers,
        content=body.encode("utf-8"),
        request=httpx.Request("GET", fixture.request.url),
    )
    error = classify(response)
    assert isinstance(error, QueryTooLarge)
    assert (error.count, error.limit) == (None, 5_000_000)
    assert str(error).startswith(
        f"upstream refused {COMEXT_WHERE}/sdmx/2.1/data/DS-045409/M.AT+DE+FR+IT+NL.US... as "
        "too large; it serves at most 5,000,000 records per call."
    )


def test_unknown_ds_dataset_is_not_found() -> None:
    """Recorded on the Comext base: the main base's shape, an ``error`` array at HTTP 404."""
    error = classify(recorded("DS-000000_unknown_dataset"))
    assert isinstance(error, NotFoundError)
    assert str(error) == (
        f"Eurostat answered {COMEXT_WHERE}/statistics/1.0/data/DS-000000 with HTTP 404 "
        "(fault 100: ERR_NOT_FOUND_4: DS-000000 (DATA_FLOW:ALL,1.0) is not available for "
        "dissemination.)."
    )
    assert_host_and_query_free(error)


@pytest.mark.parametrize(
    "case",
    [
        "apro_mk_cola_AT_2022_2023",
        "unknown_code",
        "DS-059358_AT_10411200_2022_2023",
        "DS-059358_unknown_code",
    ],
)
def test_a_cube_and_the_empty_cube_are_no_error(case: str) -> None:
    assert classify(recorded(case)) is None


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (500, '{"error":[{"status":500,"id":500,"label":"Internal server error"}]}'),
        (400, "not json"),
        (404, ""),
    ],
)
def test_other_answers_fall_through_to_core(status: int, body: str) -> None:
    """NOT RECORDED: a 5xx stays core's, so it is retried; a body of no known shape too
    (conventions §10, kind 5)."""
    assert classify(answer(status, body)) is None


@pytest.mark.parametrize("base", [BASE_URL, COMEXT_BASE_URL])
@pytest.mark.parametrize("body", ["", "<html><title>Not Found</title></html>"])
def test_a_codelist_s_404_without_a_fault_is_left_to_core(base: str, body: str) -> None:
    """The package maps the shapes that Eurostat documents or was recorded sending (sdk-core
    ADR-0031, decision 2), and no 404 without a fault is either, so ``classify`` leaves it to
    core, whose status mapping makes it ``NotFoundError``, on which ``list_codes`` asks the
    other base. NOT RECORDED: bodies of no shape the API sends, to show that the package
    leaves them to core (conventions §10, kind 5)."""
    url = f"{base}/sdmx/2.1/codelist/ESTAT/GEO?format=JSON&lang=fr"
    response = answer(404, body, "text/html; charset=utf-8", url)
    assert classify(response) is None
    assert isinstance(error_from_response(response, source="eurostat"), NotFoundError)
    assert not hasattr(_client, "SDMX_CODELIST_PATHS"), "no path of its own for a codelist"


STRUCTURE_FIXTURES = Path(__file__).parent / "fixtures" / "dataflow_query"


def test_an_unknown_dataflow_s_soap_fault_is_not_found() -> None:
    """Recorded on the main base: the SDMX 2.1 API answers a structure query for a dataflow
    that it does not hold with a SOAP fault at HTTP 404, fault 100
    (``docs/upstream/OBSERVED.md``, "A structure query answers an unknown dataflow with a
    SOAP fault")."""
    error = classify(
        response_from_fixture(load_fixture(STRUCTURE_FIXTURES / "unknown_dataset.json"))
    )
    assert isinstance(error, NotFoundError)
    assert str(error) == (
        "Eurostat answered GET /eurostat/api/dissemination/sdmx/2.1/dataflow/ESTAT/APRO_MK_XXXX/"
        "1.0 with HTTP 404 (fault 100: ERR_NOT_FOUND_4: APRO_MK_XXXX (DATA_FLOW:ESTAT,*) is not "
        "available for dissemination.)."
    )
    assert_host_and_query_free(error)


@pytest.mark.parametrize("base", [BASE_URL, COMEXT_BASE_URL])
def test_a_codelist_s_soap_fault_is_not_found(base: str) -> None:
    """A SOAP fault at HTTP 404 names the resource as missing on a codelist's path too, so it
    is ``NotFoundError``, on which ``list_codes`` asks the other base, and no
    ``UpstreamError``. NOT RECORDED: the recorded fault of an unknown dataflow served at a
    codelist's path, behind the SDMX 2.1 API's one gateway, where Eurostat answers a resource
    it does not hold with its ``ERR_NOT_FOUND_4`` alike (conventions §10, kind 3)."""
    fixture = load_fixture(STRUCTURE_FIXTURES / "unknown_dataset.json")
    url = f"{base}/sdmx/2.1/codelist/ESTAT/NO_SUCH_CODELIST?format=JSON&lang=en"
    response = httpx.Response(
        fixture.response.status,
        headers=fixture.response.headers,
        content=fixture.response.content,
        request=httpx.Request("GET", url),
    )
    error = classify(response)
    assert isinstance(error, NotFoundError)
    assert str(error) == (
        f"Eurostat answered GET {httpx.URL(url).path} with HTTP 404 (fault 100: ERR_NOT_FOUND_4: "
        "APRO_MK_XXXX (DATA_FLOW:ESTAT,*) is not available for dissemination.)."
    )
    assert_host_and_query_free(error)


ASYNCHRONOUS_SDMX = "DS-045409_asynchronous"


def test_sdmx_asynchronous_envelope_is_refused() -> None:
    """Recorded on the Comext base: the envelope that queues an SDMX data request, status
    ``SUBMITTED`` (``asynchronous-api.md``, "Step 1: Initial request"), at HTTP 200 with
    ``application/xml``. Refused from the headers alone, as a download hands it over: the
    recording served in memory at its own URL, its status and headers as recorded, the
    body never read (conventions §10, kind 3)."""
    fixture = load_fixture(SDMX_FIXTURES / f"{ASYNCHRONOUS_SDMX}.json")
    assert (fixture.response.status, dict(fixture.response.headers)["content-type"]) == (
        200,
        "application/xml",
    )
    assert "<status>SUBMITTED</status>" in fixture.response.body
    response = downloaded(ASYNCHRONOUS_SDMX)
    error = classify(response)
    assert isinstance(error, AsynchronousResponse)
    assert str(error) == (
        f"Eurostat answered {COMEXT_WHERE}/sdmx/2.1/data/DS-045409/M..... with "
        f"application/xml, not SDMX-CSV: {SDMX_QUEUED}"
    )
    assert error.source == "eurostat"
    assert_host_and_query_free(error)
    assert "format=SDMX-CSV" not in str(error), "no query in the message"
    with pytest.raises(httpx.ResponseNotRead):
        _ = response.content


SDMX_QUEUED = (
    "a data query the SDMX API will treat asynchronously is answered with an XML envelope "
    "that queues it, and this package does not poll asynchronous answers: the SDMX API "
    "prepares the file meanwhile and answers the same request with it once it is ready, and "
    "it queues a query of any size while a caller is over its fair-use thresholds, so send "
    "the same request again later, or narrow the query with fewer codes per dimension or a "
    "shorter period."
)
"""How ``classify``'s refusal of a queued data query goes on after its media type."""


def test_a_queued_data_query_is_refused_saying_to_send_it_again_later() -> None:
    """Recorded on the Comext base: DS-045409's annual flow of every product from Austria to
    Czechia, one indicator, answered with the envelope that queues it, and the same request
    sent again later with the file (``docs/upstream/OBSERVED.md``, "A queued data query sent
    again later is answered with the file"). The refusal says to send it again later before
    it says to narrow it, and names the fair-use rule that queues a query of any size
    (``asynchronous-api.md``, "Fair use of the service"); the recording served in memory at
    its own URL, its status and headers as recorded, the body never read (conventions §10,
    kind 3)."""
    response = downloaded("DS-045409_queued")
    error = classify(response)
    assert isinstance(error, AsynchronousResponse)
    assert str(error) == (
        f"Eurostat answered {COMEXT_WHERE}/sdmx/2.1/data/DS-045409/A.AT.CZ..2.QUANTITY_IN_100KG "
        f"with application/xml, not SDMX-CSV: {SDMX_QUEUED}"
    )
    assert_host_and_query_free(error)


@pytest.mark.parametrize(
    ("content_type", "media"),
    [("text/xml", "text/xml"), ("application/xml;charset=UTF-8", "application/xml"), ("", None)],
)
def test_sdmx_asynchronous_envelope_is_refused_whatever_its_type(
    content_type: str, media: str | None
) -> None:
    """NOT RECORDED as such: the recorded envelope with its ``Content-Type`` replaced, or
    removed, in memory; the guide names no type for it, so any that is not SDMX-CSV's is
    refused, on the main base's data path as on the Comext base's (conventions §10,
    kind 4)."""
    error = classify(downloaded(ASYNCHRONOUS_SDMX, content_type))
    assert isinstance(error, AsynchronousResponse)
    assert f" with {media or 'no content type'}, not SDMX-CSV: " in str(error)
    main = load_fixture(SDMX_FIXTURES / f"{ASYNCHRONOUS_SDMX}.json")
    moved = httpx.Response(
        200,
        headers={"content-type": content_type} if content_type else {},
        stream=httpx.ByteStream(main.response.content),
        request=httpx.Request("GET", SDMX_URL),
    )
    error = classify(moved)
    assert isinstance(error, InvalidRequestError)
    assert str(error).startswith(
        "Eurostat answered GET /eurostat/api/dissemination/sdmx/2.1/data/ef_m_farmleg with "
        f"{media or 'no content type'}, not SDMX-CSV: "
    )


@pytest.mark.parametrize(
    "case",
    [
        "apro_mk_cola_AT_THS_T_2022_2023",
        "apro_mk_cola_AT_THS_T_2022_2023_compressed",
        "DS-059358_A_AT_10411200_2022_2023",
        "DS-059358_A_AT_10411200_2022_2023_compressed",
    ],
)
def test_an_sdmx_csv_answer_is_no_error(case: str) -> None:
    """The recorded SDMX-CSV answers on both bases, plain and ``compressed=true``, pass,
    read or not: unread, each recording is served in memory at its own URL as a download
    hands it, its status and headers as recorded (conventions §10, kind 3)."""
    recorded = recorded_sdmx(case)
    assert classify(recorded) is None
    content_type = recorded.headers["content-type"]
    assert content_type == "application/vnd.sdmx.data+csv;version=1.0.0"
    assert classify(downloaded(case)) is None


JSON_STAT = "apro_mk_cola_AT_THS_T_2022_2023_json"
"""The data query recorded with ``format=JSON``, a JSON-stat dataset."""


def test_a_json_stat_answer_is_no_error() -> None:
    """The data query recorded with ``format=JSON`` passes, read or not, served in memory
    at its own URL as a download hands it, its status and headers as recorded (conventions
    §10, kind 3), and so does its ``Content-Type`` with a charset, the header replaced in
    memory (conventions §10, kind 4)."""
    recorded = recorded_sdmx(JSON_STAT)
    assert recorded.request.url.params["format"] == "JSON"
    assert recorded.headers["content-type"] == "application/json"
    assert classify(recorded) is None
    assert classify(downloaded(JSON_STAT)) is None
    assert classify(downloaded(JSON_STAT, "application/json;charset=UTF-8")) is None


@pytest.mark.parametrize(
    ("asked", "content_type", "named"),
    [
        ("JSON", "application/vnd.sdmx.data+csv;version=1.0.0", "JSON"),
        ("JSON", "application/xml", "JSON"),
        ("SDMX-CSV", "application/json", "SDMX-CSV"),
        (None, "application/xml", "SDMX-ML 2.1 Generic"),
        (None, "application/vnd.sdmx.data+csv;version=1.0.0", "SDMX-ML 2.1 Generic"),
        ("SDMX_2.1_STRUCTURED", "application/xml", "SDMX_2.1_STRUCTURED"),
        ("SDMX_2.1_STRUCTURED", "application/vnd.sdmx.genericdata+xml", "SDMX_2.1_STRUCTURED"),
        ("TSV", "application/xml", "TSV"),
    ],
)
def test_a_data_query_answer_is_judged_by_the_format_it_asked_for(
    asked: str | None, content_type: str, named: str
) -> None:
    """A data query asks for one form, by ``format`` or, without it, Eurostat's default,
    SDMX-ML 2.1 Generic (``sdmx2-1/data-query.md``), and an answer in another form is the
    envelope that queues it, ``application/xml``, as recorded. NOT RECORDED: headers
    composed from the WADL's representations of ``dataQuery`` at a data query's URL, a body
    that ``classify`` does not read (conventions §10, kind 2)."""
    query = "" if asked is None else f"?format={asked}"
    url = f"{BASE_URL}/sdmx/2.1/data/apro_mk_cola/A...THS_T.AT{query}"
    error = classify(unread(200, "", content_type, url))
    assert isinstance(error, AsynchronousResponse)
    media = content_type.split(";", 1)[0]
    assert f" with {media}, not {named}: " in str(error)


def test_each_form_of_a_data_query_has_a_media_type_of_the_wadl() -> None:
    """Each form that a data query asks for, Eurostat's default without ``format`` among
    them, is answered under one media type that the WADL lists for ``dataQuery``, and the
    two recorded ones are those recorded (``docs/upstream/OBSERVED.md``, "A data query
    answers SDMX-CSV under one media type, compressed or not")."""
    wadl = (USER_GUIDE.parent / "api" / "sdmx-rest.wadl").read_text(encoding="utf-8")
    method = wadl.split('<ns0:resource path="data/{flowRef}">', 1)[1].split("</ns0:method>")[0]
    listed = set(re.findall(r'mediaType="([^";]+)', method))
    assert DATA_MEDIA_TYPES == {
        None: "application/vnd.sdmx.genericdata+xml",
        "SDMX_2.1_STRUCTURED": "application/vnd.sdmx.structurespecificdata+xml",
        "SDMX-CSV": "application/vnd.sdmx.data+csv",
        "JSON": "application/json",
        "TSV": "text/tab-separated-values",
    }
    assert set(DATA_MEDIA_TYPES.values()) <= listed
    assert recorded_sdmx(JSON_STAT).headers["content-type"] == DATA_MEDIA_TYPES["JSON"]


@pytest.mark.parametrize(
    ("asked", "content_type"),
    [
        (None, "application/vnd.sdmx.genericdata+xml;version=2.1"),
        ("SDMX_2.1_STRUCTURED", "application/vnd.sdmx.structurespecificdata+xml;version=2.1"),
        ("TSV", "text/tab-separated-values"),
    ],
)
def test_a_data_query_answer_in_the_form_it_asked_for_is_no_error(
    asked: str | None, content_type: str
) -> None:
    """NOT RECORDED: headers composed from the WADL's representations of ``dataQuery``, the
    form's own media type, at a data query's URL that asks for it, a body that ``classify``
    does not read (conventions §10, kind 2)."""
    query = "" if asked is None else f"?format={asked}"
    url = f"{BASE_URL}/sdmx/2.1/data/apro_mk_cola/A...THS_T.AT{query}"
    assert classify(unread(200, "", content_type, url)) is None


def test_the_content_type_rule_reads_sdmx_data_queries_only() -> None:
    """NOT RECORDED as such: the recorded envelope served from the Statistics API at HTTP
    200, and JSON from the SDMX codelist query, are not data queries; neither is a 4xx's
    body type a matter here. Each is a body of no shape upstream sends at its path, to show
    that ``classify`` leaves it to core (conventions §10, kind 5)."""
    envelope = load_fixture(SDMX_FIXTURES / f"{ASYNCHRONOUS_SDMX}.json").response.body
    assert classify(answer(200, envelope, "application/xml")) is None
    statistics = f"{COMEXT_BASE_URL}/statistics/1.0/data/DS-059358?format=JSON&lang=EN"
    assert classify(answer(200, envelope, "application/xml", statistics)) is None
    codelist = f"{BASE_URL}/sdmx/2.1/codelist/ESTAT/GEO?format=JSON&lang=en"
    assert classify(answer(200, "{}", "application/json", codelist)) is None
    assert classify(unread(404, "", "text/xml")) is None
