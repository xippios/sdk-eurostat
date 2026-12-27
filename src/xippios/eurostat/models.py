"""Pydantic models mirroring upstream's payloads, one ``UpstreamModel`` per object.

Conventions §3 and ``/add-endpoint`` give the rules.

The Statistics API answers with one JSON-stat 2.0 dataset (https://json-stat.org/format/,
cited, not snapshotted), which ``Cube`` mirrors member by member as Eurostat serves it
(``docs/upstream/user-guide/api-getting-started/api.md``, "Understanding response
metadata"; the sample ``docs/upstream/samples/apro_mk_cola-json-stat.json``). A cube is a
list of dimensions (``id``, ``size``), each with its categories, Eurostat's codes, in
order (``dimension``), and one cell for every combination of codes; ``value`` and
``status`` hold the cells that have one, keyed by the cell's index. ``Observation`` is one
cell read out of a cube with its codes and labels (``Cube.observations``); nothing in it
is computed beyond that reading. No dataframe type (sdk-core ADR-0002, sdk-core ADR-0028).

The lists have models of their own. ``Dataset`` is one leaf of the Catalogue
API's table of contents (``catalogue/toc/xml``,
``docs/upstream/user-guide/api-detailed-guidelines/catalogue-api/toc.md``) and ``Folder``
one folder of its tree,
``ComextDataflow`` one DS- dataset of the Comext base, which that table does not hold, read
from its dataflow under the dataflow's own names, and ``Code`` one code of an SDMX
codelist; they are what the list tasks return. ``Codelist`` mirrors the SDMX 2.1
API's codelist answer in JSON-stat
(``sdmx/2.1/codelist/{agencyID}/{resourceID}?format=JSON``,
``docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/structure-queries.md``), which
``list_codes`` and the refresh script read; the TOC's XML is parsed in that script alone
(decision D1 of https://github.com/xippios/sdk-eurostat/pull/6). ``DataflowCollection``
mirrors the same API's list of dataflows in JSON
(``sdmx/2.1/dataflow/ESTAT/all?format=JSON``), the Comext base's list of its datasets;
``scripts/refresh_reference.py`` packages the leaves, the folders, the codes and the
dataflows, and
``Dataflow.record`` reads a dataflow as a ``ComextDataflow``.

A dataset's structure comes in SDMX-ML alone (ADR-0001): the ``Sdmx*`` models mirror the
elements of a structure message that ``_sdmx_ml.read_structure`` reads, the dataflow,
its data structure, codelists, concept schemes and content constraint, the category schemes
and the categorisations, under SDMX-ML's names snake_cased. ``DatasetStructure``,
``DatasetDimension`` and ``DatasetCode`` are what
``get_dataset_structure`` and ``list_dataset_codes`` return: the dataflow's annotations
under their own names and the dimensions and codes read out of the answer, ``label`` the
name in the language asked, as Eurostat's JSON forms call it. Eurostat's navigation tree comes
in the same message, as category schemes and as the categorisations that place datasets in
them: ``SchemeCategory`` and ``Categorisation`` are what ``scripts/refresh_reference.py``
reads out of them for the packaged copies, and what ``list_categories`` and
``list_categorisations`` return, ``label`` the English name.

``SdmxCsvRow`` is one row of an SDMX-CSV 1.0 file, the SDMX 2.1 API's
``format=SDMX-CSV`` answer that ``download_dataset`` writes to disk and
``parse.parse_sdmx_csv`` reads (the user guide's ``sdmx2-1/data-query.md`` and the
sample ``docs/upstream/samples/apro_mk_cola-sdmx-csv.csv``): one observation, its
columns under their headers snake_cased, the dimensions and the other attributes kept
by their column names (sdk-core ADR-0020 decision 2).

A value that Eurostat prints as text and that may be no number, a row's ``OBS_VALUE``,
stays the text under upstream's name with its reading beside it, ``obs_value_number``
(sdk-core ADR-0060, decisions 1 and 7). A date or a time that Eurostat prints is read
into the type that keeps all that it sends, naive where it states no zone, with no text
beside it (https://github.com/xippios/sdk-usda-esr/issues/60, part 3): a leaf's
``lastUpdate`` and ``lastModified``, ``TOC_DATE``, and a row's ``LAST UPDATE``,
``LAST_UPDATE``, both printed day first. A Comext dataflow's last data update and structure
change are times with the zone that it prints, ``"2026-11-13T11:00:00+0100"``, and are read
so.
"""

import math
from collections.abc import Iterator, Mapping
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Self

from pydantic import Field, ValidationInfo, computed_field, field_validator, model_validator
from xippios.core import UpstreamModel, parse_decimal

__all__ = [
    "Annotation",
    "Categorisation",
    "Category",
    "Code",
    "Codelist",
    "CodelistCategory",
    "CodelistExtension",
    "ComextDataflow",
    "Cube",
    "DataFormat",
    "DataStructureRef",
    "Dataflow",
    "DataflowCollection",
    "DataflowExtension",
    "DataflowLink",
    "Dataset",
    "DatasetCode",
    "DatasetDimension",
    "DatasetStructure",
    "Detail",
    "Dimension",
    "Folder",
    "GeoLevel",
    "Label",
    "Lang",
    "LeafType",
    "Observation",
    "ReturnData",
    "SchemeCategory",
    "SdmxAnnotation",
    "SdmxCategorisation",
    "SdmxCategory",
    "SdmxCategoryRef",
    "SdmxCategoryScheme",
    "SdmxCode",
    "SdmxCodelist",
    "SdmxConcept",
    "SdmxConceptScheme",
    "SdmxContentConstraint",
    "SdmxCsvRow",
    "SdmxDataStructure",
    "SdmxDataflow",
    "SdmxDimension",
    "SdmxRef",
    "SdmxStructure",
]

TOC_DATE = "%d.%m.%Y"
"""How the table of contents prints a leaf's ``lastUpdate`` and ``lastModified``:
``"02.10.2026"``, day first, the order that a day past 12 fixes, as in ``"17.11.2026"`` of
the sample ``tests/fixtures/files/toc/ai.xml``."""

LAST_UPDATE = "%d/%m/%y %H:%M:%S"
"""How SDMX-CSV prints ``LAST UPDATE``: ``"05/11/26 11:00:00"``, day first, no zone.

The order is fixed by the snapshot's samples of one dataset on each base, each its
JSON-stat ``updated`` beside its SDMX-CSV ``LAST UPDATE``: apro_mk_cola's
``"2026-11-05T11:00:00+0100"`` is ``"05/11/26 11:00:00"``
(``docs/upstream/samples/apro_mk_cola-json-stat.json``,
``docs/upstream/samples/apro_mk_cola-sdmx-csv.csv``), the same time without its zone, and
the Comext base's DS-059358 ``"2026-10-20T11:00:00+0200"`` is ``"20/10/26 11:00:00"``
(``docs/upstream/samples/DS-059358-sdmx-csv.csv``), whose day cannot be read as a
month."""


# Lang and GeoLevel are written by hand from
# docs/upstream/user-guide/api-detailed-guidelines/api-statistics.md, since no endpoint
# lists them, and the package renders no enumeration from its packaged lists. The adapters
# publish each docstring as the schema's description.


class Lang(StrEnum):
    """The language of the labels: "EN" (English, the default), "FR" or "DE".

    "The Language parameter ("lang") can have only three values: "EN", "FR", and "DE".
    In case the parameter isn't specified, the default value "EN" is taken."
    """

    EN = "EN"
    """English, the default."""
    FR = "FR"
    """French."""
    DE = "DE"
    """German."""


