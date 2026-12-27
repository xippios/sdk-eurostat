"""SDMX-ML 2.1 structure messages: the answers of the SDMX 2.1 API's structure queries.

An answer of the API, read in memory, and no file that a task writes, so it is read here and
not in ``parse/``, which holds one parser of a file per kind (conventions §2). Four wrappers
hand their answers' bodies to ``read_structure``: ``api.sdmx.dataflow_query`` and
``api.sdmx.content_constraint_query``, a dataset's structure, which Eurostat gives in SDMX-ML
alone and the tasks read at run time (ADR-0001), and ``api.sdmx.category_scheme_query`` and
``api.sdmx.categorisation_query``, the navigation tree, which the reference script alone reads
for the packaged copies (https://github.com/xippios/sdk-eurostat/issues/168). It reads them
with the standard library's
``xml.etree.ElementTree`` (sdk-core ADR-0020, decision 3) into ``models.SdmxStructure``,
validated by core's ``parse``. The guide's samples
(``docs/upstream/user-guide/api-getting-started/sdmx2.1.md``) and the answers recorded under
``tests/fixtures/dataflow_query/``, ``tests/fixtures/content_constraint_query/``,
``tests/fixtures/category_scheme_query/`` and ``tests/fixtures/categorisation_query/`` show
the elements read, by SDMX-ML's names:

- ``m:Structure``, the message, whose ``m:Structures`` holds the structures by kind, and the
  ``m:Prepared`` of its ``m:Header``;
- ``s:Dataflow``: its ``id``, ``agencyID`` and ``version``, its ``c:Name`` in each
  language (``xml:lang``), its ``c:Annotation`` elements (``AnnotationType``,
  ``AnnotationTitle``, ``AnnotationURL``) and its ``s:Structure`` ``Ref``;
- ``s:DataStructure``: the ``s:Dimension``, ``s:MeasureDimension`` and ``s:TimeDimension``
  of its ``s:DimensionList`` in order, each with its ``position``, its
  ``s:ConceptIdentity`` ``Ref`` and the ``Ref`` of its ``s:Enumeration``, the codelist;
- ``s:Codelist``: its identity, ``isPartial`` and its ``s:Code`` elements with their names;
- ``s:ConceptScheme``: its ``s:Concept`` elements with their names;
- ``s:ContentConstraint``: the ``c:Value`` elements of each ``c:KeyValue`` of the
  ``s:CubeRegion`` elements that include them (``include`` true, its default);
- ``s:CategoryScheme``: its identity, names and annotations and its ``s:Category`` elements,
  which nest, each with its names and annotations;
- ``s:Categorisation``: its identity, names and annotations and the ``Ref`` of its
  ``s:Source``, a dataflow, and of its ``s:Target``, a category.

Every other element is left unread. The answer is data from outside the package, so a
document that declares a document type is refused where its declaration starts, before
ElementTree sees it: a first pass of the standard library's ``xml.parsers.expat`` reads the
prolog alone and stops at ``<!DOCTYPE`` or at the root element, whichever comes first, so no
entity is declared or expanded, no external DTD or entity is read, and the pass takes the time
of the prolog. A document without a declaration holds no entity but XML's own, so ElementTree
reads it in a time that grows with its bytes alone, and expat's limit on amplification bounds
nothing the package relies on. Eurostat's answers declare none. The pass refuses as well
an encoding that Python knows no codec of or that expat cannot read, a multi-byte one;
Eurostat's answers declare UTF-8. The refusals are core's ``ValidationError`` naming the
operation, never a value of the answer, which stays on ``raw``.
"""

import xml.etree.ElementTree as ElementTree
import xml.parsers.expat as expat
from typing import Any

from xippios.core import ValidationError, parse

from xippios.eurostat._client import SOURCE
from xippios.eurostat.models import SdmxStructure

__all__ = ["read_structure"]

_MESSAGE = "{http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message}"
_STRUCTURE = "{http://www.sdmx.org/resources/sdmxml/schemas/v2_1/structure}"
_COMMON = "{http://www.sdmx.org/resources/sdmxml/schemas/v2_1/common}"
_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
_DEFAULT_LANG = "en"
"""The language of a ``c:Name`` without ``xml:lang``: SDMX-ML's default for it."""
_DIMENSIONS = {f"{_STRUCTURE}Dimension", f"{_STRUCTURE}MeasureDimension"}
_TIME_DIMENSION = f"{_STRUCTURE}TimeDimension"
_EXCLUDED = {"false", "0"}
"""``include`` of a cube region whose values the dataset does not hold, as XML writes false."""


