"""``Cube`` against the recorded answers, and the value sets written by hand against the
snapshot's pages.

The cubes are the recorded answers under ``tests/fixtures/get_data/``, of the main base
and of the Comext base (``DS-059358``, Prodcom, whose ``indicators`` dimension carries
units and flags as text among its measures). Where a test needs a shape the service did
not send (JSON-stat's dense ``value`` array, the array forms of ``category.index`` and
``status``, an incoherent cube), it derives it in memory from a recorded body and says so;
no fixture is written. ``Lang``, ``GeoLevel`` and
``LeafType`` are read against the user guide's pages under ``docs/upstream/`` at test time,
and ``DataFormat``, ``Detail``, ``ReturnData`` and ``Label`` against its data query's page
and the Open API document (sdk-core ADR-0061, decision 12). A ``ComextDataflow`` is read
from the recorded list of the Comext base's dataflows,
``tests/fixtures/dataflow_query/comext_all.json``, and a ``Dataset`` from records written in
memory by its tests, the form that an earlier release packaged among them.
"""

import inspect
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from xippios.core import ValidationError, parse
from xippios.core.testing import load_fixture

from xippios.eurostat import tasks
from xippios.eurostat.models import (
    ComextDataflow,
    Cube,
    DataflowCollection,
    DataFormat,
    Dataset,
    Detail,
    GeoLevel,
    Label,
    Lang,
    LeafType,
    Observation,
    ReturnData,
)

FIXTURES = Path(__file__).parent / "fixtures" / "get_data"
GUIDE = Path(__file__).parents[1] / "docs" / "upstream" / "user-guide" / "api-detailed-guidelines"
OPEN_API = Path(__file__).parents[1] / "docs" / "upstream" / "api" / "sdmx-rest.yaml"


def data_query_row(parameter: str) -> str:
    """The row of ``parameter`` in the table of sdmx2-1/data-query.md, as one line."""
    page = (GUIDE / "sdmx2-1" / "data-query.md").read_text(encoding="utf-8")
    return next(line for line in page.splitlines() if line.startswith(f"| {parameter} |"))


def open_api_values(parameter: str) -> list[str]:
    """The values of the Open API document's parameter ``parameter``, in its order."""
    text = OPEN_API.read_text(encoding="utf-8")
    block = re.search(rf"^    {parameter}:\n((?:      .*\n|\s*\n)*)", text, flags=re.MULTILINE)
    assert block is not None, parameter
    inline = re.search(r"enum: \[(.*)\]", block[1])
    if inline is not None:
        return [value.strip() for value in inline[1].split(",")]
    listed = block[1].split("enum:\n", 1)[1]
    return re.findall(r"^\s+- (\S+)$", listed, flags=re.MULTILINE)


PRODCOM = "DS-059358_AT_10411200_2022_2023"
CUBES = [
    "apro_mk_cola_AT_2022_2023",
    "apro_cpnh1_AT_2022_2023",
    "ef_m_farmleg_AT_HLD_last_2",
    "unknown_code",
    PRODCOM,
    "DS-059358_unknown_code",
]


def raw(case: str) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(load_fixture(FIXTURES / f"{case}.json").response.body)
    return body


def cube(case: str) -> Cube:
    """The recorded answer ``case`` as a ``Cube``. The recorded body, handed to the model
    straight, is an input of the test, not an answer from Eurostat."""
    return parse(Cube, raw(case), source="eurostat", endpoint="getData")


@pytest.mark.parametrize("case", CUBES)
def test_cube_keeps_every_member(case: str) -> None:
    sent = raw(case)
    kept = cube(case).model_dump(mode="json")
    kept["class"] = kept.pop("class_")
    for member, value in sent.items():
        if member == "updated":
            assert datetime.fromisoformat(kept[member]) == datetime.fromisoformat(value)
        else:
            assert kept[member] == value, member
    assert all(kept[member] is None for member in kept.keys() - sent.keys()), (
        "a member the model has and the answer lacks is empty"
    )