class GeoLevel(StrEnum):
    """Geo codes by their level: "aggregate", "country", "nuts1", "nuts2", "nuts3", "city".

    aggregate: European aggregates based on a white list - EU15, EU25, EU27_2007,
    EU27_2019, EU28, EA19, etc. country: any country code (EU Member States, or EFTA, or
    Candidate Countries or other countries) - any 2 digits - i.e. FR. nuts1: NUTS code
    level 1: major socio-economic regions - 3 digits - i.e. FR4. nuts2: NUTS code level 2:
    basic regions for the application of regional policies - 4 digits - i.e. FR41. nuts3:
    NUTS code level 3: small regions for specific diagnoses - 5 digits - i.e. FR413. city:
    code at city level - 7 digits - i.e. DE_DEL1 (Karlsruhe). "The "geo" dimension
    parameter filter and the "geoLevel" parameter are mutually exclusive."
    """

    AGGREGATE = "aggregate"
    """European aggregates based on a white list - EU15, EU25, EU27_2007, EU27_2019, EU28,
    EA19, etc."""
    COUNTRY = "country"
    """Any country code (EU Member States, or EFTA, or Candidate Countries or other
    countries) - any 2 digits - i.e. FR."""
    NUTS1 = "nuts1"
    """NUTS code level 1: major socio-economic regions - 3 digits - i.e. FR4."""
    NUTS2 = "nuts2"
    """NUTS code level 2: basic regions for the application of regional policies - 4
    digits - i.e. FR41."""
    NUTS3 = "nuts3"
    """NUTS code level 3: small regions for specific diagnoses - 5 digits - i.e. FR413."""
    CITY = "city"
    """Code at city level - 7 digits - i.e. DE_DEL1 (Karlsruhe)."""


class DataFormat(StrEnum):
    """The form of a downloaded file: "SDMX_2.1_STRUCTURED", "SDMX-CSV", "JSON" or "TSV".

    The values that the user guide gives a data query's ``format``, "To get responses in
    other format than SDMX-ML 2.1 Generic, which is supported by default"
    (``sdmx2-1/data-query.md``): no member stands for that default, which a download takes
    with no ``format``.
    """

    SDMX_2_1_STRUCTURED = "SDMX_2.1_STRUCTURED"
    """SDMX-ML 2.1 Structure Specific Data, written as Eurostat sends it."""
    SDMX_CSV = "SDMX-CSV"
    """SDMX-CSV 1.0 flat format, one row per observation, read by ``parse_sdmx_csv``."""
    JSON = "JSON"
    """JSON-stat, one dataset, read by ``parse_json_stat``."""
    TSV = "TSV"
    """Tab Separated Value, written as Eurostat sends it."""


class Detail(StrEnum):
    """How much of each series a download holds: "full", "dataonly", "serieskeysonly", "nodata".

    The values of a data query's ``detail`` in the snapshot's Open API document, its default
    ``full`` among them (``docs/upstream/api/sdmx-rest.yaml``), and in the user guide's table
    beside it, which leaves ``full`` out (``sdmx2-1/data-query.md``).
    """

    FULL = "full"
    """All data and documentation, Eurostat's default."""
    DATAONLY = "dataonly"
    """For each series, only the observations are returned, no attributes are returned."""
    SERIESKEYSONLY = "serieskeysonly"
    """For each series, only the series key are returned, no data or attributes are
    returned."""
    NODATA = "nodata"
    """For each series, only the series level attributes are returned."""


class ReturnData(StrEnum):
    """Which series a download holds: "ALL" or "DATA_ONLY", Eurostat's default.

    The values of a data query's ``returnData``, "Only available for the TSV and SDMX-CSV
    formats" (``sdmx2-1/data-query.md``).
    """

    ALL = "ALL"
    """All time-series are returned in the output, including the ones having no data / flag."""
    DATA_ONLY = "DATA_ONLY"
    """Only the time-series for which data or flag exists are returned in the output."""


class Label(StrEnum):
    """What a download's cell of a dimension or attribute holds: "id", "name" or "both".

    The values that the snapshot's Open API document gives the data query's ``labels``,
    "Only available for the SDMX CSV format" (``docs/upstream/api/sdmx-rest.yaml``), for
    the parameter that the SDMX 2.1 WADL names ``label`` (``docs/upstream/api/sdmx-rest.wadl``).
    """

    ID = "id"
    """One column for each dimension or attribute, holding the code, Eurostat's default."""
    NAME = "name"
    """One column for each dimension or attribute, holding the localized name."""
    BOTH = "both"
    """The code and the localized name, which the Open API document puts in two columns:
    Eurostat writes them in one cell of each dimension, joined by a colon, and an attribute
    as its code (``docs/upstream/OBSERVED.md``, "A data query with `label=both` writes a code
    and its name in one column")."""


class Category(UpstreamModel):
    """``dimension.<code>.category``: the dimension's codes, their positions and labels.

    Attributes:
        index: Each code's position in the dimension, from 0, e.g.
            ``{"PTEN": 0, "PRD": 1, "FAT": 2}``, as Eurostat sends it; JSON-stat's other
            form, the codes in order (``["PTEN", "PRD", "FAT"]``), is read too and kept as
            sent (https://json-stat.org/format/, "index").
        label: Each code's label, e.g. ``{"PRD": "Product obtained"}``; ``None`` when
            upstream sends none.
    """

    index: dict[str, int] | list[str]
    label: dict[str, str] | None = None

    def codes(self) -> list[str]:
        """The codes in the order of their positions, from either form of ``index``."""
        index = self.index
        return list(index) if isinstance(index, list) else sorted(index, key=index.__getitem__)


class Dimension(UpstreamModel):
    """``dimension.<code>``: one dimension of a cube.

    Attributes:
        label: The dimension's label, e.g. ``"Item of milk"``.
        category: Its codes, their positions and labels.
    """

    label: str | None = None
    category: Category


class Observation(UpstreamModel):
    """One cell of a cube: its code and label on every dimension, its value and status.

    Read out of a ``Cube`` by ``Cube.observations``; no upstream object of its own.

    Attributes:
        codes: The cell's code on each dimension, in the cube's dimension order, e.g.
            ``{"freq": "A", "milkitem": "PRD", "dairyprod": "D1110D", "unit": "THS_T",
            "geo": "AT", "time": "2022"}``.
        labels: The label of each of those codes, e.g. ``{"freq": "Annual", ...,
            "geo": "Austria", "time": "2022"}``; ``None`` where upstream gives none.
        value: The cell's value as upstream's JSON has it: a number, an ``int`` for an
            integer (``110780``) and a ``float`` otherwise (``3247.05``), or the text
            upstream prints in place of one, e.g. ``"KG"`` or ``":E"``, since the
            ``indicators`` dimension of Prodcom's datasets (``DS-059358``) carries units
            and flags among its measures (``QNTUNIT``, ``SCQNTFLAG``; the sample
            ``docs/upstream/samples/DS-059358-json-stat.json``); ``None`` when the cell
            carries a status only (a confidential value, say).
        status: The cell's status as upstream writes it, e.g. ``"|C"`` or ``"n"``;
            ``None`` when it has none. The cube's ``extension["status"]["label"]`` names
            them (``"|C"``: ``"|confidential"``).
    """

    codes: dict[str, str]
    labels: dict[str, str | None]
    value: int | float | str | None
    status: str | None


def _cells[T](cells: Mapping[str, T | None] | list[T | None]) -> dict[int, T]:
    """The cells of ``value`` or ``status`` that hold something, by their index.

    From the sparse object, keyed by the index as printed, or from the dense array, one
    entry per cell; ``None`` is a JSON-stat null in either.
    """
    if isinstance(cells, list):
        return {cell: item for cell, item in enumerate(cells) if item is not None}
    return {int(key): item for key, item in cells.items() if item is not None}


