"""``README.md``'s ``## Scope`` against the WADL files of the snapshot in ``docs/upstream/api/``.

The scope names each operation that the WADL files of Eurostat's main base document once, in
scope or out with its reason, and names each documented parameter of an operation the package
serves that a caller cannot set, with its public issue (sdk-core ``docs/conventions.md`` §2;
sdk-core ADR-0060, decision 8). The tests read the operations and their parameters from the
WADL files, so a capture that documents a new one fails here until the scope names it or a
task takes it, and hold the scope's counts to the operations it names. The README and
``get_data``'s docstring say which of Eurostat's two country lists a filter takes, and a test
holds the codes they name against the packaged lists. The package docstring of
``xippios.eurostat.api`` names each wrapper, endpoint constant and folder of recordings, and
the last test holds it against the modules and ``tests/fixtures/``.
"""

import importlib
import inspect
import pkgutil
import re
import xml.etree.ElementTree as ElementTree
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest

from xippios.eurostat import api, models, params, tasks
from xippios.eurostat.api import sdmx, statistics

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
API = ROOT / "docs" / "upstream" / "api"
GUIDE = ROOT / "docs" / "upstream" / "user-guide" / "api-detailed-guidelines"
WADL = "{http://wadl.dev.java.net/2009/02}"
MAIN_BASE = ("statistics-rest.wadl", "sdmx-rest.wadl", "catalogue.wadl", "async.wadl")
"""The WADL files of the main base: the Statistics, SDMX 2.1, Catalogue and asynchronous APIs.
The Comext base's under ``api/comext/`` are the same but for SDMX 3.0, which the scope leaves
out as one (https://github.com/xippios/sdk-eurostat/pull/11)."""
SERVED = {
    ("statistics-rest.wadl", "getData"): "get_data",
    ("sdmx-rest.wadl", "dataQuery"): "download_dataset",
    ("sdmx-rest.wadl", "codeListQuery"): "list_codes",
    ("sdmx-rest.wadl", "dataflowQuery"): "get_dataset_structure",
    ("sdmx-rest.wadl", "contentConstraintQuery"): "list_dataset_codes",
    ("sdmx-rest.wadl", "categorySchemeQuery"): "list_categories",
    ("sdmx-rest.wadl", "categorisationQuery"): "list_categorisations",
    ("catalogue.wadl", "getTocXml"): "list_datasets",
}
"""Each operation the package serves, by its WADL file and id, and the task that serves it:
``get_dataset_structure`` and ``list_dataset_codes`` both send ``dataflowQuery`` and, for a
``DS-`` dataset, ``contentConstraintQuery``, and ``list_dataflows`` serves the Comext base's
list of its dataflows, a packaged answer of ``dataflowQuery``; the scope names their
parameters in sentences that name each task, held here by one each."""
LOOKUPS = {
    "getGeoCategoricalResponse": statistics.get_data,
    "getCountryLabelResponse": sdmx.code_list_query,
}
"""The Statistics API's two lookups, which Eurostat no longer supports, each with the wrapper
that serves what its name promises: the geo codes by level and a country's label
(https://github.com/xippios/sdk-eurostat/issues/160)."""
STRUCTURE_QUERIES = (
    "dataStructureQuery",
    "conceptSchemeQuery",
    "categorySchemeQuery",
    "categorisationQuery",
)
"""The SDMX 2.1 API's four structure queries that are settled on one recording each: a
task serves one that answers something new, and one that repeats a served answer is left
out (https://github.com/xippios/sdk-eurostat/issues/161)."""
NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}
"""The counts that the scope writes as words."""
ISSUE = re.compile(r"https://github\.com/xippios/sdk-eurostat/issues/\d+")
TAKES = re.compile(
    r"`(?P<task>\w+)` takes (?:the [^`]*?'s )?(?P<names>`\w+`(?:(?:, |,? and )`\w+`)*)"
)
"""The scope's word that a task takes parameters, the task and the list of their names."""


