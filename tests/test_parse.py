"""``parse_sdmx_csv`` on the SDMX-CSV samples and on the user guide's documented layouts, and
``parse_json_stat`` on the JSON-stat sample.

The samples under ``tests/fixtures/files/sdmx-csv/`` are the response bodies of the
recorded ``dataQuery`` exchanges (``tests/fixtures/data_query/``), plain and
``compressed=true``, byte for byte, which the first test checks: apro_mk_cola on the main
base; Prodcom's DS-059358 on the Comext base, whose ``OBS_VALUE`` is text where the
indicator is a unit or a flag (``KG``, ``:E``) and which has no attribute column; and
Comext trade's DS-045409 on the same base, monthly, with ``partner`` and ``flow`` among
its dimensions and no attribute column either. The sample under
``tests/fixtures/files/json-stat/`` is the body of the data query recorded with
``format=JSON``, byte for byte, apro_mk_cola's slice as one JSON-stat dataset.
``tests/fixtures/files/README.md`` gives their provenance (sdk-core ADR-0020 decision 6). The
tests assert the parser's shape against the sample's own text, read here with the
standard library's ``csv``, never values or sizes typed into a test (conventions §10).
``test_documented_shape_*`` read the user guide's SDMX-CSV examples verbatim from the
snapshot at test time, neither recorded nor hand-written: a dataset whose attributes
differ from apro_mk_cola's, and its series without observations, as ``detail`` makes them.
A sample as it stands, a sample changed in memory and an example of the guide each go straight
to the parser, so each is an input of the test, and its test's docstring says so in conventions
§10's sentence (sdk-core ADR-0064).
"""

import csv
import gzip
import hashlib
import importlib.util
import inspect
import io
import json
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from xippios.core import ValidationError
from xippios.core.client import decode_csv
from xippios.core.testing import load_fixture

from xippios.eurostat import parse
from xippios.eurostat.models import Cube, SdmxCsvRow
from xippios.eurostat.parse import json_stat, parse_json_stat, parse_sdmx_csv, sdmx_csv
from xippios.eurostat.parse.json_stat import _read_updated

TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
SAMPLES = FIXTURES / "files" / "sdmx-csv"
PLAIN = SAMPLES / "apro_mk_cola_AT_THS_T_2022_2023.csv"
PACKED = SAMPLES / "apro_mk_cola_AT_THS_T_2022_2023.csv.gz"
PRODCOM_PLAIN = SAMPLES / "DS-059358_A_AT_10411200_2022_2023.csv"
PRODCOM_PACKED = SAMPLES / "DS-059358_A_AT_10411200_2022_2023.csv.gz"
TRADE_PLAIN = SAMPLES / "DS-045409_M_AT_DE_15071090_2023.csv"
TRADE_PACKED = SAMPLES / "DS-045409_M_AT_DE_15071090_2023.csv.gz"
CUBE = FIXTURES / "files" / "json-stat" / "apro_mk_cola_AT_THS_T_2022_2023.json"
"""The sample of the file kind ``json-stat``, the JSON-stat file that ``download_dataset``
writes with ``format="JSON"`` and ``parse_json_stat`` reads."""
RECORDED = {
    PLAIN: FIXTURES / "data_query" / "apro_mk_cola_AT_THS_T_2022_2023.json",
    PACKED: FIXTURES / "data_query" / "apro_mk_cola_AT_THS_T_2022_2023_compressed.json",
    PRODCOM_PLAIN: FIXTURES / "data_query" / "DS-059358_A_AT_10411200_2022_2023.json",
    PRODCOM_PACKED: FIXTURES / "data_query" / "DS-059358_A_AT_10411200_2022_2023_compressed.json",
    TRADE_PLAIN: FIXTURES / "data_query" / "DS-045409_M_AT_DE_15071090_2023.json",
    TRADE_PACKED: FIXTURES / "data_query" / "DS-045409_M_AT_DE_15071090_2023_compressed.json",
    CUBE: FIXTURES / "data_query" / "apro_mk_cola_AT_THS_T_2022_2023_json.json",
}
PAIRS = [(PLAIN, PACKED), (PRODCOM_PLAIN, PRODCOM_PACKED), (TRADE_PLAIN, TRADE_PACKED)]
DATA_QUERY = TESTS.parents[0] / "docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1"
PRINTED = "%d/%m/%y %H:%M:%S"
"""How SDMX-CSV prints ``LAST UPDATE``, day first and without a zone: the samples' order,
which ``tests/test_tasks.py`` fixes by the recorded pairs of one dataset."""