def test_cube_mirrors_json_stat() -> None:
    milk = cube("apro_mk_cola_AT_2022_2023")
    assert (milk.version, milk.class_, milk.source) == ("2.0", "dataset", "ESTAT")
    assert milk.label == "Production of main cows' milk products - annual data"
    assert milk.updated is not None
    assert milk.updated.isoformat() == "2026-10-05T23:00:00+02:00"
    assert milk.id == ["freq", "milkitem", "dairyprod", "unit", "geo", "time"]
    assert milk.size == [1, 3, 10, 2, 1, 2]
    assert milk.dimension["milkitem"].label == "Item of milk"
    assert milk.dimension["milkitem"].category.index == {"PTEN": 0, "PRD": 1, "FAT": 2}
    assert milk.status == {"64": "|C", "65": "|C"}
    assert isinstance(milk.value, dict)
    assert len(milk.value) == 18
    assert milk.value["44"] == 0
    assert isinstance(milk.value["44"], int), "an integer stays an integer"
    assert isinstance(milk.value["40"], float)
    assert milk.extension is not None
    assert milk.extension["status"] == {"label": {"|C": "|confidential"}}


def test_cube_keeps_a_text_value_as_printed() -> None:
    """DS-059358's ``value`` holds numbers and, where the indicator is a unit or a flag,
    upstream's text: ``"KG"`` for QNTUNIT and ``":E"`` for SCQNTFLAG and SCVALFLAG.
    Cell 12 of size [1, 1, 1, 23, 2] is QNTUNIT (position 6) in 2022; cell 43 SCQNTFLAG
    (position 21) in 2023."""
    prodcom = cube(PRODCOM)
    sent = raw(PRODCOM)["value"]
    assert isinstance(prodcom.value, dict)
    assert prodcom.value == sent, "every value as upstream's JSON has it"
    assert prodcom.value["12"] == "KG"
    assert prodcom.value["43"] == ":E"
    assert isinstance(prodcom.value["6"], int), "an integer stays an integer"
    assert {type(value) for value in prodcom.value.values()} == {int, str}
    by_codes = {(o.codes["indicators"], o.codes["time"]): o for o in prodcom.observations()}
    unit = by_codes[("QNTUNIT", "2022")]
    assert (unit.value, unit.status) == ("KG", None)
    assert unit.labels["indicators"] == "Quantity unit"
    flag = by_codes[("SCQNTFLAG", "2023")]
    assert flag.value == ":E"
    assert flag.labels["indicators"] == "Sub-contracted production quantity flag"
    texts = [o for o in prodcom.observations() if isinstance(o.value, str)]
    assert len(texts) == sum(isinstance(value, str) for value in sent.values()) == 4
    dumped = unit.model_dump(mode="json")
    assert dumped["value"] == "KG", "text in the adapters' JSON too"


def test_empty_cube_has_no_status_member() -> None:
    empty = cube("unknown_code")
    assert empty.size[empty.id.index("geo")] == 0
    assert empty.value == {}
    assert empty.status is None
    assert list(empty.observations()) == []


def test_observations_read_every_cell_with_a_value_or_a_status() -> None:
    milk = cube("apro_mk_cola_AT_2022_2023")
    observations = list(milk.observations())
    assert isinstance(milk.value, dict)
    assert isinstance(milk.status, dict)
    assert len(observations) == len(milk.value.keys() | milk.status.keys()) == 20


def test_observation_codes_labels_and_value_of_known_cells() -> None:
    """Cell 40 of size [1, 3, 10, 2, 1, 2] is positions 0, 1, 0, 0, 0, 0 (strides 120,
    40, 4, 2, 2, 1); cell 64 is 0, 1, 6, 0, 0, 0 and carries a status only."""
    milk = cube("apro_mk_cola_AT_2022_2023")
    by_codes = {tuple(o.codes.values()): o for o in milk.observations()}
    assert by_codes[("A", "PRD", "D1110D", "THS_T", "AT", "2022")] == Observation(
        codes={
            "freq": "A",
            "milkitem": "PRD",
            "dairyprod": "D1110D",
            "unit": "THS_T",
            "geo": "AT",
            "time": "2022",
        },
        labels={
            "freq": "Annual",
            "milkitem": "Product obtained",
            "dairyprod": "Raw cows' milk delivered to dairies",
            "unit": "Thousand tonnes",
            "geo": "Austria",
            "time": "2022",
        },
        value=raw("apro_mk_cola_AT_2022_2023")["value"]["40"],
        status=None,
    )
    cream = by_codes[("A", "PRD", "D1200DME", "THS_T", "AT", "2022")]  # cell 44
    assert cream.value == 0
    assert isinstance(cream.value, int), "an integer stays an integer"
    confidential = by_codes[("A", "PRD", "D3200", "THS_T", "AT", "2022")]
    assert (confidential.value, confidential.status) == (None, "|C")
    assert confidential.labels["dairyprod"] == "Concentrated milk"