def operations() -> dict[tuple[str, str], set[str]]:
    """Each ``GET`` operation of the main base's WADL files, by file and id, with every
    parameter of its resources and its request: a path's template and a query's names."""
    found: dict[tuple[str, str], set[str]] = {}

    def walk(file: str, resource: ElementTree.Element, inherited: set[str]) -> None:
        names = inherited | {p.get("name", "") for p in resource.findall(f"{WADL}param")}
        for method in resource.findall(f"{WADL}method"):
            if method.get("name") == "GET":
                query = {p.get("name", "") for p in method.iter(f"{WADL}param")}
                found.setdefault((file, method.get("id", "")), set()).update(names | query)
        for child in resource.findall(f"{WADL}resource"):
            walk(file, child, names)

    for file in MAIN_BASE:
        root = ElementTree.parse(API / file).getroot()
        for resources in root.findall(f"{WADL}resources"):
            for resource in resources.findall(f"{WADL}resource"):
                walk(file, resource, set())
    return found


def scope() -> str:
    """The text of the README's ``## Scope``, its lines joined by single spaces."""
    lines = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    start = lines.index("## Scope") + 1
    end = next(i for i in range(start, len(lines)) if lines[i].startswith("## "))
    return " ".join(" ".join(lines[start:end]).split())


def placed(opening: str, closing: str) -> set[str]:
    """The operations that the scope names between two of its phrases, each a pattern."""
    listed = re.search(f"{opening}(.*?){closing}", scope())
    assert listed is not None, opening
    return {operation for _, operation in operations()} & set(re.findall(r"`(\w+)`", listed[1]))


def waiting() -> set[str]:
    """The operations that the scope leaves to their public issues."""
    return placed("wait for their public issues:", r"\. \w+ are left out")


def left_out() -> set[str]:
    """The operations that the scope leaves out, before what it leaves out beside them."""
    return placed(r"are left out\.", "Out beside them:")


def wrappers() -> dict[str, Callable[..., object]]:
    """Each wrapper of the package, a public coroutine function that a module of ``api/``
    defines, by its name."""
    modules = [
        importlib.import_module(f"{api.__name__}.{info.name}")
        for info in pkgutil.iter_modules(api.__path__)
    ]
    return {
        name: value
        for module in modules
        for name, value in vars(module).items()
        if not name.startswith("_")
        and inspect.iscoroutinefunction(value)
        and value.__module__ == module.__name__
    }


def counted(sentence: str) -> int:
    """The count that the scope writes where ``sentence`` has its one group, a word or digits."""
    found = re.search(sentence, scope())
    assert found is not None, sentence
    return NUMBERS.get(found[1].lower()) or int(found[1])


def cannot() -> list[str]:
    """The sentences of the scope that say what a caller cannot set."""
    return [part for part in re.split(r"(?<=\.) ", scope()) if "cannot set" in part]


def snake(name: str) -> str:
    """Upstream's camelCase name as the package spells it: ``flowRef``, ``flow_ref``."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def arguments() -> dict[tuple[str, str], set[str]]:
    """The arguments of the task that serves each served operation."""
    return {
        operation: set(inspect.signature(getattr(tasks, task)).parameters)
        for operation, task in SERVED.items()
    }


def sentences() -> list[str]:
    """The sentences of the scope."""
    return re.split(r"(?<=\.) ", scope())


def said_taken(sentence: str, task: str) -> set[str]:
    """The parameters that ``sentence`` says ``task`` takes, as in "`download_dataset` takes
    the data query's `flowRef`, `key` ... and `lastNObservations`"."""
    return {
        name
        for match in TAKES.finditer(sentence)
        if match["task"] == task
        for name in re.findall(r"`(\w+)`", match["names"])
    }


def unnamed(taken: dict[tuple[str, str], set[str]]) -> list[str]:
    """Each documented parameter of a served operation that its task does not take, in
    ``taken``, by its snake_case name, and that no sentence of the scope places beside the
    task as one it does not take: a sentence that says the task takes it excuses none."""
    found = operations()
    return [
        f"{operation[1]}: {name}"
        for operation, arguments in taken.items()
        for name in sorted(found[operation])
        if snake(name) not in arguments
        and not any(
            f"`{name}`" in sentence
            and f"`{SERVED[operation]}`" in sentence
            and name not in said_taken(sentence, SERVED[operation])
            for sentence in sentences()
        )
    ]