def number(printed: str) -> Decimal | None:
    """``printed`` as a number, ``None`` where it is a text such as ``"KG"`` or ``":E"``."""
    try:
        return Decimal(printed)
    except ArithmeticError:
        return None


def text_of(sample: Path) -> str:
    """The sample's text, decompressed when it is the gzip file."""
    data = sample.read_bytes()
    return (gzip.decompress(data) if sample.suffix == ".gz" else data).decode("utf-8")


def table_of(text: str) -> tuple[list[str], list[list[str]]]:
    """The header and the rows of an SDMX-CSV text, as the standard library reads them."""
    header, *rows = csv.reader(io.StringIO(text, newline=""))
    return header, rows


def test_samples_are_the_recorded_bodies() -> None:
    readme = (FIXTURES / "files" / "README.md").read_text(encoding="utf-8")
    for sample, fixture in RECORDED.items():
        body = load_fixture(fixture).response.content
        assert sample.read_bytes() == body, "the sample is the recorded body, byte for byte"
        row = f"| `{sample.relative_to(FIXTURES / 'files')}` |"
        assert row in readme
        line = next(line for line in readme.splitlines() if line.startswith(row))
        assert f"| {len(body)} | `{hashlib.sha256(body).hexdigest()}` |" in line
        assert f"| {load_fixture(fixture).request.url} |" in line
    for plain, packed in PAIRS:
        assert load_fixture(RECORDED[packed]).response.body_base64 is True
        assert packed.read_bytes()[:2] == b"\x1f\x8b", "a gzip file, as compressed=true sends it"
        assert gzip.decompress(packed.read_bytes()) == plain.read_bytes()


@pytest.mark.parametrize("sample", [PLAIN, PACKED], ids=["plain", "gzip"])
def test_parse_sdmx_csv_reads_every_row_as_printed(sample: Path) -> None:
    """One row for each line under the header, its fields read from the line's cells. The sample
    is an input of the test, not an answer from Eurostat."""
    header, table = table_of(text_of(sample))
    time = header.index("TIME_PERIOD")
    rows = list(parse_sdmx_csv(sample))
    assert len(rows) == len(table), "one row per data line, none dropped"
    for row, cells in zip(rows, table, strict=True):
        record = dict(zip(header, cells, strict=True))
        assert isinstance(row, SdmxCsvRow)
        assert row.dataflow == record["DATAFLOW"]
        assert row.last_update == datetime.strptime(record["LAST UPDATE"], PRINTED)
        assert row.last_update.tzinfo is None, "printed without a zone, read without one"
        assert list(row.dimensions) == header[2:time], "the dimensions in column order"
        assert list(row.dimensions.values()) == cells[2:time]
        assert row.time_period == record["TIME_PERIOD"]
        if record["OBS_VALUE"]:
            assert row.obs_value == record["OBS_VALUE"], "upstream's text as printed"
            assert isinstance(row.obs_value_number, Decimal)
            assert row.obs_value_number == Decimal(record["OBS_VALUE"])
            assert str(row.obs_value_number) == record["OBS_VALUE"], "the number as printed"
        else:
            assert row.obs_value is None
            assert row.obs_value_number is None
        assert row.obs_flag == (record["OBS_FLAG"] or None)
        assert row.conf_status == (record["CONF_STATUS"] or None)
        assert row.attributes == {}, "apro_mk_cola's attributes are OBS_FLAG and CONF_STATUS"
    empty = [row for row in rows if row.obs_value is None]
    assert empty, "the sample holds a cell without a value"
    assert all(row.conf_status for row in empty), "each with its confidentiality status"


@pytest.mark.parametrize(("plain", "packed"), PAIRS, ids=["main", "comext", "comext-trade"])
def test_parse_sdmx_csv_reads_gzip_and_plain_alike(plain: Path, packed: Path) -> None:
    """The gzip sample gives the rows of the plain one. Each sample is an input of the test, not
    an answer from Eurostat."""
    assert list(parse_sdmx_csv(packed)) == list(parse_sdmx_csv(plain))