class _DocumentType(Exception):
    """The document declares a document type, which the parser refuses."""


class _RootElement(Exception):
    """The root element starts: no document type can be declared after it."""


def _declared(*_: object) -> None:
    raise _DocumentType


def _rooted(*_: object) -> None:
    raise _RootElement


def _refused(endpoint: str, reason: str, content: bytes) -> ValidationError:
    return ValidationError(f"{SOURCE} {endpoint}: {reason}", raw=content, source=SOURCE)


def _not_well_formed(endpoint: str, error: Exception, content: bytes) -> ValidationError:
    return _refused(endpoint, f"the answer is not well-formed XML ({error})", content)


def _prolog(content: bytes, endpoint: str) -> None:
    """Read the document's prolog alone, refusing a document type where it is declared.

    expat calls the handler of a declaration at ``<!DOCTYPE``, its name and external
    identifier read and its internal subset not yet, and the handler of an element at its
    start tag; a handler's exception stops expat there, before it reads on.

    Raises:
        ValidationError: The document declares a document type or an encoding that Python
            knows no codec of or expat cannot read, a multi-byte one, or its prolog is not
            well-formed.
    """
    parser = expat.ParserCreate()
    parser.StartDoctypeDeclHandler = _declared
    parser.StartElementHandler = _rooted
    try:
        parser.Parse(content, True)
    except _RootElement:
        return
    except _DocumentType:
        raise _refused(
            endpoint,
            "the answer declares a document type, which the package refuses: it expands no "
            "entity and reads nothing outside the answer",
            content,
        ) from None
    except expat.ExpatError as exc:
        raise _not_well_formed(endpoint, exc, content) from None
    except (LookupError, ValueError):
        # pyexpat's own refusals of the declared encoding, whose text names the encoding.
        raise _refused(
            endpoint, "the answer declares an encoding that the package cannot read", content
        ) from None


def _root(content: bytes, endpoint: str) -> ElementTree.Element:
    """The message's root element.

    Raises:
        ValidationError: The document declares a document type or an encoding the package
            cannot read, or is not well-formed.
    """
    _prolog(content, endpoint)
    try:
        return ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise _not_well_formed(endpoint, exc, content) from None


def _names(element: ElementTree.Element) -> dict[str, str]:
    """The element's ``c:Name`` texts by language."""
    return {
        name.get(_LANG, _DEFAULT_LANG): " ".join((name.text or "").split())
        for name in element.findall(f"{_COMMON}Name")
    }


def _ref(element: ElementTree.Element | None) -> dict[str, str] | None:
    """The attributes of the element's ``Ref``, or ``None`` when it has none."""
    ref = None if element is None else element.find("Ref")
    return None if ref is None else dict(ref.attrib)


def _identified(element: ElementTree.Element) -> dict[str, Any]:
    """The element's attributes and names, the members every structure carries."""
    return {**element.attrib, "Name": _names(element)}


def _text(element: ElementTree.Element, tag: str) -> str | None:
    found = element.find(f"{_COMMON}{tag}")
    text = None if found is None or found.text is None else found.text.strip()
    return text or None


def _annotations(element: ElementTree.Element) -> list[dict[str, str | None]]:
    return [
        {
            tag: _text(annotation, tag)
            for tag in ("AnnotationType", "AnnotationTitle", "AnnotationURL")
        }
        for annotation in element.iterfind(f"{_COMMON}Annotations/{_COMMON}Annotation")
    ]


def _dataflow(element: ElementTree.Element) -> dict[str, Any]:
    return {
        **_identified(element),
        "Annotations": _annotations(element),
        "Structure": _ref(element.find(f"{_STRUCTURE}Structure")),
    }


def _dimensions(element: ElementTree.Element) -> list[dict[str, Any]]:
    listed = element.find(f"{_STRUCTURE}DataStructureComponents/{_STRUCTURE}DimensionList")
    children = [] if listed is None else list(listed)
    dimensions = [child for child in children if child.tag in _DIMENSIONS | {_TIME_DIMENSION}]
    return [
        {
            "id": dimension.get("id"),
            "position": dimension.get("position", str(place)),
            "time_dimension": dimension.tag == _TIME_DIMENSION,
            "ConceptIdentity": _ref(dimension.find(f"{_STRUCTURE}ConceptIdentity")),
            "Enumeration": _ref(
                dimension.find(f"{_STRUCTURE}LocalRepresentation/{_STRUCTURE}Enumeration")
            ),
        }
        for place, dimension in enumerate(dimensions, start=1)
    ]