def page_row(page: str, parameter: str) -> str:
    """The row of a guide page's table of parameters that documents ``parameter``."""
    lines = (GUIDE / page).read_text(encoding="utf-8").splitlines()
    return next(line for line in lines if line.startswith(f"| {parameter} |"))


def forms() -> dict[str, set[str]]:
    """The values of ``format`` that the user guide documents for each served operation that
    takes one, by its task: the Statistics API's one value, the data query's and the
    codelist query's beside their default, SDMX-ML."""
    statistics = (GUIDE / "api-statistics.md").read_text(encoding="utf-8")
    return {
        "get_data": set(re.findall(r'only possible value is "(\w+)"', statistics)),
        "download_dataset": set(
            re.findall(r"\*\*([A-Z0-9_.-]+)\*\* for", page_row("sdmx2-1/data-query.md", "format"))
        ),
        "list_codes": set(
            re.findall(r"- (\w+) for", page_row("sdmx2-1/structure-queries.md", "format"))
        ),
        "get_dataset_structure": set(
            re.findall(r"- (\w+) for", page_row("sdmx2-1/structure-queries.md", "format"))
        ),
    }


def test_the_main_base_documents_24_operations() -> None:
    """The count the scope states: 3 of the Statistics API, 8 of the SDMX 2.1 API, 11 of the
    Catalogue API and 2 of the asynchronous API, its ``getData`` beside the Statistics API's."""
    found = Counter(file for file, _ in operations())
    assert found == {
        "statistics-rest.wadl": 3,
        "sdmx-rest.wadl": 8,
        "catalogue.wadl": 11,
        "async.wadl": 2,
    }
    assert "24 operations" in scope()


def test_the_scope_names_each_documented_operation_once() -> None:
    """Each operation id stands in the scope as often as the WADL files document it: once,
    and ``getData`` twice, the Statistics API's and the asynchronous API's."""
    documented = Counter(operation for _, operation in operations())
    named = Counter(re.findall(r"`(\w+)`", scope()))
    assert {operation: named[operation] for operation in documented} == dict(documented)


@pytest.mark.parametrize("operation", LOOKUPS)
def test_a_lookup_eurostat_no_longer_supports_is_left_out(operation: str) -> None:
    """The scope names each of the two lookups among the operations left out, and leaves
    neither to an issue (https://github.com/xippios/sdk-eurostat/issues/153)."""
    assert operation in left_out()
    assert operation not in waiting()


@pytest.mark.parametrize(("operation", "wrapper"), LOOKUPS.items())
def test_the_wrapper_that_serves_a_lookup_s_content_names_it(
    operation: str, wrapper: Callable[..., object]
) -> None:
    """The docstring of the wrapper beside each lookup names it, so a reader of the WADL finds
    why it has no wrapper of its own."""
    assert f"``{operation}``" in (wrapper.__doc__ or "")


@pytest.mark.parametrize("operation", STRUCTURE_QUERIES)
def test_a_structure_query_is_served_or_left_out(operation: str) -> None:
    """The scope leaves none of the four structure queries to an issue: a task serves it, or
    the scope names it among the operations left out
    (https://github.com/xippios/sdk-eurostat/issues/153)."""
    assert operation not in waiting()
    assert operation in {name for _, name in SERVED} | left_out()


@pytest.mark.parametrize("operation", STRUCTURE_QUERIES)
def test_a_wrapper_names_each_structure_query(operation: str) -> None:
    """The docstring of a wrapper names each of the four, its own or that of the wrapper whose
    answer it repeats, so a reader of the WADL finds why it has none of its own."""
    named = [
        name for name, value in wrappers().items() if f"``{operation}``" in (value.__doc__ or "")
    ]
    assert named != []


def test_the_number_words_reach_each_count_the_scope_may_write() -> None:
    """A sentence that opens with a count writes it as a word, and the scope may place each
    operation that no task serves in one such sentence, so ``NUMBERS`` reads each count up to
    theirs (https://github.com/xippios/sdk-eurostat/issues/166)."""
    most = len(operations()) - len(SERVED)
    assert sorted(set(range(1, most + 1)) - set(NUMBERS.values())) == []