class Cube(UpstreamModel):
    """A JSON-stat 2.0 dataset as the Statistics API serves it.

    Every member upstream sends is kept, under its own name (``class`` as ``class_``).
    A cell's index counts row-major over ``size``, the last dimension varying fastest:
    with ``size`` ``[1, 3, 10, 2, 1, 2]``, cell 40 is position 0, 1, 0, 0, 0, 0. A cell
    absent from ``value`` is a JSON-stat null. A code that matches nothing in a filter
    gives a dimension of size 0 and an empty ``value``: an empty cube, which the model
    reads and ``get_data`` answers with ``NotFoundError``.

    Attributes:
        version: The JSON-stat version, ``"2.0"``.
        class_: The JSON-stat class, ``"dataset"``; upstream's ``class``.
        label: The dataset's title, e.g. ``"Production of main cows' milk products -
            annual data"``.
        source: The producer, ``"ESTAT"``.
        updated: The dataset's last update, with the zone upstream prints, e.g.
            2026-10-05 23:00 +02:00 for upstream's ``"2026-10-05T23:00:00+0200"``; naive
            if upstream prints none.
        value: The cells that have a value, by cell index as upstream prints it, each
            value as upstream's JSON has it, an integer staying an ``int``, e.g.
            ``{"40": 3247.05, "44": 0}``, and a text staying a ``str``, e.g. ``{"12":
            "KG", "43": ":E"}`` in Prodcom's ``DS-059358``, whose ``indicators``
            dimension carries units and flags among its measures; JSON-stat's dense form,
            one entry per cell with ``None`` for a null, is read too.
        status: The cells that have a status, by cell index, e.g. ``{"64": "|C"}``;
            ``None`` when upstream sends no ``status`` member (the empty cube). JSON-stat's
            dense form, one entry per cell with ``None`` where a cell has none, is read
            too and kept as sent (https://json-stat.org/format/, "status").
        id: The dimension codes in order, e.g. ``["freq", "milkitem", "dairyprod",
            "unit", "geo", "time"]``.
        size: The number of codes of each dimension, in the same order, e.g.
            ``[1, 3, 10, 2, 1, 2]``.
        dimension: Each dimension by its code.
        extension: Eurostat's additions as sent, unmodelled: ``annotation`` (the
            dataset's update and dissemination times, ``OBS_COUNT`` and the like),
            ``status.label`` (what each status means), ``positions-with-no-data``,
            ``datastructure`` and others.
    """

    version: str
    class_: str = Field(validation_alias="class")
    label: str | None = None
    source: str | None = None
    updated: datetime | None = None
    value: dict[str, int | float | str | None] | list[int | float | str | None]
    status: dict[str, str] | list[str | None] | None = None
    id: list[str]
    size: list[int]
    dimension: dict[str, Dimension]
    extension: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        """Refuse a cube whose cells could not be read: ``id``, ``size`` and the indexes agree."""
        if len(self.id) != len(self.size):
            raise ValueError(f"id names {len(self.id)} dimensions, size {len(self.size)}")
        for code, count in zip(self.id, self.size, strict=True):
            dimension = self.dimension.get(code)
            if dimension is None:
                raise ValueError(f"dimension {code!r} is named in id but not described")
            index = dimension.category.index
            if isinstance(index, list) and len(set(index)) != len(index):
                raise ValueError(f"dimension {code!r}: category.index lists a code twice")
            positions = list(range(len(index))) if isinstance(index, list) else index.values()
            if sorted(positions) != list(range(count)):
                raise ValueError(
                    f"dimension {code!r}: category.index does not hold the positions 0 to "
                    f"{count - 1} that size gives"
                )
        cells = math.prod(self.size)
        keys: set[str] = set()
        for member, cell_map in (("value", self.value), ("status", self.status)):
            if isinstance(cell_map, list):
                if len(cell_map) != cells:
                    raise ValueError(f"{member} lists {len(cell_map)} cells, size gives {cells}")
            elif cell_map is not None:
                keys |= set(cell_map)
        for key in keys:
            if not (key.isascii() and key.isdigit()) or int(key) >= cells:
                raise ValueError(f"cell index {key!r} is not one of the {cells} cells")
        return self

    def observations(self) -> Iterator[Observation]:
        """One ``Observation`` per cell that has a value or a status, in cube order.

        Cells absent from ``value`` and ``status`` are JSON-stat nulls and are not
        yielded; a cell with a status and no value is, with ``value`` ``None``. The
        cube keeps everything, so nothing is lost.
        """
        valued: dict[int, int | float | str] = _cells(self.value)
        flagged: dict[int, str] = {} if self.status is None else _cells(self.status)
        codes: list[list[str]] = []
        labels: list[dict[str, str]] = []
        for name in self.id:
            category = self.dimension[name].category
            codes.append(category.codes())
            labels.append(category.label or {})
        strides = [math.prod(self.size[k + 1 :]) for k in range(len(self.size))]
        for cell in sorted(valued.keys() | flagged.keys()):
            at = [
                codes[k][(cell // stride) % count]
                for k, (stride, count) in enumerate(zip(strides, self.size, strict=True))
            ]
            yield Observation(
                codes=dict(zip(self.id, at, strict=True)),
                labels={
                    name: labels[k].get(code)
                    for k, (name, code) in enumerate(zip(self.id, at, strict=True))
                },
                value=valued.get(cell),
                status=flagged.get(cell),
            )


class LeafType(StrEnum):
    """What a leaf of the table of contents is: "dataset" or "table".

    The TOC's "type (dataset, table, folder)": "Dataset: i.e. an "open dataset"",
    "Table: i.e. a "pre-defined table"", "Folder: i.e. a "section" or "chapter"". A folder
    is a ``branch`` of the tree, never a ``leaf``, and a record of its own, ``Folder``.
    """

    DATASET = "dataset"
    """An open dataset."""
    TABLE = "table"
    """A pre-defined table."""


class Dataset(UpstreamModel):
    """One leaf of Eurostat's table of contents: a dataset or a pre-defined table.

    A leaf's elements as the TOC's XML prints them, the English title, short description and
    source only, plus the folders it sits in. A code classified at several places of the navigation
    tree is one leaf per place, each with its own ``path``; the TOC also lists a few leaves
    twice under one folder, which are packaged twice, as listed. A DS- dataset of the Comext
    base, which the table of contents does not hold, is a ``ComextDataflow``.

    Attributes:
        code: The leaf's code, e.g. ``"apro_mk_cola"``.
        type: ``"dataset"`` or ``"table"``; upstream's ``type`` attribute of the leaf.
        title: The English title, e.g. ``"Production of main cows' milk products - annual
            data"``.
        path: The English titles of the folders above the leaf, from the top of the
            tree, joined with ``" > "``, e.g. ``"Database by themes > Agriculture,
            forestry and fisheries > Agriculture > Animal production > Milk and milk
            products"``; a table listed under a dataset ends with that dataset's title.
            The package's reading of the tree's nesting, nothing else.
        last_update: The last update of the data, a date, e.g. 2026-10-02 for upstream's
            ``"02.10.2026"``, printed day first; upstream's ``lastUpdate``.
        last_modified: The last change of the structure, a date, e.g. 2026-10-02 for
            ``"02.10.2026"``; upstream's ``lastModified``.
        data_start: The oldest period as printed, e.g. ``"1991-Q1"`` or ``"2000"``;
            ``None`` where the TOC prints none. Upstream's ``dataStart``.
        data_end: The most recent period as printed, e.g. ``"2026-Q2"``; ``None`` where
            the TOC prints none. Upstream's ``dataEnd``.
        values: The number of values the dataset holds, e.g. ``314789``; ``None`` where
            the TOC prints none (``docs/upstream/OBSERVED.md``, "A leaf may print its
            number of values empty"). Upstream's ``values``.
        metadata_html: The page that explains the dataset, its reference metadata, e.g.
            ``"https://ec.europa.eu/eurostat/cache/metadata/en/apro_anip_esms.htm"``: the
            leaf's ``metadata`` element in the ``html`` format, the guide's "reference
            metadata (ESMS) access via url"; ``None`` where Eurostat gives none
            (https://github.com/xippios/sdk-eurostat/issues/40).
        short_description: The English text that says what the leaf shows, e.g. ``"Total raw
            milk production on farms from cows, ewes, goats and buffaloes. ..."``, as
            printed, so with the HTML tags and entities that some hold; ``None`` where
            Eurostat prints none, as on every dataset (``docs/upstream/OBSERVED.md``, "A
            leaf's short description is a table's, in plain text or HTML"). Upstream's
            ``shortDescription``.
        folder: The code of the folder the leaf stands in, a ``Folder``'s ``code``, e.g.
            ``"apro_mk"``: the nearest folder above it, so a table listed under a dataset
            has that dataset's folder. The package's reading of the tree's nesting, as
            ``path`` is.
        source: The institution that Eurostat names for the data, in English and as printed:
            ``"Eurostat"`` on most leaves, another one on the others, e.g. ``"European
            Environment Agency (EEA)"``, and one text where it names several, Eurostat among
            them or not; ``None`` where it prints none. The package judges no dataset's reuse
            by it (``docs/upstream/OBSERVED.md``, "A leaf names its source and no
            sub-title"). Upstream's ``source``.
    """

    code: str
    type: LeafType
    title: str
    path: str
    last_update: date = Field(validation_alias="lastUpdate")
    last_modified: date = Field(validation_alias="lastModified")
    data_start: str | None = Field(default=None, validation_alias="dataStart")
    data_end: str | None = Field(default=None, validation_alias="dataEnd")
    values: int | None = None
    metadata_html: str | None = None
    short_description: str | None = Field(default=None, validation_alias="shortDescription")
    folder: str | None = None
    source: str | None = None

    @field_validator("last_update", "last_modified", mode="before")
    @classmethod
    def _printed_day_first(cls, value: object) -> object:
        """The table of contents' print, ``"02.10.2026"``, as a date, ``TOC_DATE``.

        Any other value is left to pydantic, which reads an ISO date, ``"2026-10-02"``: the
        form ``dump_upstream`` writes a ``date`` in, so a refresh packages a leaf so and the
        package reads it back.
        """
        if not isinstance(value, str):
            return value
        try:
            return datetime.strptime(value, TOC_DATE).date()
        except ValueError:
            return value


class Folder(UpstreamModel):
    """One folder of Eurostat's table of contents, a ``branch`` of its navigation tree.

    A folder's elements as the TOC's XML prints them, the English title only, plus the folder
    it stands in. A folder that Eurostat lists at several places of the tree is one record per
    place, as a leaf is, so a folder below it repeats with the same three values
    (https://github.com/xippios/sdk-eurostat/issues/154).

    Attributes:
        code: The folder's code, which each leaf in it names as its ``folder``, e.g.
            ``"apro_mk"``.
        title: The English title, e.g. ``"Milk and milk products"``.
        parent: The code of the folder above it, e.g. ``"apro_anip"``; ``None`` for a folder
            at the top of the tree. The package's reading of the tree's nesting.
    """

    code: str
    title: str
    parent: str | None = None


class Code(UpstreamModel):
    """One code of a codelist with its label.

    Attributes:
        code: The code, as a dimension filter takes it, e.g. ``"AT"``.
        label: Its label in the language asked for, English by default, e.g. ``"Austria"``;
            ``None`` when upstream gives none.
    """

    code: str
    label: str | None = None


class Annotation(UpstreamModel):
    """One annotation of an answer's ``extension.annotation``: a codelist's or a dataflow's.

    Attributes:
        type: What it says, e.g. ``"LAST_UPDATED"``, ``"IS_STANDARD_CODE_LIST"`` or a
            dataflow's ``"UPDATE_DATA"``.
        title: Its value, e.g. ``"2026-03-25T23:00:00+0100"`` or a dataflow's
            ``"DATASET"``; ``None`` when absent.
        date: A dataflow's time as printed, e.g. ``"2026-11-13T11:00:00+0100"``; ``None``
            when absent.
        href: A dataflow's link, e.g. ``ESMS_HTML``'s page; ``None`` when absent.
        text: Its text, e.g. ``"Standard code list"``; ``None`` when absent.
    """

    type: str
    title: str | None = None
    date: str | None = None
    href: str | None = None
    text: str | None = None


class CodelistExtension(UpstreamModel):
    """Eurostat's ``extension`` of a codelist answer, the members the package reads.

    ``code-annotation``, the notes on single codes, is not read.

    Attributes:
        lang: The labels' language, e.g. ``"EN"``.
        id: The codelist's id, e.g. ``"GEO"``.
        version: The codelist's version, e.g. ``"28.0"``.
        annotation: The codelist's annotations, ``LAST_UPDATED`` among them.
    """

    lang: str | None = None
    id: str
    version: str
    annotation: list[Annotation] = Field(default_factory=list)


class CodelistCategory(UpstreamModel):
    """``category`` of a codelist answer: its codes in order and their labels.

    Attributes:
        index: The codes in order, e.g. ``["EUR", "EU", ...]``; JSON-stat's other form, a
            code to its position (``{"EUR": 0, ...}``), is read too.
        label: Each code's label, e.g. ``{"AT": "Austria"}``; ``None`` when upstream
            sends none.
    """

    index: list[str] | dict[str, int]
    label: dict[str, str] | None = None


class Codelist(UpstreamModel):
    """A codelist as the SDMX 2.1 API serves it in JSON-stat: one JSON-stat dimension.

    Attributes:
        version: The JSON-stat version, ``"2.0"``.
        class_: The JSON-stat class, ``"dimension"``; upstream's ``class``.
        source: The maintainer, ``"ESTAT"``.
        label: The codelist's name, e.g. ``"Geopolitical entity (reporting)"``.
        category: Its codes and their labels.
        extension: Eurostat's id, version and annotations of the codelist.
    """

    version: str
    class_: str = Field(validation_alias="class")
    source: str | None = None
    label: str | None = None
    category: CodelistCategory
    extension: CodelistExtension

    @model_validator(mode="after")
    def _last_updated_reads(self) -> Self:
        """Refuse a ``LAST_UPDATED`` that is no time, so that core's parse says so."""
        _ = self.last_updated
        return self

    @property
    def last_updated(self) -> datetime | None:
        """The ``LAST_UPDATED`` annotation as a time, with the zone Eurostat prints.

        E.g. 2026-11-25 23:00 +01:00 for ``"2026-11-25T23:00:00+0100"``; ``None`` for a
        codelist without one (CXT_EU_FLUX).
        """
        text = self.annotation("LAST_UPDATED")
        return None if text is None else datetime.fromisoformat(text)

    def codes(self) -> list[Code]:
        """The codes in the codelist's order, each with its label."""
        index = self.category.index
        ordered = index if isinstance(index, list) else sorted(index, key=index.__getitem__)
        labels = self.category.label or {}
        return [Code(code=code, label=labels.get(code)) for code in ordered]

    def annotation(self, type_: str) -> str | None:
        """The ``title`` of the first annotation of ``type_``, e.g. ``"LAST_UPDATED"``.

        ``None`` when the codelist carries no such annotation.
        """
        return next((item.title for item in self.extension.annotation if item.type == type_), None)


class DataStructureRef(UpstreamModel):
    """A dataflow's ``extension.datastructure``: the data structure it follows.

    Attributes:
        id: The data structure's id, e.g. ``"DS-045409"``.
        agency_id: Its agency, ``"ESTAT"``; upstream's ``agencyId``.
        version: Its version, e.g. ``"6.7"``.
    """

    id: str
    agency_id: str = Field(validation_alias="agencyId")
    version: str


class DataflowExtension(UpstreamModel):
    """Eurostat's ``extension`` of a dataflow in a list of dataflows.

    Attributes:
        lang: The labels' language, e.g. ``"EN"``.
        id: The dataflow's id, the dataset's code, e.g. ``"DS-045409"``.
        agency_id: Its agency, ``"ESTAT"``; upstream's ``agencyId``.
        version: Its version, e.g. ``"1.0"``.
        datastructure: The data structure it follows; ``None`` when absent.
        annotation: Its annotations as sent: its type (``DISSEMINATION_OBJECT_TYPE``), the
            times of its last data update and structure change (``UPDATE_DATA``,
            ``UPDATE_STRUCTURE``) and the page that explains it (``ESMS_HTML``) among them.
    """

    lang: str | None = None
    id: str
    agency_id: str = Field(validation_alias="agencyId")
    version: str
    datastructure: DataStructureRef | None = None
    annotation: list[Annotation] = Field(default_factory=list)


class ComextDataflow(UpstreamModel):
    """One DS- dataset of the Comext base, as its dataflow in the base's list names it.

    The table of contents holds no DS- dataset, so ``list_dataflows`` answers each from its
    dataflow (``Dataflow.record``): its ``id`` and ``label``, and the annotations it is found
    and dated by under their types' names snake_cased, each value as the dataflow prints it
    (conventions §3; sdk-core ADR-0060, decisions 1 and 8). The list gives no folder, period
    or number of values, so none stands here.

    Attributes:
        id: The dataset's code, e.g. ``"DS-045409"``; the dataflow's ``id``.
        label: Its title in English, e.g. ``"EU trade since 1988 by HS2-4-6 and CN8"``.
        dissemination_object_type: What it is, as ``DISSEMINATION_OBJECT_TYPE``'s title
            prints it, e.g. ``"DATASET"``; ``None`` where the dataflow carries none.
        update_data: The last update of its data, ``UPDATE_DATA``'s time with the zone
            Eurostat prints, e.g. 2026-11-13 11:00 +01:00 for
            ``"2026-11-13T11:00:00+0100"``; ``None`` where the dataflow carries none.
        update_structure: The last change of its structure, ``UPDATE_STRUCTURE``'s time
            with its zone; ``None`` where the dataflow carries none.
        esms_html: The page that explains it, its reference metadata, ``ESMS_HTML``'s link,
            e.g. ``"https://ec.europa.eu/eurostat/cache/metadata/en/ext_go_detail_sims.htm"``;
            ``None`` where the dataflow carries none.
    """

    id: str
    label: str
    dissemination_object_type: str | None = None
    update_data: datetime | None = None
    update_structure: datetime | None = None
    esms_html: str | None = None

    @field_validator("update_data", "update_structure", mode="before")
    @classmethod
    def _printed_with_its_zone(cls, value: object, info: ValidationInfo) -> object:
        """A dataflow's time as a ``datetime`` with the zone it prints, midnight included.

        Eurostat prints the zone without a colon, ``"2026-11-13T11:00:00+0100"``.
        """
        return _printed_time(value, info.field_name or "a time")


class Dataflow(UpstreamModel):
    """One dataflow of a list of dataflows in JSON: a dataset, its label and its annotations.

    Attributes:
        class_: The item's class, ``"dataset"``; upstream's ``class``.
        label: The dataset's title in the labels' language, e.g. ``"EU trade since 1988 by
            HS2-4-6 and CN8"``.
        extension: Its id, version, data structure and annotations.
    """

    class_: str = Field(validation_alias="class")
    label: str
    extension: DataflowExtension

    def annotation(self, type_: str) -> Annotation | None:
        """The first annotation of ``type_``, e.g. ``"UPDATE_DATA"``; ``None`` when absent."""
        return next((item for item in self.extension.annotation if item.type == type_), None)

    def record(self) -> ComextDataflow:
        """The dataflow as ``list_dataflows`` answers it, a ``ComextDataflow``.

        ``id`` and ``label`` are its own, ``dissemination_object_type`` the title of
        ``DISSEMINATION_OBJECT_TYPE`` as printed, ``update_data`` and ``update_structure``
        the times of ``UPDATE_DATA`` and ``UPDATE_STRUCTURE`` with their zone, and
        ``esms_html`` the ``href`` of ``ESMS_HTML``; nothing is renamed to a leaf's names
        or read into another value.

        Raises:
            pydantic.ValidationError: A time that is no ISO 8601 time.
        """
        kind = self.annotation("DISSEMINATION_OBJECT_TYPE")
        updated = self.annotation("UPDATE_DATA")
        modified = self.annotation("UPDATE_STRUCTURE")
        explained = self.annotation("ESMS_HTML")
        return ComextDataflow.model_validate(
            {
                "id": self.extension.id,
                "label": self.label,
                "dissemination_object_type": None if kind is None else kind.title,
                "update_data": None if updated is None else updated.date,
                "update_structure": None if modified is None else modified.date,
                "esms_html": None if explained is None else explained.href,
            }
        )


class DataflowLink(UpstreamModel):
    """A list of dataflows' ``link``: its items.

    Attributes:
        item: The dataflows, in upstream's order.
    """

    item: list[Dataflow]


class DataflowCollection(UpstreamModel):
    """The SDMX 2.1 API's list of dataflows in JSON: ``dataflowQuery`` with ``format=JSON``.

    A JSON-stat ``collection`` whose ``link.item`` are the dataflows
    (``docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/structure-queries.md``,
    ``format`` "JSON for JSON-stat"); the Comext base answers it for ``resourceID``
    ``all`` with its DS- datasets.

    Attributes:
        version: The JSON-stat version, ``"2.0"``.
        class_: The class, ``"collection"``; upstream's ``class``.
        updated: When the list was made, as printed, e.g. ``"2026-12-03T00:19:33+0100"``;
            ``None`` when absent.
        link: Its dataflows.
    """

    version: str
    class_: str = Field(validation_alias="class")
    updated: str | None = None
    link: DataflowLink


# SDMX-ML 2.1 structure messages, the answers that _sdmx_ml.read_structure reads: those of
# dataflowQuery and contentConstraintQuery, a dataset's structure (ADR-0001), and those of
# categorySchemeQuery and categorisationQuery, the navigation tree. One model per element the
# package reads, its fields SDMX-ML's attribute and element names snake_cased.


def _printed_time(value: object, name: str) -> object:
    """An annotation's time as Eurostat prints it, ``"2026-11-05T11:00:00+0100"``, read.

    Raises:
        ValueError: A text that is no ISO 8601 time, which the error names, never the text.
    """
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            raise ValueError(f"{name} is no ISO 8601 time") from None
    return value


class SdmxRef(UpstreamModel):
    """A reference to another structure, SDMX-ML's ``Ref``.

    Attributes:
        id: The structure's id, e.g. ``"GEO"``.
        agency_id: Its agency, e.g. ``"ESTAT"``; upstream's ``agencyID``, ``None`` when
            absent.
        version: Its version, e.g. ``"28.1"``; ``None`` when absent.
    """

    id: str
    agency_id: str | None = Field(default=None, validation_alias="agencyID")
    version: str | None = None


class SdmxAnnotation(UpstreamModel):
    """One ``c:Annotation`` of a structure, the members the package reads.

    ``AnnotationText``, a text in several languages, is not read.

    Attributes:
        type: What it says, e.g. ``"UPDATE_DATA"`` or ``"OBS_COUNT"``; upstream's
            ``AnnotationType``, ``None`` when absent.
        title: Its value, e.g. ``"2026-11-05T11:00:00+0100"``; upstream's
            ``AnnotationTitle``, ``None`` when absent.
        url: A link, e.g. to the dataset's reference metadata; upstream's
            ``AnnotationURL``, ``None`` when absent or empty.
    """

    type: str | None = Field(default=None, validation_alias="AnnotationType")
    title: str | None = Field(default=None, validation_alias="AnnotationTitle")
    url: str | None = Field(default=None, validation_alias="AnnotationURL")


class SdmxCode(UpstreamModel):
    """One ``s:Code`` of a codelist: its id and its names.

    Attributes:
        id: The code, e.g. ``"AT"``.
        name: Its name in each language the answer gives, by ``xml:lang``, e.g.
            ``{"en": "Austria", "de": "Österreich", "fr": "Autriche"}``; upstream's
            ``c:Name`` elements.
    """

    id: str
    name: dict[str, str] = Field(default_factory=dict, validation_alias="Name")


class SdmxCodelist(UpstreamModel):
    """One ``s:Codelist``: its identity and its codes in order.

    Attributes:
        id: The codelist's id, e.g. ``"GEO"``.
        agency_id: Its agency, e.g. ``"ESTAT"``; upstream's ``agencyID``.
        version: Its version, e.g. ``"28.1"``.
        is_partial: True where the answer holds only some of its codes, those a dataset
            uses (``detail=referencepartial``); upstream's ``isPartial``.
        name: Its name by language, e.g. ``{"en": "Geopolitical entity (reporting)"}``.
        codes: Its codes in upstream's order; upstream's ``s:Code`` elements.
    """

    id: str
    agency_id: str | None = Field(default=None, validation_alias="agencyID")
    version: str | None = None
    is_partial: bool = Field(default=False, validation_alias="isPartial")
    name: dict[str, str] = Field(default_factory=dict, validation_alias="Name")
    codes: list[SdmxCode] = Field(default_factory=list, validation_alias="Code")


class SdmxConcept(UpstreamModel):
    """One ``s:Concept`` of a concept scheme: what a dimension stands for.

    Attributes:
        id: The concept's id, the dimension's, e.g. ``"geo"``.
        name: Its name by language, e.g. ``{"en": "Geopolitical entity (reporting)"}``.
    """

    id: str
    name: dict[str, str] = Field(default_factory=dict, validation_alias="Name")


class SdmxConceptScheme(UpstreamModel):
    """One ``s:ConceptScheme``: the concepts of a data structure.

    Attributes:
        id: The scheme's id, e.g. ``"APRO_MK_COLA"``.
        agency_id: Its agency; upstream's ``agencyID``.
        version: Its version, e.g. ``"58.0"``.
        concepts: Its concepts; upstream's ``s:Concept`` elements.
    """

    id: str
    agency_id: str | None = Field(default=None, validation_alias="agencyID")
    version: str | None = None
    concepts: list[SdmxConcept] = Field(default_factory=list, validation_alias="Concept")


class SdmxDimension(UpstreamModel):
    """One dimension of a data structure's ``s:DimensionList``, in key order.

    An ``s:Dimension``, or the ``s:TimeDimension``, whose values are periods.

    Attributes:
        id: The dimension's id, e.g. ``"geo"`` or ``"TIME_PERIOD"``.
        position: Its place in the key, from 1; upstream's ``position``, or the element's
            place in the list where it states none.
        time_dimension: True for the ``s:TimeDimension``.
        concept: The concept it stands for, ``s:ConceptIdentity``'s ``Ref``; ``None``
            when absent.
        codelist: The codelist of its values, ``s:LocalRepresentation``'s
            ``s:Enumeration`` ``Ref``; ``None`` where its representation is a text
            format, as the time dimension's is.
    """

    id: str
    position: int
    time_dimension: bool = False
    concept: SdmxRef | None = Field(default=None, validation_alias="ConceptIdentity")
    codelist: SdmxRef | None = Field(default=None, validation_alias="Enumeration")


class SdmxDataStructure(UpstreamModel):
    """One ``s:DataStructure``: the dimensions of a dataset's key.

    Attributes:
        id: The data structure's id, e.g. ``"APRO_MK_COLA"``.
        agency_id: Its agency; upstream's ``agencyID``.
        version: Its version, e.g. ``"62.0"``.
        dimensions: The dimensions of ``s:DimensionList`` in its order, the time dimension
            among them.
    """

    id: str
    agency_id: str | None = Field(default=None, validation_alias="agencyID")
    version: str | None = None
    dimensions: list[SdmxDimension] = Field(default_factory=list, validation_alias="DimensionList")


class SdmxDataflow(UpstreamModel):
    """One ``s:Dataflow``: a dataset, its names, its annotations and its data structure.

    Attributes:
        id: The dataflow's id, the dataset's code in capitals, e.g. ``"APRO_MK_COLA"``.
        agency_id: Its agency, e.g. ``"ESTAT"``; upstream's ``agencyID``.
        version: Its version, ``"1.0"`` for each of Eurostat's.
        name: Its title by language, e.g. ``{"en": "Production of main cows' milk
            products - annual data", ...}``.
        annotations: Its annotations in order, ``UPDATE_DATA`` and ``OBS_COUNT`` among
            them.
        structure: The data structure it uses, ``s:Structure``'s ``Ref``; ``None`` when
            absent.
    """

    id: str
    agency_id: str | None = Field(default=None, validation_alias="agencyID")
    version: str | None = None
    name: dict[str, str] = Field(default_factory=dict, validation_alias="Name")
    annotations: list[SdmxAnnotation] = Field(default_factory=list, validation_alias="Annotations")
    structure: SdmxRef | None = Field(default=None, validation_alias="Structure")

    def annotation(self, type_: str) -> str | None:
        """The ``title`` of the first annotation of ``type_``, e.g. ``"UPDATE_DATA"``.

        ``None`` when the dataflow carries no such annotation.
        """
        return next((item.title for item in self.annotations if item.type == type_), None)


class SdmxContentConstraint(UpstreamModel):
    """One ``s:ContentConstraint``: the values a dataset holds, by dimension.

    Attributes:
        id: The constraint's id, the dataset's, e.g. ``"DS-059358"``.
        agency_id: Its agency; upstream's ``agencyID``.
        version: Its version, e.g. ``"1.0"``.
        key_values: The values of each dimension in the cube regions that include them
            (``include="true"``), in the order of the ``c:KeyValue`` and ``c:Value``
            elements, e.g. ``{"freq": ["A"], "reporter": ["AT", "BE", ...], ...}``;
            upstream's ``s:CubeRegion``.
    """

    id: str
    agency_id: str | None = Field(default=None, validation_alias="agencyID")
    version: str | None = None
    key_values: dict[str, list[str]] = Field(default_factory=dict, validation_alias="CubeRegion")


class SdmxCategory(UpstreamModel):
    """One ``s:Category`` of a category scheme: a section of Eurostat's navigation tree.

    Attributes:
        id: The category's own id, e.g. ``"apro_mk"``.
        path: Its id after those of the categories above it, joined with dots, as a
            categorisation's target names it, e.g. ``"agr.apro_anip.apro_mk"``. The
            package's reading of the elements' nesting.
        name: Its name by language, e.g. ``{"en": "Milk and milk products", ...}``.
        annotations: Its annotations in order, ``ESMS_HTML`` among them on some.
    """

    id: str
    path: str
    name: dict[str, str] = Field(default_factory=dict, validation_alias="Name")
    annotations: list[SdmxAnnotation] = Field(default_factory=list, validation_alias="Annotations")


class SdmxCategoryScheme(UpstreamModel):
    """One ``s:CategoryScheme``: a tree of categories.

    Attributes:
        id: The scheme's id, e.g. ``"agric"``.
        agency_id: Its agency, e.g. ``"ESTAT"``; upstream's ``agencyID``.
        version: Its version, ``"1.0"`` for each of Eurostat's.
        name: Its name by language, e.g. ``{"en": "Agriculture, forestry and fisheries",
            ...}``.
        annotations: Its annotations in order, ``DISSEMINATION_PERSPECTIVE_ID`` among them.
        categories: Every category of the scheme in the answer's order, each before those
            below it; upstream's ``s:Category`` elements, which nest.
    """

    id: str
    agency_id: str | None = Field(default=None, validation_alias="agencyID")
    version: str | None = None
    name: dict[str, str] = Field(default_factory=dict, validation_alias="Name")
    annotations: list[SdmxAnnotation] = Field(default_factory=list, validation_alias="Annotations")
    categories: list[SdmxCategory] = Field(default_factory=list, validation_alias="Category")


class SdmxCategoryRef(UpstreamModel):
    """The category that a categorisation targets, the ``Ref`` of its ``s:Target``.

    Attributes:
        id: The category's id after those of the categories above it, joined with dots,
            e.g. ``"agr.apro_anip.apro_mk"``, an ``SdmxCategory``'s ``path``.
        category_scheme: The id of its scheme, e.g. ``"agric"``; upstream's
            ``maintainableParentID``.
        agency_id: The scheme's agency; upstream's ``agencyID``, ``None`` when absent.
    """

    id: str
    category_scheme: str = Field(validation_alias="maintainableParentID")
    agency_id: str | None = Field(default=None, validation_alias="agencyID")


class SdmxCategorisation(UpstreamModel):
    """One ``s:Categorisation``: a dataset placed in a category.

    Attributes:
        id: The categorisation's id, e.g. ``"APRO_MK_COLA_uuid_apro_mk"``.
        agency_id: Its agency, e.g. ``"ESTAT"``; upstream's ``agencyID``.
        version: Its version, ``"1.0"`` for each of Eurostat's.
        name: Its name by language, ``{"en": "MISSING_CONTENT"}`` on all but a link.
        annotations: Its annotations in order, ``DISSEMINATION_OBJECT_TYPE`` among them.
        source: The dataflow it places, the ``Ref`` of ``s:Source``.
        target: The category it places it in, the ``Ref`` of ``s:Target``.
    """

    id: str
    agency_id: str | None = Field(default=None, validation_alias="agencyID")
    version: str | None = None
    name: dict[str, str] = Field(default_factory=dict, validation_alias="Name")
    annotations: list[SdmxAnnotation] = Field(default_factory=list, validation_alias="Annotations")
    source: SdmxRef = Field(validation_alias="Source")
    target: SdmxCategoryRef = Field(validation_alias="Target")


class SdmxStructure(UpstreamModel):
    """An SDMX-ML structure message: when it was prepared and what its ``m:Structures`` holds.

    Each list holds the structures of one kind in the answer's order, empty where the
    answer holds none: a dataflow query with ``references=descendants`` answers the
    dataflow, its data structure, codelists and concept scheme; with
    ``references=children`` the dataflow and its data structure; a content constraint
    query the constraint alone, a category scheme query the category schemes and a
    categorisation query the categorisations.

    Attributes:
        prepared: When Eurostat prepared the message, as printed, e.g.
            ``"2026-12-27T11:15:59.147+01:00"``; upstream's ``m:Prepared`` of the
            ``m:Header``, ``None`` when absent.
        dataflows: ``s:Dataflows``.
        data_structures: ``s:DataStructures``.
        codelists: ``s:Codelists``.
        concept_schemes: ``s:Concepts``.
        constraints: ``s:Constraints``, its content constraints.
        category_schemes: ``s:CategorySchemes``.
        categorisations: ``s:Categorisations``.
    """

    prepared: str | None = Field(default=None, validation_alias="Prepared")
    dataflows: list[SdmxDataflow] = Field(default_factory=list, validation_alias="Dataflows")
    data_structures: list[SdmxDataStructure] = Field(
        default_factory=list, validation_alias="DataStructures"
    )
    codelists: list[SdmxCodelist] = Field(default_factory=list, validation_alias="Codelists")
    concept_schemes: list[SdmxConceptScheme] = Field(
        default_factory=list, validation_alias="Concepts"
    )
    constraints: list[SdmxContentConstraint] = Field(
        default_factory=list, validation_alias="Constraints"
    )
    category_schemes: list[SdmxCategoryScheme] = Field(
        default_factory=list, validation_alias="CategorySchemes"
    )
    categorisations: list[SdmxCategorisation] = Field(
        default_factory=list, validation_alias="Categorisations"
    )


class SchemeCategory(UpstreamModel):
    """One node of Eurostat's category schemes, as ``list_categories`` answers it.

    A category scheme or one of its categories: the sections of the navigation tree that
    ``list_folders`` answers from the table of contents, and those of the tree of
    pre-defined tables, which the table of contents lacks (``docs/upstream/OBSERVED.md``,
    "The category schemes hold a tree that the table of contents lacks"). A category's
    annotations stand under their own names in small letters, as a ``ComextDataflow``'s do.

    Attributes:
        category_scheme: The scheme's id, e.g. ``"agric"``, the node's own for a scheme.
        category: The category's id after those of the categories above it, joined with
            dots, e.g. ``"agr.apro_anip.apro_mk"``, as a ``Categorisation`` names it;
            ``None`` for a scheme.
        id: The node's own id, e.g. ``"apro_mk"``, a ``Folder``'s ``code`` where the table of
            contents holds it.
        label: Its English name, e.g. ``"Milk and milk products"``; ``None`` where Eurostat
            gives none.
        dissemination_perspective_id: The tree its scheme stands in, e.g. ``"ALL_DATA"``, the
            database by themes, ``"OTHER"``, the policies and cross-cutting topics, or
            ``"T"``, the pre-defined tables; the scheme's annotation
            ``DISSEMINATION_PERSPECTIVE_ID``, ``None`` when absent.
        esms_html: The page that explains what stands in it, its reference metadata; the
            link of the annotation ``ESMS_HTML``, ``None`` where it carries none.
    """

    category_scheme: str
    category: str | None = None
    id: str
    label: str | None = None
    dissemination_perspective_id: str | None = None
    esms_html: str | None = None


class Categorisation(UpstreamModel):
    """One place of Eurostat's navigation tree and what stands in it.

    As ``list_categorisations`` answers it: a dataset, a pre-defined table, a saved
    extraction of a dataset or a link, in one category. Its annotations stand under their own
    names in small letters, as a ``ComextDataflow``'s do.

    Attributes:
        source: The dataflow placed, as printed, e.g. ``"APRO_MK_COLA"``, a dataset's code
            in capitals, ``"NRG_BAL_S$DV_650"`` for an extraction, or
            ``"DISSCHAIN_EXTERNAL_LINK"`` for a link, whose code is ``external_code``.
        category_scheme: The id of the category's scheme, e.g. ``"agric"``.
        category: The category's id after those of the categories above it, joined with
            dots, e.g. ``"agr.apro_anip.apro_mk"``, a ``SchemeCategory``'s ``category``. Some name
            one that no scheme holds (``docs/upstream/OBSERVED.md``, "The categorisations
            place datasets where the table of contents does not").
        dissemination_object_type: What stands there, ``"DATASET"``, a dataset or a
            pre-defined table, ``"EXTRACTION"`` or ``"EXTERNAL_LINK"``; ``None`` when absent.
        dissemination_perspective_id: The tree it stands in, as a ``SchemeCategory`` has it;
            ``None`` when absent.
        dissemination_primary_location: Whether Eurostat marks this place as the source's
            primary one, as it does one of the places of most; ``None`` when absent.
        dissemination_parent_id: The dataset that an extraction is cut from, or under which a
            table is listed, e.g. ``"APRO_MK_FARM"``; ``None`` on every other.
        external_code: The code that a link points to, e.g. ``"DS-045409"``, a dataset of the
            Comext base, or ``"COMEXT"``, its website; ``None`` on every other.
        external_url: The page of a link or an extraction; ``None`` where Eurostat prints
            none, as on most, and on every other.
        label: The English title of a link, e.g. ``"EU trade since 1988 by HS2-4-6 and
            CN8"``; ``None`` where Eurostat prints its placeholder ``MISSING_CONTENT``, as on
            every dataset, whose title ``list_datasets`` gives.
    """

    source: str
    category_scheme: str
    category: str
    dissemination_object_type: str | None = None
    dissemination_perspective_id: str | None = None
    dissemination_primary_location: bool | None = None
    dissemination_parent_id: str | None = None
    external_code: str | None = None
    external_url: str | None = None
    label: str | None = None


class DatasetDimension(UpstreamModel):
    """One dimension of a dataset, as ``get_dataset_structure`` answers it.

    Attributes:
        id: The dimension's id, as ``get_data``'s ``filters`` take it, e.g. ``"geo"``;
            ``"TIME_PERIOD"`` for time.
        position: Its place in the series key, from 1, the order of
            ``download_dataset``'s ``key``; the time dimension comes last and is no part
            of the key.
        label: The name of its concept in the language asked, e.g. ``"Geopolitical
            entity (reporting)"``; ``None`` where the answer holds no concept scheme, as
            for every dimension of a ``DS-`` dataset, whose dataflow is asked with
            ``references=children``.
        codelist: The id of its codelist, as ``list_codes`` takes it, e.g. ``"GEO"``;
            ``None`` for the time dimension.
        codelist_version: The codelist's version that the data structure names, e.g.
            ``"28.1"``; ``None`` for the time dimension.
        code_count: How many of its codes the dataset holds; ``None`` where the answer
            lists none, as for the time dimension on the main base.
    """

    id: str
    position: int
    label: str | None = None
    codelist: str | None = None
    codelist_version: str | None = None
    code_count: int | None = None


class DatasetStructure(UpstreamModel):
    """A dataset's structure, as ``get_dataset_structure`` answers it from its dataflow.

    The dataflow's title and annotations under their names snake_cased, each ``None``
    where Eurostat prints none, as a ``DS-`` dataset prints no ``OBS_*``, and its data
    structure's dimensions.

    Attributes:
        id: The dataset's code as Eurostat prints it, in capitals, e.g.
            ``"APRO_MK_COLA"``; ``get_data`` takes it in any case.
        label: Its title in the language asked, e.g. ``"Production of main cows' milk
            products - annual data"``.
        update_data: The last update of its data, with Eurostat's zone, e.g. 2026-11-05
            11:00+01:00 for ``"2026-11-05T11:00:00+0100"``; upstream's ``UPDATE_DATA``.
        update_structure: The last change of its structure; upstream's
            ``UPDATE_STRUCTURE``.
        obs_count: How many values it holds, e.g. ``9502``; upstream's ``OBS_COUNT``.
        obs_period_overall_oldest: Its first period as printed, e.g. ``"1968"``;
            upstream's ``OBS_PERIOD_OVERALL_OLDEST``.
        obs_period_overall_latest: Its last period as printed, e.g. ``"2025"``;
            upstream's ``OBS_PERIOD_OVERALL_LATEST``.
        dimensions: Its dimensions in key order, the time dimension last.
    """

    id: str
    label: str | None = None
    update_data: datetime | None = None
    update_structure: datetime | None = None
    obs_count: int | None = None
    obs_period_overall_oldest: str | None = None
    obs_period_overall_latest: str | None = None
    dimensions: list[DatasetDimension]

    @field_validator("update_data", "update_structure", mode="before")
    @classmethod
    def _printed(cls, value: object, info: ValidationInfo) -> object:
        """Eurostat's print of a time, with its zone, ``"+0100"`` among the forms read."""
        return _printed_time(value, str(info.field_name).upper())


class DatasetCode(UpstreamModel):
    """One code that a dataset holds, as ``list_dataset_codes`` answers it.

    Attributes:
        dimension: The dimension's id, e.g. ``"geo"``.
        code: The code, as a filter of that dimension takes it, e.g. ``"AT"``.
        label: Its label in the language asked, e.g. ``"Austria"``; ``None`` where
            Eurostat gives none, as for a period.
    """

    dimension: str
    code: str
    label: str | None = None


class SdmxCsvRow(UpstreamModel):
    """One row of an SDMX-CSV file: one observation, or one series, with its attributes.

    The columns as Eurostat prints them, in order: ``DATAFLOW``, ``LAST UPDATE``, one
    column per dimension in structure order, ``TIME_PERIOD``, ``OBS_VALUE``, then the
    observation's attributes (``OBS_FLAG`` and ``CONF_STATUS`` in apro_mk_cola;
    ``OBS_FLAG``, ``LTAA_FLAG`` and ``LTAA`` in the user guide's ENV_WAT_RES). A download
    with ``detail`` ``serieskeysonly`` or ``nodata`` has neither ``TIME_PERIOD`` nor
    ``OBS_VALUE``: one row per series, its key and, for ``nodata``, its attributes
    (``sdmx2-1/data-query.md``, "Detail parameter - examples"). Nothing is renamed: each
    field is its column's header snake_cased, and the dimensions and the other attributes
    keep their headers as keys. Every value is text as printed but ``last_update``, a time;
    ``obs_value`` keeps its text too, with ``obs_value_number`` beside it, its reading as a
    number. An empty cell is ``None`` except in a dimension.

    Attributes:
        dataflow: The dataflow and its version, e.g. ``"ESTAT:APRO_MK_COLA(1.0)"``;
            upstream's ``DATAFLOW``.
        last_update: The dataset's last update, a naive time, e.g. 2026-10-05 23:00 for
            upstream's ``"05/10/26 23:00:00"``, printed day first and without a zone
            (``LAST_UPDATE``); upstream's ``LAST UPDATE``. ``meta.vintage`` of
            ``download_dataset`` keeps the text.
        dimensions: The row's code on each dimension, in column order, e.g. ``{"freq":
            "A", "milkitem": "PRD", "dairyprod": "D1110D", "unit": "THS_T", "geo":
            "AT"}``: the columns between ``LAST UPDATE`` and ``TIME_PERIOD``, or in a
            file without it those before the first written in capitals alone, the series'
            attributes, as the guide's samples write them.
        time_period: The period, as the dataset prints it, e.g. ``"2022"``; upstream's
            ``TIME_PERIOD``. ``None`` in a file without the column.
        obs_value: The value as upstream printed it, e.g. ``"3247.05"``, or a text that is
            no number, e.g. ``"KG"`` or ``":E"``: the ``indicators`` dimension of
            Prodcom's datasets (``DS-059358``) carries units and flags among its measures
            (``QNTUNIT``, ``SCQNTFLAG``; the sample
            ``docs/upstream/samples/DS-059358-sdmx-csv.csv``). ``None`` when the cell is
            empty (a confidential value, say), and in a file without the column.
            Upstream's ``OBS_VALUE``.
        obs_value_number: ``obs_value`` read as a number by core's ``parse_decimal``,
            e.g. ``Decimal("3247.05")``; ``None`` for a text that is no number and for an
            empty cell.
        obs_flag: The observation's flag, e.g. ``"e"`` (estimated); ``None`` when empty
            or when the file has no such column. Upstream's ``OBS_FLAG``.
        conf_status: The confidentiality status, e.g. ``"C"``; ``None`` when empty or
            when the file has no such column. Upstream's ``CONF_STATUS``.
        attributes: The other attribute columns after ``OBS_VALUE``, or after the
            dimensions in a file without it, in column order, e.g. ``{"LTAA_FLAG": None,
            "LTAA": "715.53"}`` in ENV_WAT_RES; empty in apro_mk_cola, whose attributes are
            ``OBS_FLAG`` and ``CONF_STATUS``.
    """

    dataflow: str = Field(validation_alias="DATAFLOW")
    last_update: datetime = Field(validation_alias="LAST UPDATE")
    dimensions: Mapping[str, str]
    time_period: str | None = Field(default=None, validation_alias="TIME_PERIOD")
    obs_value: str | None = Field(default=None, validation_alias="OBS_VALUE")
    obs_flag: str | None = Field(default=None, validation_alias="OBS_FLAG")
    conf_status: str | None = Field(default=None, validation_alias="CONF_STATUS")
    attributes: Mapping[str, str | None] = Field(default_factory=dict)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def obs_value_number(self) -> Decimal | None:
        """``obs_value`` as a number, ``None`` for a text such as ``"KG"`` or for none."""
        return None if self.obs_value is None else parse_decimal(self.obs_value)

    @field_validator("last_update", mode="before")
    @classmethod
    def _printed_day_first(cls, value: object) -> object:
        """``LAST UPDATE`` as SDMX-CSV prints it, ``"05/10/26 23:00:00"``, as a naive time.

        Raises:
            ValueError: A text in another form, which the error names, never the text.
        """
        if isinstance(value, str):
            try:
                return datetime.strptime(value, LAST_UPDATE)
            except ValueError:
                raise ValueError(
                    "LAST UPDATE is not printed as dd/mm/yy HH:MM:SS, day first"
                ) from None
        return value