def _items(element: ElementTree.Element, tag: str) -> list[dict[str, Any]]:
    return [
        {"id": item.get("id"), "Name": _names(item)}
        for item in element.findall(f"{_STRUCTURE}{tag}")
    ]


def _categories(scheme: ElementTree.Element) -> list[dict[str, Any]]:
    """Every category of a scheme, each before those below it, with the path of its ids.

    Read without recursion, so that an answer nested past Python's limit is read too.
    """
    tag = f"{_STRUCTURE}Category"
    found: list[dict[str, Any]] = []
    waiting = [("", child) for child in reversed(scheme.findall(tag))]
    while waiting:
        above, category = waiting.pop()
        path = f"{above}{category.get('id')}"
        found.append(
            {
                "id": category.get("id"),
                "path": path,
                "Name": _names(category),
                "Annotations": _annotations(category),
            }
        )
        waiting.extend((f"{path}.", child) for child in reversed(category.findall(tag)))
    return found


def _key_values(element: ElementTree.Element) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for region in element.findall(f"{_STRUCTURE}CubeRegion"):
        if region.get("include", "true").strip().lower() in _EXCLUDED:
            continue
        for key_value in region.findall(f"{_COMMON}KeyValue"):
            values = found.setdefault(key_value.get("id", ""), [])
            values.extend(
                (value.text or "").strip() for value in key_value.findall(f"{_COMMON}Value")
            )
    return found


def _structures(content: bytes, endpoint: str) -> dict[str, Any]:
    """The message's ``Prepared`` and its structures by kind, as ``SdmxStructure`` reads them.

    The element tree goes when this returns, before the models are built, so the two never
    stand in memory together: the categorisations' tree takes more than their 24 MB.

    Raises:
        ValidationError: As ``read_structure``, but for a structure the model does not read.
    """
    root = _root(content, endpoint)
    if root.tag != f"{_MESSAGE}Structure":
        raise _refused(endpoint, "the answer is no SDMX-ML 2.1 structure message", content)
    structures = root.find(f"{_MESSAGE}Structures")
    if structures is None:
        structures = ElementTree.Element(f"{_MESSAGE}Structures")
    s = _STRUCTURE
    return {
        "Prepared": root.findtext(f"{_MESSAGE}Header/{_MESSAGE}Prepared"),
        "Dataflows": [_dataflow(item) for item in structures.iterfind(f"{s}Dataflows/{s}Dataflow")],
        "DataStructures": [
            {**_identified(item), "DimensionList": _dimensions(item)}
            for item in structures.iterfind(f"{s}DataStructures/{s}DataStructure")
        ],
        "Codelists": [
            {**_identified(item), "Code": _items(item, "Code")}
            for item in structures.iterfind(f"{s}Codelists/{s}Codelist")
        ],
        "Concepts": [
            {**_identified(item), "Concept": _items(item, "Concept")}
            for item in structures.iterfind(f"{s}Concepts/{s}ConceptScheme")
        ],
        "Constraints": [
            {**_identified(item), "CubeRegion": _key_values(item)}
            for item in structures.iterfind(f"{s}Constraints/{s}ContentConstraint")
        ],
        "CategorySchemes": [
            {
                **_identified(item),
                "Annotations": _annotations(item),
                "Category": _categories(item),
            }
            for item in structures.iterfind(f"{s}CategorySchemes/{s}CategoryScheme")
        ],
        "Categorisations": [
            {
                **_identified(item),
                "Annotations": _annotations(item),
                "Source": _ref(item.find(f"{s}Source")),
                "Target": _ref(item.find(f"{s}Target")),
            }
            for item in structures.iterfind(f"{s}Categorisations/{s}Categorisation")
        ],
    }


def read_structure(content: bytes, *, endpoint: str) -> SdmxStructure:
    """Read an SDMX-ML 2.1 structure message into ``SdmxStructure``.

    Args:
        content: The answer's body as sent, e.g. the dataflow of apro_mk_cola with its
            descendants.
        endpoint: The operation that answered it, e.g. ``"dataflowQuery"``, which a
            refusal names.

    Raises:
        ValidationError: The document declares a document type or an encoding the package
            cannot read, is not well-formed, is no SDMX-ML structure message, or holds a
            structure that ``SdmxStructure`` does not read, an ``s:Code`` without an ``id``
            or an ``s:Categorisation`` without its target say.
    """
    return parse(SdmxStructure, _structures(content, endpoint), source=SOURCE, endpoint=endpoint)