@pytest.mark.parametrize("case", CUBES)
def test_observations_come_in_cube_order(case: str) -> None:
    """Row-major over ``size``, the last dimension varying fastest: the positions of the
    cells yielded increase."""
    data = cube(case)
    positions = [
        tuple(data.dimension[name].category.codes().index(code) for name, code in o.codes.items())
        for o in data.observations()
    ]
    assert positions == sorted(positions)
    assert len(set(positions)) == len(positions)


def test_dense_value_reads_like_the_sparse_one() -> None:
    """``value`` in JSON-stat's dense array form reads as the sparse form that Eurostat
    serves. The cube built from a recording is an input of the test, not an answer from
    Eurostat."""
    sparse = raw("apro_mk_cola_AT_2022_2023")
    cells = 1
    for count in sparse["size"]:
        cells *= count
    dense = dict(sparse, value=[sparse["value"].get(str(i)) for i in range(cells)])
    assert list(parse(Cube, dense, source="eurostat", endpoint="getData").observations()) == list(
        cube("apro_mk_cola_AT_2022_2023").observations()
    )


def as_arrays(sent: dict[str, Any]) -> dict[str, Any]:
    """The cube ``sent`` with each ``category.index`` and its ``status`` in JSON-stat's array
    forms: the codes in order, and one status or ``None`` per cell (https://json-stat.org/format/,
    "index" and "status"). The cube built from a recording is an input of the test, not an
    answer from Eurostat."""
    cells = 1
    for count in sent["size"]:
        cells *= count
    dimension = {
        name: dict(
            item,
            category=dict(
                item["category"],
                index=sorted(item["category"]["index"], key=item["category"]["index"].get),
            ),
        )
        for name, item in sent["dimension"].items()
    }
    status = [(sent.get("status") or {}).get(str(cell)) for cell in range(cells)]
    return dict(sent, dimension=dimension, status=status)


@pytest.mark.parametrize("case", ["apro_mk_cola_AT_2022_2023", PRODCOM])
def test_index_and_status_as_arrays_read_like_the_objects(case: str) -> None:
    """JSON-stat's other forms of ``category.index``, the codes in order, and of ``status``,
    one per cell, read as Eurostat's objects do, each kept as sent. Eurostat was not seen to
    send them: the arrays are built from the recorded cube (https://github.com/xippios/sdk-eurostat/issues/48)."""
    sent = as_arrays(raw(case))
    arrays = parse(Cube, sent, source="eurostat", endpoint="getData")
    assert list(arrays.observations()) == list(cube(case).observations())
    first = arrays.id[1]
    assert arrays.dimension[first].category.index == sent["dimension"][first]["category"]["index"]
    assert arrays.status == sent["status"]
    kept = arrays.model_dump(mode="json")
    assert kept["status"] == sent["status"]
    assert kept["dimension"] == sent["dimension"]