@pytest.mark.parametrize("sample", [PLAIN, PACKED], ids=["plain", "gzip"])
def test_parse_sdmx_csv_reads_the_rows_through_core(
    sample: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both files' rows come from core's ``decode_csv``: a plain file by its path, a gzip
    file as the text stream the parser opens on it, never decompressed to disk. The sample
    is an input of the test, not an answer from Eurostat."""
    read: list[object] = []

    def spy(data: object, **kwargs: object) -> object:
        read.append(data)
        return decode_csv(data, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(sdmx_csv, "decode_csv", spy)
    assert len(list(parse_sdmx_csv(sample))) == len(text_of(sample).splitlines()) - 1
    assert len(read) == 1
    if sample == PLAIN:
        assert read == [sample]
    else:
        assert isinstance(read[0], io.TextIOBase)


@pytest.mark.parametrize("sample", [PRODCOM_PLAIN, PRODCOM_PACKED], ids=["plain", "gzip"])
def test_parse_sdmx_csv_keeps_prodcom_text_values_as_printed(sample: Path) -> None:
    """DS-059358's ``indicators`` mix measures with units and flags, and ``OBS_VALUE``
    prints them as text: ``obs_value`` keeps every value as printed, and
    ``obs_value_number`` beside it reads a number and is ``None`` for a text (sdk-core
    ADR-0060, decisions 1 and 7). Its header ends at ``OBS_VALUE``: no attribute column.
    The sample is an input of the test, not an answer from Eurostat."""
    header, table = table_of(text_of(sample))
    assert header[-1] == "OBS_VALUE"
    time = header.index("TIME_PERIOD")
    rows = list(parse_sdmx_csv(sample))
    assert len(rows) == len(table)
    texts = 0
    for row, cells in zip(rows, table, strict=True):
        record = dict(zip(header, cells, strict=True))
        assert row.dataflow == record["DATAFLOW"]
        assert (
            list(row.dimensions) == header[2:time] == ["freq", "reporter", "product", "indicators"]
        )
        assert list(row.dimensions.values()) == cells[2:time]
        assert (row.obs_flag, row.conf_status, row.attributes) == (None, None, {})
        printed = record["OBS_VALUE"]
        assert row.obs_value == printed, "every value kept as printed"
        assert row.obs_value_number == number(printed)
        if row.obs_value_number is None:
            texts += 1
        else:
            assert str(row.obs_value_number) == printed, "the number as printed"
    assert texts, "the sample holds a text value"
    shown = {row.obs_value for row in rows if row.obs_value_number is None}
    units = {row.obs_value for row in rows if row.dimensions["indicators"] == "QNTUNIT"}
    assert units <= shown, "QNTUNIT, the quantity's unit, is text and no number"


@pytest.mark.parametrize("sample", [TRADE_PLAIN, TRADE_PACKED], ids=["plain", "gzip"])
def test_parse_sdmx_csv_reads_comext_trade_rows(sample: Path) -> None:
    """DS-045409's columns: ``partner`` and ``flow`` among the dimensions, monthly periods,
    every value a number as printed, and no attribute column after ``OBS_VALUE``. The
    sample is an input of the test, not an answer from Eurostat."""
    header, table = table_of(text_of(sample))
    assert header[-1] == "OBS_VALUE"
    time = header.index("TIME_PERIOD")
    rows = list(parse_sdmx_csv(sample))
    assert len(rows) == len(table)
    for row, cells in zip(rows, table, strict=True):
        record = dict(zip(header, cells, strict=True))
        assert row.dataflow == record["DATAFLOW"]
        assert row.last_update == datetime.strptime(record["LAST UPDATE"], PRINTED)
        assert (
            list(row.dimensions)
            == header[2:time]
            == [
                "freq",
                "reporter",
                "partner",
                "product",
                "flow",
                "indicators",
            ]
        )
        assert list(row.dimensions.values()) == cells[2:time]
        assert re.fullmatch(r"\d{4}-\d{2}", row.time_period or ""), "a monthly period as printed"
        assert row.time_period == record["TIME_PERIOD"]
        assert row.obs_value == record["OBS_VALUE"]
        assert isinstance(row.obs_value_number, Decimal)
        assert str(row.obs_value_number) == record["OBS_VALUE"], "the number as printed"
        assert (row.obs_flag, row.conf_status, row.attributes) == (None, None, {})


def test_parse_sdmx_csv_is_a_generator(tmp_path: Path) -> None:
    """The rows come one by one, and a header without a row, or an empty file, gives none. Each
    file, a sample, the plain sample's header line alone or an empty text, is an input of the
    test, not an answer from Eurostat."""
    rows = parse_sdmx_csv(PACKED)
    assert inspect.isgenerator(rows)
    first = next(rows)
    rows.close()
    assert first == next(parse_sdmx_csv(str(PLAIN))), "a path as text works too"
    header_only = tmp_path / "header.csv"
    header_only.write_bytes(PLAIN.read_bytes().split(b"\r\n", 1)[0] + b"\r\n")
    assert list(parse_sdmx_csv(header_only)) == [], "a header and no row yields nothing"
    empty = tmp_path / "empty.csv"
    empty.write_bytes(b"")
    assert list(parse_sdmx_csv(empty)) == [], "an empty file yields nothing"


def documented_lines(heading: str) -> str:
    """The SDMX-CSV lines under ``heading`` of the snapshot's data-query.md, as one text."""
    page = (DATA_QUERY / "data-query.md").read_text(encoding="utf-8")
    section = page.split(f"#### {heading}\n", 1)[1].split("\n#### ", 1)[0]
    lines = re.findall(r"^`((?:DATAFLOW|ESTAT:)[^`]*)`$", section, flags=re.MULTILINE)
    assert len(lines) > 1, f"{heading}: a header and rows"
    return "\r\n".join(lines) + "\r\n"


@pytest.mark.parametrize("heading", ["Request FULL", "Request DataOnly"])
def test_documented_shape_attributes_are_kept_by_their_headers(
    tmp_path: Path, heading: str
) -> None:
    """Documented shape, read verbatim from the snapshot at test time; neither recorded nor
    hand-written: ENV_WAT_RES with ``detail=full``, whose attributes are ``OBS_FLAG``,
    ``LTAA_FLAG`` and ``LTAA``, and with ``detail=dataonly``, which has none. The guide's
    example is an input of the test, not an answer from Eurostat."""
    text = documented_lines(heading)
    header, table = table_of(text)
    path = tmp_path / "env_wat_res.csv"
    path.write_text(text, encoding="utf-8", newline="")
    rows = list(parse_sdmx_csv(path))
    assert len(rows) == len(table)
    others = header[header.index("OBS_VALUE") + 1 :]
    for row, cells in zip(rows, table, strict=True):
        record = dict(zip(header, cells, strict=True))
        assert list(row.dimensions) == ["freq", "wat_proc", "unit", "geo"]
        assert row.obs_value == record["OBS_VALUE"]
        assert row.obs_value_number == Decimal(record["OBS_VALUE"])
        assert row.last_update == datetime.strptime(record["LAST UPDATE"], PRINTED)
        assert row.obs_flag == (record.get("OBS_FLAG") or None)
        assert row.conf_status is None, "ENV_WAT_RES has no CONF_STATUS column"
        assert row.attributes == {
            name: record[name] or None for name in others if name != "OBS_FLAG"
        }
    if heading == "Request FULL":
        assert list(rows[0].attributes) == ["LTAA_FLAG", "LTAA"]
        assert any(row.attributes["LTAA"] for row in rows), "a series attribute with a value"


@pytest.mark.parametrize(
    ("heading", "attributes"),
    [("Request NoData", ["LTAA_FLAG", "LTAA"]), ("Request SeriesKeysOnly", [])],
)
def test_documented_shape_a_series_without_observations(
    tmp_path: Path, heading: str, attributes: list[str]
) -> None:
    """Documented shape, read verbatim from the snapshot at test time; neither recorded nor
    hand-written: ENV_WAT_RES with ``detail=nodata``, one row per series with its
    attributes, and with ``detail=seriesKeysOnly``, its key alone; neither has
    ``TIME_PERIOD`` nor ``OBS_VALUE``, and the dimensions, in lower case, end before the
    first column in capitals. The guide's example is an input of the test, not an answer from
    Eurostat."""
    text = documented_lines(heading)
    header, table = table_of(text)
    assert "TIME_PERIOD" not in header
    assert "OBS_VALUE" not in header
    path = tmp_path / "env_wat_res.csv"
    path.write_text(text, encoding="utf-8", newline="")
    rows = list(parse_sdmx_csv(path))
    assert len(rows) == len(table)
    for row, cells in zip(rows, table, strict=True):
        record = dict(zip(header, cells, strict=True))
        assert list(row.dimensions) == ["freq", "wat_proc", "unit", "geo"]
        assert row.dimensions == {name: record[name] for name in row.dimensions}
        assert row.time_period is None
        assert row.obs_value is None
        assert row.obs_value_number is None
        assert row.obs_flag is None
        assert row.last_update == datetime.strptime(record["LAST UPDATE"], PRINTED)
        assert row.attributes == {name: record[name] or None for name in attributes}
    if attributes:
        assert any(row.attributes["LTAA"] for row in rows), "a series attribute with a value"


def test_parse_sdmx_csv_refuses_a_last_update_printed_otherwise(tmp_path: Path) -> None:
    """A time in another form than the samples' is refused at its row, naming the form
    expected and never the text (core's ``parse``). The plain sample with its first row's
    LAST UPDATE printed year first in memory is an input of the test, not an answer from
    Eurostat."""
    lines = PLAIN.read_bytes().split(b"\r\n")
    printed = next(csv.reader([lines[1].decode("utf-8")]))[1]
    lines[1] = lines[1].replace(printed.encode("utf-8"), b"2026-10-05 23:00:00", 1)
    path = tmp_path / "year_first.csv"
    path.write_bytes(b"\r\n".join(lines))
    with pytest.raises(ValidationError) as refused:
        next(parse_sdmx_csv(path))
    message = str(refused.value)
    assert message.startswith("eurostat sdmx-csv line 2: ")
    assert "LAST UPDATE is not printed as dd/mm/yy HH:MM:SS" in message
    assert "2026-10-05" not in message, "no value in the text"


def test_parse_sdmx_csv_refuses_a_cut_gzip_file(tmp_path: Path) -> None:
    """The gzip sample cut to its first half in memory is an input of the test, not an
    answer from Eurostat."""
    cut = tmp_path / "cut.csv.gz"
    data = PACKED.read_bytes()
    cut.write_bytes(data[: len(data) // 2])
    with pytest.raises(ValidationError, match=r"cut\.csv\.gz is not a whole gzip file"):
        list(parse_sdmx_csv(cut))


def test_parse_sdmx_csv_refuses_a_row_that_does_not_match_its_header(tmp_path: Path) -> None:
    """The plain sample with its third line's last two cells cut in memory is an input of
    the test, not an answer from Eurostat."""
    lines = PLAIN.read_bytes().split(b"\r\n")
    lines[2] = lines[2].rsplit(b",", 2)[0]
    path = tmp_path / "short.csv"
    path.write_bytes(b"\r\n".join(lines))
    rows = parse_sdmx_csv(path)
    next(rows)
    with pytest.raises(ValidationError, match=r"short\.csv has a row, line 3, whose values"):
        next(rows)


@pytest.mark.parametrize("sample", ["toc/apro_mk.xml", "codelist/statinfo.json"])
def test_parse_sdmx_csv_refuses_another_file_kind(sample: str) -> None:
    """The TOC sample, XML, and the codelist sample, JSON on one line, are no SDMX-CSV:
    refused at the header, before any row. The sample is an input of the test, not an answer
    from Eurostat."""
    path = FIXTURES / "files" / sample
    with pytest.raises(ValidationError, match=rf"^eurostat: {re.escape(path.name)} does not "):
        next(parse_sdmx_csv(path))


def test_parse_sdmx_csv_refuses_a_header_out_of_order(tmp_path: Path) -> None:
    """The plain sample with OBS_VALUE and TIME_PERIOD swapped in its header in memory is
    an input of the test, not an answer from Eurostat."""
    data = PLAIN.read_bytes().replace(b"TIME_PERIOD,OBS_VALUE", b"OBS_VALUE,TIME_PERIOD", 1)
    path = tmp_path / "swapped.csv"
    path.write_bytes(data)
    with pytest.raises(ValidationError, match="does not have SDMX-CSV's columns"):
        list(parse_sdmx_csv(path))


def write(path: Path, data: bytes, *, packed: bool) -> Path:
    """``data`` at ``path``, gzip-compressed when ``packed``, as ``compressed=true`` sends it."""
    path.write_bytes(gzip.compress(data) if packed else data)
    return path


@pytest.mark.parametrize("packed", [False, True], ids=["plain", "gzip"])
def test_parse_sdmx_csv_refuses_a_header_only_file_of_another_layout(
    tmp_path: Path, packed: bool
) -> None:
    """The header is checked before any row, so a file without rows is refused too. The
    plain sample's header line alone, OBS_VALUE and TIME_PERIOD swapped in memory, is an
    input of the test, not an answer from Eurostat."""
    header = PLAIN.read_bytes().split(b"\r\n", 1)[0]
    swapped = header.replace(b"TIME_PERIOD,OBS_VALUE", b"OBS_VALUE,TIME_PERIOD")
    path = write(tmp_path / "swapped.csv", swapped + b"\r\n", packed=packed)
    with pytest.raises(ValidationError) as refused:
        list(parse_sdmx_csv(path))
    assert str(refused.value).startswith(
        "eurostat: swapped.csv does not have SDMX-CSV's columns: DATAFLOW, LAST UPDATE, the "
        "dimensions, TIME_PERIOD, OBS_VALUE, the attributes, or without TIME_PERIOD and "
        "OBS_VALUE the series' attributes alone; its header is DATAFLOW, "
    )


@pytest.mark.parametrize("cut", [b"TIME_PERIOD,", b",OBS_VALUE"], ids=["value", "period"])
def test_parse_sdmx_csv_refuses_a_value_without_a_period_or_a_period_without_a_value(
    tmp_path: Path, cut: bytes
) -> None:
    """``detail`` drops both columns or neither (data-query.md, "Detail parameter -
    examples"), so a header with one alone is no SDMX-CSV the parser reads. The plain
    sample's header line with TIME_PERIOD, or OBS_VALUE, cut in memory is an input of the
    test, not an answer from Eurostat."""
    header = PLAIN.read_bytes().split(b"\r\n", 1)[0]
    assert cut in header
    path = tmp_path / "alone.csv"
    path.write_bytes(header.replace(cut, b"", 1) + b"\r\n")
    with pytest.raises(ValidationError, match="does not have SDMX-CSV's columns"):
        list(parse_sdmx_csv(path))


@pytest.mark.parametrize("packed", [False, True], ids=["plain", "gzip"])
def test_parse_sdmx_csv_refuses_text_that_is_not_utf8(tmp_path: Path, packed: bool) -> None:
    """The header reads, so the rows' reader refuses the text: core's ``decode_csv``, which
    reads the plain file by its path and the gzip file as its open stream, naming the file
    alike. The plain sample's rows repeated past 64 KiB, its last row with a byte that is
    no UTF-8, in memory, is an input of the test, not an answer from Eurostat."""
    header, rows = PLAIN.read_bytes().split(b"\r\n", 1)
    body = rows * (64 * 1024 // len(rows) + 1)
    last = body.rindex(b"ESTAT:")
    data = header + b"\r\n" + body[:last] + b"ESTAT\xff:" + body[last + len(b"ESTAT:") :]
    path = write(tmp_path / "latin.csv", data, packed=packed)
    rows_read = parse_sdmx_csv(path)
    assert next(rows_read).dataflow == "ESTAT:APRO_MK_COLA(1.0)", "the header and first rows read"
    with pytest.raises(ValidationError) as refused:
        list(rows_read)
    assert str(refused.value) == "eurostat: latin.csv is not UTF-8 text: invalid start byte"


@pytest.mark.parametrize("packed", [False, True], ids=["plain", "gzip"])
def test_parse_sdmx_csv_refuses_csv_the_csv_module_cannot_read(
    tmp_path: Path, packed: bool
) -> None:
    """The plain sample with one OBS_FLAG cell made longer than the csv module's field
    limit (131,072 characters) in memory is an input of the test, not an answer from Eurostat."""
    lines = PLAIN.read_bytes().split(b"\r\n")
    lines[1] = lines[1].replace(b",,", b"," + b"e" * (csv.field_size_limit() + 1) + b",", 1)
    path = write(tmp_path / "wide.csv", b"\r\n".join(lines), packed=packed)
    with pytest.raises(ValidationError) as refused:
        list(parse_sdmx_csv(path))
    assert str(refused.value) == (
        "eurostat: wide.csv is not CSV the csv module reads: field larger than field limit "
        f"({csv.field_size_limit()})"
    )


@pytest.mark.parametrize("packed", [False, True], ids=["plain", "gzip"])
def test_parse_json_stat_reads_the_dataset_whole(tmp_path: Path, packed: bool) -> None:
    """The file is told gzip or plain by its first bytes, and read whole as a list of one
    ``Cube``, the dataset, the form of a parser of conventions §2; ``_read_updated`` gives
    its ``updated`` as printed and as read, from one read of the file, without the cube.
    The sample, and the sample gzip-compressed for the second case, is an input of the
    test, not an answer from Eurostat."""
    body = CUBE.read_bytes()
    path = write(tmp_path / "cube", body, packed=packed)
    cubes = parse_json_stat(path)
    assert cubes == [Cube.model_validate_json(body)]
    printed = json.loads(body)["updated"]
    assert _read_updated(path) == (printed, cubes[0].updated)
    assert cubes[0].updated == datetime.fromisoformat(printed)
    assert cubes[0].updated is not None
    assert cubes[0].updated.utcoffset() is not None, "with the zone Eurostat prints"
    assert parse_json_stat(str(path)) == cubes, "a path as text works too"
    assert _read_updated(str(path)) == _read_updated(path)


def test_read_updated_refuses_an_updated_it_cannot_read(tmp_path: Path) -> None:
    """An ``updated`` that is no ISO 8601 time is refused, naming the file and the member,
    never the text. The sample with its ``updated`` printed day first in memory is an input
    of the test, not an answer from Eurostat."""
    document = json.loads(CUBE.read_bytes())
    document["updated"] = "05.11.2026 11:00"
    path = write(tmp_path / "cube.json", json.dumps(document).encode(), packed=False)
    with pytest.raises(ValidationError) as refused:
        _read_updated(path)
    assert str(refused.value) == ("eurostat: cube.json has an updated that is not an ISO 8601 time")


def test_parse_json_stat_refuses_what_is_no_json_stat_dataset(tmp_path: Path) -> None:
    """An SDMX-CSV file is no JSON, a cut gzip file no whole file, and a codelist no
    dataset: each refused with ``ValidationError`` naming the file or the kind. The
    samples, the recorded answer cut to its first half in memory and gzip-compressed, are
    inputs of the test, not answers from Eurostat."""
    with pytest.raises(ValidationError, match=rf"^eurostat: {re.escape(PLAIN.name)} is not JSON: "):
        parse_json_stat(PLAIN)
    with pytest.raises(ValidationError, match=r"is not JSON: "):
        _read_updated(PLAIN)
    packed = gzip.compress(CUBE.read_bytes())
    cut = write(tmp_path / "cut.json.gz", packed[: len(packed) // 2], packed=False)
    with pytest.raises(ValidationError, match=r"cut\.json\.gz is not a whole gzip file"):
        parse_json_stat(cut)
    codelist = FIXTURES / "files" / "codelist" / "statinfo.json"
    with pytest.raises(ValidationError, match=r"^eurostat json-stat: "):
        parse_json_stat(codelist)
    assert _read_updated(codelist) == (None, None), "a document without updated"


def test_each_parser_module_exports_one_function_of_a_file() -> None:
    """Each module of ``parse/`` exports one function, ``parse_<file_kind>(path)``, for a
    file of its kind, and the SDMX-ML structure message of an API answer is read outside
    ``parse/`` (conventions §2)."""
    assert parse.__all__ == ["parse_json_stat", "parse_sdmx_csv"]
    for module in (json_stat, sdmx_csv):
        kind = module.__name__.rsplit(".", 1)[1]
        exported = [getattr(module, name) for name in module.__all__]
        functions = [item.__name__ for item in exported if inspect.isfunction(item)]
        assert functions == [f"parse_{kind}"]
    assert importlib.util.find_spec("xippios.eurostat.parse.sdmx_structure") is None
