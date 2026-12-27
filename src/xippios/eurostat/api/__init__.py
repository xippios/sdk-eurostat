"""Endpoint wrappers, layer 1: async functions over the upstream operations (conventions §2).

Each is named after its operation's WADL method id in snake case (conventions 1.22 §2;
sdk-core ADR-0028, decision 2), one per operation: ``get_data`` for ``getData``,
``get_toc_xml`` for ``getTocXml``, ``code_list_query`` for ``codeListQuery``,
``dataflow_query`` for ``dataflowQuery``, ``content_constraint_query`` for
``contentConstraintQuery``, ``category_scheme_query`` for ``categorySchemeQuery``,
``categorisation_query`` for ``categorisationQuery`` and ``data_query`` for ``dataQuery``.
``dataflowQuery`` has a second
function beside ``dataflow_query``, which answers in SDMX-ML: ``dataflow_query_json``, named
after it with a suffix that says what differs, asks for JSON and reads a list of dataflows. The
verbatim id stays in the first line of the wrapper's docstring and in the endpoint constants
``ENDPOINT``, ``CODELIST_ENDPOINT``, ``DATAFLOW_ENDPOINT``, ``CONTENT_CONSTRAINT_ENDPOINT``,
``CATEGORY_SCHEME_ENDPOINT``, ``CATEGORISATION_ENDPOINT`` and ``DATA_ENDPOINT``, which a
wrapper that parses its answer passes as ``endpoint=`` and the
tasks' ``meta.endpoint`` take, so ``meta.endpoint`` keeps upstream's name; a packaged list's
``meta.endpoint`` is the path it was fetched from, so ``getTocXml`` has none, since no task
calls it, and the navigation tree's two stand in their wrappers' refusals alone. One module
per Eurostat service, since the method ids repeat across services (the Statistics API's and
the asynchronous API's data operations are both ``getData``): ``statistics`` holds the
Statistics API's, ``catalogue`` the Catalogue API's and ``sdmx`` the SDMX 2.1 API's. A
wrapper's recordings live under ``tests/fixtures/<wrapper>/`` (conventions §10):
``get_data/``, ``code_list_query/``, ``dataflow_query/``, ``content_constraint_query/``,
``category_scheme_query/``, ``categorisation_query/`` and ``data_query/``, where
``dataflow_query_json``'s, the Comext base's list of its dataflows,
stands beside the answers of ``dataflow_query``. ``get_toc_xml`` has none: the parser tests
read cuts of its answer under ``tests/fixtures/files/``. A wrapper returns core's ``Answer``
around a model of ``models.py``, ``get_data``'s around ``statistics.PrintedCube``, its cube with
``updated`` as printed, or for a file the ``Downloaded`` file.
``/add-endpoint`` adds them.
"""

from xippios.eurostat.api import catalogue, sdmx, statistics

__all__ = ["catalogue", "sdmx", "statistics"]