def test_the_codes_of_a_dimension_come_in_their_order_in_either_form() -> None:
    """``Category.codes`` reads the codes by position from either form of ``index``."""
    milk = cube("apro_mk_cola_AT_2022_2023")
    arrays = parse(
        Cube, as_arrays(raw("apro_mk_cola_AT_2022_2023")), source="eurostat", endpoint="getData"
    )
    assert milk.dimension["milkitem"].category.codes() == ["PTEN", "PRD", "FAT"]
    assert arrays.dimension["milkitem"].category.codes() == ["PTEN", "PRD", "FAT"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda sent: dict(sent, status=sent["status"][:-1]),
            "status lists 119 cells, size gives 120",
        ),
        (
            lambda sent: dict(
                sent,
                dimension=dict(
                    sent["dimension"],
                    milkitem={
                        "label": "Item of milk",
                        "category": {"index": ["PTEN", "PRD", "PTEN"]},
                    },
                ),
            ),
            "dimension 'milkitem': category.index lists a code twice",
        ),
        (
            lambda sent: dict(
                sent,
                dimension=dict(
                    sent["dimension"],
                    milkitem={"label": "Item of milk", "category": {"index": ["PTEN", "PRD"]}},
                ),
            ),
            "dimension 'milkitem': category.index does not hold the positions 0 to 2 that size "
            "gives",
        ),
    ],
    ids=["status", "twice", "positions"],
)
def test_incoherent_arrays_are_refused(change: Any, message: str) -> None:
    """A cell or a code that the cube could not place is refused in the arrays, as in the
    objects. The cube built from the recorded one, one member changed, is an input of the
    test, not an answer from Eurostat."""
    broken = change(as_arrays(raw("apro_mk_cola_AT_2022_2023")))
    with pytest.raises(ValidationError) as refused:
        parse(Cube, broken, source="eurostat", endpoint="getData")
    assert str(refused.value) == (
        "eurostat getData: 1 validation error(s); first at <root> (value_error): "
        f"Value error, {message}"
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"size": [1, 3, 10, 2, 1]}, "id names 6 dimensions, size 5"),
        (
            {"size": [1, 3, 10, 2, 1, 3]},
            "dimension 'time': category.index does not hold the positions 0 to 2 that size gives",
        ),
        ({"value": {"120": 1.0}}, "cell index '120' is not one of the 120 cells"),
        ({"status": {"x": "|C"}}, "cell index 'x' is not one of the 120 cells"),
        ({"value": [1.0, 2.0]}, "value lists 2 cells, size gives 120"),
    ],
)
def test_incoherent_cube_is_refused(change: dict[str, Any], message: str) -> None:
    """Core's text names the first error's location, type and message, and chains no pydantic
    error, whose text would quote the input. The recorded cube with one member changed in
    memory is an input of the test, not an answer from Eurostat."""
    broken = dict(raw("apro_mk_cola_AT_2022_2023"), **change)
    with pytest.raises(ValidationError) as refused:
        parse(Cube, broken, source="eurostat", endpoint="getData")
    assert str(refused.value) == (
        "eurostat getData: 1 validation error(s); first at <root> (value_error): "
        f"Value error, {message}"
    )
    assert refused.value.__cause__ is None


def test_lang_holds_the_values_of_the_user_guide() -> None:
    """``Lang``, written by hand, holds the three values that api-statistics.md gives
    ``lang``, in its order, and ``get_data`` takes its default: "The Language parameter
    ("lang") can have only three values: "EN", "FR", and "DE". In case the parameter isn't
    specified, the default value "EN" is taken." (sdk-core ADR-0061, decision 12)."""
    page = (GUIDE / "api-statistics.md").read_text(encoding="utf-8")
    sentence = next(line for line in page.splitlines() if line.startswith("The Language parameter"))
    values = re.search(r"only three values: (.*?)\. ", sentence)
    default = re.search(r"the default value \W(\w+)\W is taken", sentence)
    assert values is not None
    assert default is not None
    assert [member.value for member in Lang] == re.findall(r"\W([A-Z]{2})\W", values[1])
    assert inspect.signature(tasks.get_data).parameters["lang"].default == default[1]


def test_geo_level_holds_the_values_of_the_user_guide() -> None:
    """``GeoLevel``, written by hand, holds the values of api-statistics.md's section "The
    geoLevel parameter", in its order, ``geoLevel= city`` with its space among them
    (sdk-core ADR-0061, decision 12)."""
    page = (GUIDE / "api-statistics.md").read_text(encoding="utf-8")
    section = page.split("### The geoLevel parameter\n", 1)[1].split("\n### ", 1)[0]
    documented = re.findall(r"^- \**geoLevel=\s*(\w+)", section, flags=re.MULTILINE)
    assert len(documented) == 6
    assert [member.value for member in GeoLevel] == documented


def test_leaf_type_holds_the_types_of_a_leaf_in_the_user_guide() -> None:
    """``LeafType``, written by hand, holds the types that toc.md's row "type (dataset,
    table, folder)" names but ``folder``, a branch of the tree and never a leaf, which the
    package does not list (sdk-core ADR-0061, decision 12)."""
    page = (GUIDE / "catalogue-api" / "toc.md").read_text(encoding="utf-8")
    row = next(line for line in page.splitlines() if line.startswith("| type ("))
    named = re.match(r"\| type \(([^)]*)\)", row)
    assert named is not None
    types = named[1].split(", ")
    assert "folder" in types
    assert [member.value for member in LeafType] == [kind for kind in types if kind != "folder"]