def test_the_scope_counts_the_operations_it_places() -> None:
    """The scope's counts are those of the operations it names: the served ones are
    ``SERVED``, both they and those that wait are in scope, and the rest is left out."""
    assert counted(r"(\w+) are served today") == len(SERVED)
    assert counted(r"The other (\w+) wait") == len(waiting())
    assert counted(r"(\w+) of them") == len(SERVED) + len(waiting())
    assert counted(r"(\w+) are left out") == len(left_out())
    assert len(SERVED) + len(waiting()) + len(left_out()) == len(operations())


def test_each_element_of_a_leaf_is_a_field_or_left_out_by_name() -> None:
    """The scope counts the fields of a leaf that ``list_datasets`` answers and names, by its
    XML name, each element of the table of contents' leaf that no field holds, as the sample
    has them (https://github.com/xippios/sdk-eurostat/issues/155)."""
    leaf = "{urn:eu.europa.ec.eurostat.navtree}leaf"
    sample = ElementTree.parse(FIXTURES / "files" / "toc" / "apro_mk.xml").getroot()
    elements = {child.tag.partition("}")[2] for found in sample.iter(leaf) for child in found}
    fields = {field.validation_alias or name for name, field in models.Dataset.model_fields.items()}
    held = elements & fields
    assert held == {
        "code",
        "title",
        "lastUpdate",
        "lastModified",
        "dataStart",
        "dataEnd",
        "values",
        "shortDescription",
        "source",
    }
    assert counted(r"beside its (\w+) fields") == len(models.Dataset.model_fields)
    (named,) = re.findall(r"beside its \w+ fields, each for its reason.*?: (.*?)\. ", scope())
    left = elements - fields - {"children"}
    assert left == {"unit", "metadata", "downloadLink"}
    assert {name for name in left if f"`{name}`" not in named} == set()
    assert {name for name in held if f"`{name}`" in named} == set()


def test_the_scope_says_what_a_leaf_s_source_is() -> None:
    """The scope says of ``source`` that it is what Eurostat prints, with the note on it and
    the snapshot's copy of the copyright notice that sets such data apart
    (https://github.com/xippios/sdk-eurostat/issues/169)."""
    told = [part for part in scope().split("`source`")[1:] if "A leaf names its source" in part]
    assert len(told) == 1
    assert "`docs/upstream/FETCHED.md`" in told[0]


def test_every_parameter_of_a_served_operation_is_an_argument_or_named() -> None:
    """A parameter that the WADL documents for an operation the package serves is an argument
    of its task, by its snake_case name, or the scope names it in a sentence with its task,
    as one the task sends fixed, or leaves out, or one a caller cannot set yet: ``get_data``
    takes ``datasetCode``, and ``list_codes`` sends its ``codelist`` as ``resourceID``."""
    assert unnamed(arguments()) == []


def test_a_parameter_that_no_task_takes_is_held_to_the_scope_s_word() -> None:
    """Were ``dataset_code`` no argument of ``get_data``, ``datasetCode`` would be a documented
    parameter that no task takes, and no sentence of the scope names it beside ``get_data``:
    the check finds it."""
    taken = arguments()
    taken[("statistics-rest.wadl", "getData")] -= {"dataset_code"}
    assert unnamed(taken) == ["getData: datasetCode"]


@pytest.mark.parametrize(
    ("argument", "parameter"),
    [
        ("flow_ref", "flowRef"),
        ("key", "key"),
        ("provider_ref", "providerRef"),
        ("first_n_observations", "firstNObservations"),
        ("last_n_observations", "lastNObservations"),
        ("detail", "detail"),
        ("return_data", "returnData"),
        ("lang", "lang"),
        ("label", "label"),
        ("compressed", "compressed"),
    ],
)
def test_a_parameter_the_scope_says_a_task_takes_is_held_to_its_arguments(
    argument: str, parameter: str
) -> None:
    """Were ``argument`` no argument of ``download_dataset``, the scope's sentence that the
    task takes the data query's ``parameter`` would be false, and it excuses none: the check
    finds it (https://github.com/xippios/sdk-eurostat/issues/98)."""
    taken = arguments()
    taken[("sdmx-rest.wadl", "dataQuery")] -= {argument}
    assert unnamed(taken) == [f"dataQuery: {parameter}"]


