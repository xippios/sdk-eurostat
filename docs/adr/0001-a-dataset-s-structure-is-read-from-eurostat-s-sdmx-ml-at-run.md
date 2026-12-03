# ADR-0001: A dataset's structure is read from Eurostat's SDMX-ML at run time

Status: Accepted · Date: 2026-12-03 · Decided by https://github.com/xippios/sdk-eurostat/issues/105 · Amended 2026-12-03 by https://github.com/xippios/sdk-eurostat/issues/133

## Context

A caller who wants a dataset's data has to know its dimensions and the codes each one takes
(https://github.com/xippios/sdk-eurostat/issues/41). The package answered neither: `get_data`
returns a cube for a query already written, `list_codes` lists a whole codelist, more codes
than any one dataset uses, and the table of contents names no dimension.

Eurostat gives a dataset's structure by the SDMX 2.1 structure queries alone, the dataflow
with its data structure, its codelists and its concepts, and the content constraint of the
codes the dataset holds, and it gives them as SDMX-ML: the guide in `docs/upstream/` gives
`format`, JSON among its values, for the resources `codelist` and `dataflow` alone
(`sdmx2-1/structure-queries.md`), not for the data structure or the content constraint
that hold the dimensions and the codes, and what a dataflow with its references answers
with `format=JSON` was not asked. Until now the package parsed XML in its
refresh script alone, the table of contents, and read every answer at run time as JSON or
SDMX-CSV (decision D1 of https://github.com/xippios/sdk-eurostat/pull/6).

The one alternative in JSON, a data query made to answer an empty cube so that its dimensions
show, hides the codes of each dimension it filters, rests on an error the guide documents,
and was never tried on a trade dataset.

A trade dataset of the Comext base is large: DS-045409, trade by CN8 code, holds tens of
thousands of product codes, so that its content constraint alone is about 1 MB, and the
dataflow with every codelist it references could be tens of MB.

## Decision

1. **SDMX-ML is read at run time.** `get_dataset_structure` and `list_dataset_codes` read
   Eurostat's structure queries, `dataflowQuery` and `contentConstraintQuery`, in SDMX-ML,
   through `api.sdmx.dataflow_query` and `api.sdmx.content_constraint_query`, and the
   private module `_sdmx_ml.py` reads them (sdk-core ADR-0020, decision 3). It stands
   outside `parse/`, which holds one module per file kind (sdk-core ADR-0020, decision 1),
   since it parses no file but an answer held in memory. Amended by
   https://github.com/xippios/sdk-eurostat/issues/133: the reader moved there from
   `parse/sdmx_structure.py`.
2. **The standard library's parser, no DOCTYPE.** The parser is `xml.etree.ElementTree`, with
   no new dependency. An answer is data from outside, so a document with a document type
   declaration is refused where the declaration starts, by a first pass of
   `xml.parsers.expat` over the prolog alone, before ElementTree reads it: no entity is
   declared or expanded and no external resource is read, and the refusal takes the time
   of the prolog, whatever the declaration holds. Eurostat's answers carry none.
3. **One request on the main base, two on the Comext base.** On the main base the dataflow
   with `references=descendants&detail=referencepartial` answers the data structure, the
   concepts and the codelists cut to the codes the dataset uses, in one request. On the
   Comext base, a `DS-` dataset, the dataflow with `references=children` answers the data
   structure, and the content constraint the codes it holds; their labels come from the
   codelists that `list_codes` reads, the package's copy in English without a request.
4. **Two tools.** `get_dataset_structure` answers one record, the dataset's title, last
   updates, number of values, first and last period and its dimensions in key order with
   their codelists and numbers of codes; `list_dataset_codes` the codes themselves, one row
   each, narrowed by a dimension or a search. A trade dataset's codes would cut one answer
   with no way to the rest.

## Consequences

- Core's client caches JSON answers alone, so a structure is asked again at each call, and
  neither tool is paged: a second page would send its requests again (sdk-core ADR-0047, as
  amended). Each tool's description states the most requests one call sends.
- The package parses XML at run time. A change of Eurostat's SDMX-ML shows in the parser's
  tests on the guide's samples and the recorded answers, and in the live tests of both tools.
- A sample of DS-045409's content constraint, cut by whole elements by a script, stands in
  for its answer of about 1 MB, which is over the fixture cap (conventions §10).