def comext_dataflows() -> tuple[dict[str, Any], DataflowCollection]:
    """The recorded list of the Comext base's dataflows, and the collection read from it. The
    recorded body, handed to the model straight, is an input of the test, not an answer from
    Eurostat."""
    body: dict[str, Any] = json.loads(
        load_fixture(FIXTURES.parent / "dataflow_query" / "comext_all.json").response.body
    )
    return body, parse(DataflowCollection, body, source="eurostat", endpoint="dataflowQuery")


def test_a_dataflow_keeps_its_own_names_and_values() -> None:
    """A dataflow of the Comext base as ``list_dataflows`` answers it: its ``id`` and
    ``label``, and the annotations it is found by under their types' names snake_cased, each
    value as the recorded answer prints it, ``DISSEMINATION_OBJECT_TYPE``'s title, ``ESMS_HTML``'s
    link and the times of ``UPDATE_DATA`` and ``UPDATE_STRUCTURE``, read with the zone
    Eurostat prints, the type that keeps all of it, so no text stands beside them
    (conventions §3; sdk-core ADR-0060, decisions 1 and 8)."""
    body, collection = comext_dataflows()
    assert collection.class_ == "collection"
    assert collection.updated == body["updated"]
    flows = collection.link.item
    assert len(flows) == len(body["link"]["item"])
    item = next(item for item in body["link"]["item"] if item["extension"]["id"] == "DS-045409")
    trade = next(flow for flow in flows if flow.extension.id == "DS-045409")
    record = trade.record()

    def printed(kind: str, member: str) -> str:
        value: str = next(
            annotation[member]
            for annotation in item["extension"]["annotation"]
            if annotation["type"] == kind
        )
        return value

    assert record.id == item["extension"]["id"] == "DS-045409"
    assert record.label == item["label"] == "EU trade since 1988 by HS2-4-6 and CN8"
    assert record.dissemination_object_type == printed("DISSEMINATION_OBJECT_TYPE", "title")
    assert record.dissemination_object_type == "DATASET", "as printed, not lower-cased"
    updated = datetime.fromisoformat(printed("UPDATE_DATA", "date"))
    modified = datetime.fromisoformat(printed("UPDATE_STRUCTURE", "date"))
    assert record.update_data == updated
    assert record.update_data is not None
    assert record.update_data.utcoffset() == updated.utcoffset() is not None
    assert record.update_structure == modified
    assert record.esms_html == printed("ESMS_HTML", "href")
    assert record.model_dump(mode="json")["update_data"] == updated.isoformat()
    assert trade.annotation("NO_SUCH_ANNOTATION") is None


def test_a_dataflow_dumps_as_eurostat_sent_it() -> None:
    """Each dataflow of the answer, dumped under upstream's names, is the item that
    Eurostat sent, once the members it did not send are dropped."""
    body, collection = comext_dataflows()
    dumped = [flow.dump_upstream() for flow in collection.link.item]
    assert [item["extension"]["id"] for item in dumped] == [
        item["extension"]["id"] for item in body["link"]["item"]
    ]
    first = body["link"]["item"][0]
    assert dumped[0]["label"] == first["label"]
    assert dumped[0]["extension"]["datastructure"] == first["extension"]["datastructure"]


@pytest.mark.parametrize(
    ("printed", "read"),
    [
        ("02.10.2026", date(2026, 10, 2)),
        ("2026-10-02", date(2026, 10, 2)),
    ],
)
def test_a_dataset_reads_each_last_update_as_a_date(printed: str, read: date) -> None:
    """A leaf's day, printed day first or in ISO, is a ``date``, and reads back from its
    dump. The record in memory is an input of the test, not an answer from Eurostat."""
    dataset = Dataset.model_validate(
        {
            "code": "x",
            "type": "dataset",
            "title": "x",
            "path": "",
            "lastUpdate": printed,
            "lastModified": printed,
        }
    )
    assert dataset.last_update == read
    assert type(dataset.last_update) is date
    assert "update_data" not in dataset.model_dump(), "a leaf prints no time of a dataflow"
    again = Dataset.model_validate(dataset.dump_upstream())
    assert again == dataset
    assert type(again.last_modified) is date