def test_each_documented_form_is_placed_beside_its_task() -> None:
    """Each value of ``format`` that the user guide documents stands in the scope in one
    sentence with its task, so the scope says of each whether the package sends it, leaves it
    out or leaves it to an issue: ``JSON``, the Statistics API's one value, the data query's
    four and the codelist query's two, which the dataflow query shares
    (``api-statistics.md:89``, ``sdmx2-1/data-query.md:23``,
    ``sdmx2-1/structure-queries.md:38``)."""
    documented = forms()
    assert documented == {
        "get_data": {"JSON"},
        "download_dataset": {"SDMX_2.1_STRUCTURED", "SDMX-CSV", "JSON", "TSV"},
        "list_codes": {"JSON", "TSV"},
        "get_dataset_structure": {"JSON", "TSV"},
    }
    missing = [
        task
        for task, values in documented.items()
        if not any(
            f"`{task}`" in sentence and all(f"`{value}`" in sentence for value in values)
            for sentence in sentences()
        )
    ]
    assert missing == []


def test_each_sentence_on_what_a_caller_cannot_set_cites_its_issue() -> None:
    """A documented parameter that a caller cannot set yet stands while the scope names it
    with its public issue (sdk-core ADR-0060, decision 8;
    https://github.com/xippios/sdk-core/issues/611); a scope that leaves no such parameter
    has no such sentence."""
    assert [sentence for sentence in cannot() if not ISSUE.search(sentence)] == []


def test_the_two_country_lists_hold_the_codes_the_texts_name() -> None:
    """GEO writes Greece and the United Kingdom ``EL`` and ``UK``, and CXT_FREE_ISO ``GR`` and
    ``GB``, as the packaged lists hold them; the README and ``get_data``'s docstring say so in
    the lists' own labels, and which dimension takes which, with no table of the package's own
    (sdk-core ``docs/conventions.md`` §14, sentence 3)."""
    geo = {code.code: code.label for code in params.codes("geo")}
    free_iso = {code.code: code.label for code in params.codes("cxt_free_iso")}
    assert (geo["EL"], geo["UK"]) == ("Greece", "United Kingdom")
    assert (free_iso["GR"], free_iso["GB"]) == ("Greece", "United Kingdom")
    assert not {"GR", "GB"} & geo.keys()
    assert not {"EL", "UK"} & free_iso.keys()
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    docstring = " ".join((tasks.get_data_async.__doc__ or "").split())
    for text in (readme, docstring):
        for code in ("EL", "UK", "GR", "GB", "GEO", "CXT_FREE_ISO"):
            assert re.search(rf"\b{code}\b", text), code


def test_the_api_package_names_each_wrapper_constant_and_folder_of_recordings() -> None:
    """The package docstring of ``xippios.eurostat.api`` names each wrapper of every module of
    ``api/``, each endpoint constant and each folder of recordings under ``tests/fixtures/``,
    which is a wrapper's (sdk-core ``docs/conventions.md`` §2 and §10,
    ``docs/review-checklist.md`` item 14), so a wrapper added in a module of its own or beside
    the others fails here until the docstring names it. A wrapper is a public coroutine
    function that its module defines. ``files/`` holds the parser tests' samples, no
    wrapper's recordings."""
    docstring = " ".join((api.__doc__ or "").split())
    modules = [
        importlib.import_module(f"{api.__name__}.{info.name}")
        for info in pkgutil.iter_modules(api.__path__)
    ]
    names = set(wrappers())
    endpoints = {
        name
        for module in modules
        for name, value in vars(module).items()
        if name.endswith("ENDPOINT") and isinstance(value, str)
    }
    folders = {path.name for path in FIXTURES.iterdir() if path.is_dir()} - {"files"}
    assert names >= folders
    assert endpoints
    assert [name for name in sorted(names | endpoints) if f"``{name}``" not in docstring] == []
    assert [name for name in sorted(folders) if f"``{name}/``" not in docstring] == []