def test_a_dataset_of_an_earlier_release_reads_without_the_added_fields() -> None:
    """A leaf's record that a caller kept from 0.5.0 has no short description, no folder and
    no source, and reads as before, each ``None``, its dump the keys it had and the three
    after them (sdk-core ``docs/conventions.md`` §12: an added field is a patch). The record
    in memory is an input of the test, not an answer from Eurostat."""
    record = {
        "code": "x",
        "type": "table",
        "title": "x",
        "path": "y",
        "lastUpdate": "2026-10-02",
        "lastModified": "2026-10-02",
        "dataStart": None,
        "dataEnd": None,
        "values": None,
        "metadata_html": None,
    }
    dataset = Dataset.model_validate(record)
    assert (dataset.short_description, dataset.folder, dataset.source) == (None, None, None)
    added = {"shortDescription": None, "folder": None, "source": None}
    assert list(dataset.dump_upstream().items()) == list((record | added).items())


def test_a_comext_dataflow_keeps_its_times_with_their_zone() -> None:
    """``UPDATE_DATA`` and ``UPDATE_STRUCTURE``, printed with a zone without a colon, are
    times with that zone, midnight included, and read back from the dump. The record in
    memory is an input of the test, not an answer from Eurostat."""
    record = ComextDataflow.model_validate(
        {
            "id": "DS-x",
            "label": "x",
            "dissemination_object_type": "DATASET",
            "update_data": "2026-11-13T11:00:00+0100",
            "update_structure": "2026-11-13T00:00:00+0100",
        }
    )
    assert record.update_data == datetime.fromisoformat("2026-11-13T11:00:00+01:00")
    assert record.update_structure == datetime.fromisoformat("2026-11-13T00:00:00+01:00")
    assert record.update_data is not None
    assert record.update_data.utcoffset() is not None
    assert record.esms_html is None
    again = ComextDataflow.model_validate(record.dump_upstream())
    assert again == record


def test_data_format_holds_every_form_of_the_user_guide() -> None:
    """``DataFormat``, written by hand, holds the values of data-query.md's row "format", in
    its order, so a caller can set each (conventions §2; sdk-core ADR-0061, decision 12).
    Eurostat's default form, SDMX-ML 2.1 Generic, has no value: ``download_dataset`` sends
    none by default, ``None``, for it (sdk-core ADR-0060, decision 8)."""
    row = data_query_row("format")
    documented = re.findall(r"\*\*([\w.-]+)\*\* for ", row)
    assert documented == ["SDMX_2.1_STRUCTURED", "SDMX-CSV", "JSON", "TSV"]
    assert [member.value for member in DataFormat] == documented
    assert "other format than SDMX-ML 2.1 Generic, which is supported by default" in row
    assert inspect.signature(tasks.download_dataset).parameters["format"].default is None


def test_detail_holds_the_values_of_the_open_api_document() -> None:
    """``Detail``, written by hand, holds the values of the data query's ``detail`` in the
    Open API document, in its order, its default ``full`` among them, and data-query.md's
    table lists the others (sdk-core ADR-0061, decision 12)."""
    assert [member.value for member in Detail] == open_api_values("detail")
    documented = re.findall(r"\*\*(\w+)\*\* for each series", data_query_row("detail"))
    assert documented == [member.value for member in Detail if member is not Detail.FULL]


def test_return_data_holds_the_values_of_the_user_guide() -> None:
    """``ReturnData``, written by hand, holds the values of data-query.md's row
    "returnData", in its order (sdk-core ADR-0061, decision 12)."""
    documented = re.findall(r"<br>([A-Z_]+) ", data_query_row("returnData"))
    assert [member.value for member in ReturnData] == documented


def test_label_holds_the_values_of_the_open_api_document() -> None:
    """``Label``, written by hand, holds the values that the Open API document gives the
    data query's ``labels``, in its order, for the parameter that the SDMX 2.1 WADL names
    ``label`` (sdk-core ADR-0061, decision 12)."""
    assert [member.value for member in Label] == open_api_values("labels")
