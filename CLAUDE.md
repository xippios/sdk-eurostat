# sdk-eurostat — instructions for Claude Code

`xippios-eurostat` wraps Eurostat dissemination API as a typed Python client, an MCP server
and FastAPI routes, built on `xippios-core`. This file holds what an agent needs to work on
the package: what it wraps, its layout, its commands and what only it knows. The documents it
follows, sdk-core's conventions among them, are listed under
[`## Documents` in the README](README.md#documents); read them before you change a file. The
rules that no change breaks stand in `.claude/rules/never.md`, which Claude Code loads with
this file.

## What this package wraps

| | |
| --- | --- |
| Upstream | Eurostat dissemination API, https://ec.europa.eu/eurostat/web/main/data/database |
| API base URL | `https://ec.europa.eu/eurostat/api/dissemination`, and `https://ec.europa.eu/eurostat/api/comext/dissemination` for the Comext and Prodcom datasets: a dataset or flow code that starts with `DS-` is requested on the Comext base, every other on the main one (`docs/upstream/user-guide/api-detailed-guidelines/prefixed-datasets.md`); one client serves both, `_client.url_for` applies the rule; a wrapper that takes `base_url` asks the base it names, as `scripts/refresh_reference.py` asks the Comext base for the flow `all`, its list of dataflows, and `list_codes` a codelist's base |
| Documentation | https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-introduction, snapshotted in `docs/upstream/` |
| Credentials | none; the API is open |
| Rate limit | 30 requests per minute, burst 1; a self-imposed pace, upstream documents no rate in numbers (sdk-core ADR-0033); the user guide states a fair-use rule without a number: past thresholds it does not give on concurrent requests, requests and extraction cost per day, 7 and 30 days, requests are answered asynchronously (`docs/upstream/user-guide/api-detailed-guidelines/asynchronous-api.md`, "Fair use of the service"); enforced client-side in `_client.py` |
| Write tools | no, this package is read-only |
| Files | parsed in `parse/`, one module per file kind: the SDMX-CSV 1.0 file that `download_dataset` writes with `format="SDMX-CSV"`, plain by default and gzip-compressed with `compressed=True`, the file kind `sdmx-csv`, read row by row by `parse/sdmx_csv.py` with the standard library's `gzip` and `csv` and core's `decode_csv`, with `TIME_PERIOD` and `OBS_VALUE` or without them, as `detail="serieskeysonly"` or `"nodata"` writes it; the JSON-stat dataset that it writes with `format="JSON"`, the file kind `json-stat`, gzip or plain, read whole into a list of one `Cube` by `parse/json_stat.py`; the parser tests read the samples under `tests/fixtures/files/`, those of `sdmx-csv/` and `json-stat/`, the bodies of recorded data queries, and of two of the answers `scripts/refresh_reference.py` reads (`toc/`, `codelist/`), their provenance in its `README.md` (sdk-core ADR-0020); the script's third answer, the Comext base's list of its dataflows in JSON, is read by `models.DataflowCollection`, its recording under `tests/fixtures/dataflow_query/`; its fourth and fifth, the category schemes and the categorisations in SDMX-ML, are read by `_sdmx_ml.py`, their samples under `tests/fixtures/category_scheme_query/` and `tests/fixtures/categorisation_query/`; and at run time one kind of answer, the SDMX-ML structure message of the SDMX 2.1 API's queries for a dataset's structure, read by `_sdmx_ml.py` too, outside `parse/`, which holds the parsers of files alone, with the standard library's `ElementTree`, which refuses a document type declaration (ADR-0001) |

The snapshot listed in `docs/upstream/FETCHED.md` is the reference for names, parameters and
semantics; a wrapper is never written from memory of the API.

## Layout

What this package adds to the family's tree, and its import path, stand in `docs/layout.md`,
imported here:

@docs/layout.md

## Commands

```bash
uv sync --all-extras
uv run pytest                      # offline, replays the fixtures
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pre-commit run --all-files
python3 -I scripts/adr_index.py --check   # the index matches the records in docs/adr/
uv run pytest -m live --tb=short --assert=plain   # needs XIPPIOS_LIVE_TESTS=1

uv run xippios-eurostat-mcp   # stdio; add --http for streamable HTTP
```

`.github/workflows/live.yml` runs the live tests nightly at 04:59 UTC, a time derived from
the slug, and on demand; a pull request never runs them.
Its `uv run pytest -m live --tb=short --assert=plain` step reads no secret: the API needs no
key.
Every live run takes `--tb=short --assert=plain`, since the log of `live.yml` is public:
the first keeps a failing test's frame arguments out of it, a raw upstream payload among
them, and the second the values a failed `assert` compares. A live test asserts on shapes
and counts, never on a raw payload.

## Template updates

This repository is generated from sdk-template, at the tag `.copier-answers.yml` records. A
template release reaches it in a pull request of its own, with
`uvx --from 'copier>=9.19' copier update --defaults --vcs-ref=<tag>` (conventions §15). The
update never overwrites a file this package fills, those that `_skip_if_exists` lists in
sdk-template's [`copier.yml`](https://github.com/xippios/sdk-template/blob/main/copier.yml),
and sdk-template's
[CHANGELOG](https://github.com/xippios/sdk-template/blob/main/CHANGELOG.md) says, per
release, what to port into those by hand in the same pull request.

The update writes every other file it renders again, since they are the template's,
`.claude/rules/never.md` among them. This package keeps no text of its own in them, the
docstring of `mcp.py` included: its own words go into a file it fills. A line it has to
add to one, such as a dependency in `pyproject.toml`, the update carries into the new
render, silently where the release leaves the lines around it alone and as a conflict
where it changes them.

## Eurostat dissemination API specifics

The packaged codelists come from both bases: `params.CODELISTS` names each one's base and
the dimension it feeds, the packaged file's `param`. The twelve of the main base keep the
path they were fetched from as `endpoint` (`sdmx/2.1/codelist/ESTAT/GEO`); the six of the
Comext base, the Prodcom datasets' `product` and `indicators` lists and the trade
datasets' `product`, `reporter` and `flow` lists, the full URL
(`https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/codelist/ESTAT/CXT_INDICATORS`),
since the path alone names the main base's operation (conventions §4, as
https://github.com/xippios/sdk-eurostat/pull/13 decided).
CXT_FREE_ISO feeds `partner` too; its `param` is `reporter`, the first of the two in the
data structures' order.
Five lists ship beside the codelists. Four come from the main base, their `endpoint` a
path: the table of contents (`toc`) and its folders (`folders`), cut from one answer, and
the navigation tree's category schemes (`categories`) and categorisations
(`categorisations`). The Comext base's list of its dataflows (`comext_dataflows`) has the
full URL.
`scripts/refresh_reference.py --only <file> [<file> ...]` refreshes the lists of those
files (`--only statinfo`) and keeps every other list's file, `lists.json` record and
provenance row, but `toc` and `folders` are refreshed together, from one request, and
`categories` and `categorisations` together, from two, whichever is named; the index's
`fetched` is the latest among all lists.

What Eurostat does that its documentation does not state stands in
`docs/upstream/OBSERVED.md` once, each note with the probe that showed it: the empty cube
for a code that matches nothing, the shapes of its refusals and of its asynchronous
answers, how the Comext base judges a query's size before its dimensions, the page that
refuses a URL too long, the two lookups of the Statistics API that are no longer
supported, SDMX-CSV's media type, the file that a queued query is answered with later, a
whole dataset without a key, the cell that `label=both` writes, a codelist's one version,
the main base's refusal of CXT_FREQ, the English labels of a codelist in French or German,
the codelists that the Comext base's data structures name, the SOAP fault of a structure
query, what a Comext dataflow lacks, the Comext base's list of its dataflows in JSON, the
data structure query and the concept scheme query that repeat the dataflow, the category
schemes and the categorisations beside the table of contents, a leaf's empty number of
values, its short description, its source and the sub-title it lacks, the Comext base's
HTTP 404 for the table of contents and the website's request budget. This section holds
what the package does with it and cites a note by its heading.

`get_data` checks before its request the codes of each filter whose dimension exactly one
packaged codelist of the dataset's base feeds (`tasks.CHECKED_FILTERS`): a code the
codelist lacks, `XX` or one that Eurostat removed or renamed after the packaged fetch, is
refused with core's `UnknownCode`, which says that nothing was sent and names the codes of
that codelist closest to it by their text, a hint and no successor. `product`, which three
codelists feed, `partner`, the `param` of no packaged list, and a dimension of one base on a
dataset of the other are sent unchecked, and no check reads `download_dataset`'s `key`. A
cube that holds no cell raises `NotFoundError` after the request: Eurostat answers so a
code that the dataset does not use ("A code that matches nothing answers an empty cube"),
as `DS-059359_AT_20158000_indicator_not_in_dataset` replays, and the calls of the recorded
empty cubes of `XX`, `unknown_code` and `DS-059358_unknown_code` are refused before their
request.

Comext's trade datasets DS-045409 (EU trade since 1988 by HS2-4-6 and CN8) and DS-059341
(international trade of EU and non-EU countries since 2002 by HS2-4-6) name the same
codelists ("The Comext base's datasets take these codelists"): CXT_FREQ (`A`, `M`; not
packaged), CXT_FREE_ISO for `reporter` and `partner`, CXT_NC for `product`, CXT_EU_FLUX
for `flow` and CXT_INDICATORS, in the positional order
freq.reporter.partner.product.flow.indicators, the order of `download_dataset`'s key for
them. `classify` refuses an answer that Eurostat will give asynchronously with
`errors.AsynchronousResponse`, an `InvalidRequestError`: the Statistics API's by its label
(`errors.asynchronous_fault`; "The asynchronous answer comes as an `error` array"), before
its HTTP 413 refusal of `EXTRACTION_TOO_BIG`, which shares its id and status and is core's
`QueryTooLarge`, and a data query's by its media type, the envelope that queues it ("A data
query to be queued answers HTTP 200 with its envelope") or any answer in another form than
its `format` asked for, or than SDMX-ML 2.1 Generic without one. The package does not poll:
the refusal says to send the same request again later, when Eurostat answers a queued data
query with the file it prepared ("A queued data query sent again later is answered with the
file"), or to narrow it. A
Comext trade dataset is served filtered only (`prefixed-datasets.md`); Eurostat answers up
to 500,000 estimated cells at once, queues up to 5,000,000 and refuses more with HTTP 413
(`asynchronous-api.md`), stating its estimate and its limit, which `QueryTooLarge` carries.
The Comext base judges a query's size before its dimensions ("The Comext base judges a
query's size before its dimensions"), so where it refuses a filtered `DS-` query of
`get_data` as too large or queues it, `get_data` asks for the dataset's dataflow, one more
request, and raises `InvalidRequestError` naming the first filter, in the caller's order,
that is no dimension of the dataset, with the dimensions it has; where every filter names
a dimension, only time is filtered or the dataflow cannot be read, Eurostat's refusal
stands.
`list_codes` serves CXT_NC whole: its lettered codes (`1507XXXX`, `15SSS421`) are
Eurostat's positions for trade no regular code holds, and its one code of five characters is
`TOTAL`.

The client's cache keeps a body of up to 16 MiB (`_client.CACHE_MAX_BYTES`), twice core's
8 MiB (conventions §6): CXT_NC is about 6 MB with English labels and in French or German may
pass 8 MiB, and `list_codes` is paged over MCP, each page after the first answered from the
cache without a request, the base whose answer the cache holds asked first (conventions §8;
sdk-core ADR-0061, decision 9). A body over the bound is fetched again for each page.

The client waits 120 seconds for the next bytes of an answer (`_client.READ_TIMEOUT`),
twice core's 60, since the user guide says that a large cube can take up to one minute
(`docs/upstream/user-guide/api-getting-started/api.md`). A URL longer than Eurostat's
network takes is answered with an HTML page at HTTP 400 that names `invalid_request`, no
fault of the API, which `classify` refuses with `InvalidRequestError` naming the length of
the URL sent ("A URL too long is answered with a page of Eurostat's network"); another page
at HTTP 400 stays core's `UpstreamError`.

`download_dataset` takes each setting of the data query by the name that the user guide,
the WADL or the Open API document gives it, in snake case, and each left at its default
sends nothing, for Eurostat's own default (conventions §2; sdk-core ADR-0060, decision 8):
without `format` SDMX-ML 2.1 Generic, and without `compressed` the plain file. `format`
takes each of the guide's four values, `DataFormat`. `lang` takes `Lang`'s capitals, as
`get_data` does, and sends the data query's small letters; `compressed=True` asks for any
form gzip-compressed, since the guide documents the parameter for the data query without
naming a form, as it names SDMX-CSV and TSV for `returnData`, and `compressed=False`
leaves it out, since the guide documents `compressed=true` alone; `provider_ref` is the
path's segment after the key and takes a key. The release comes from the file through
the parser module of its form: an SDMX-CSV file's first `LAST UPDATE`, which Eurostat
prints without a zone, read with the header and that row alone, and a JSON-stat
dataset's `updated`, with its zone, by `parse.json_stat._read_updated`, which reads the
file whole once, as JSON is read, without the cube. No parser reads the other three
forms, so a file in one of them gives no release, and a note says so
(`tasks.UNREAD_FORMS`). With `label="both"` each cell of a dimension holds its code and its
name, which `parse_sdmx_csv` reads as written ("A data query with `label=both` writes a
code and its name in one column").

`get_dataset_structure` and `list_dataset_codes` read a dataset's structure in SDMX-ML, the
one form that holds it (ADR-0001), through `api.sdmx.dataflow_query` and
`api.sdmx.content_constraint_query`, which take the base as `base_url` as
`code_list_query` does. On the main base the dataflow with `references=descendants` and
`detail=referencepartial` answers all of it in one request, its codelists cut to the codes
the dataset uses. A `DS-` dataset's dataflow with its codelists could be tens of MB, so the
Comext base is asked for the dataflow with `references=children` and for the content
constraint, the codes it holds, and their labels come from `list_codes`, which reads its
packaged copies in English without a request ("A dataflow of the Comext base carries none of
the `OBS_` annotations"). Core caches no answer in SDMX-ML, so neither tool is paged
and each description states the most requests one call sends. `classify` reads a SOAP fault
on any path, a codelist's too, at HTTP 404 as `NotFoundError` ("A structure query answers
an unknown dataflow with a SOAP fault"), and at HTTP 400 as `InvalidRequestError` with
Eurostat's fault, or `NotFoundError` where its faults are all 100, as the user guide's FAQ
and fault table have them. No task calls `api.sdmx.category_scheme_query` or
`api.sdmx.categorisation_query`: `scripts/refresh_reference.py` asks them for the
navigation tree, in SDMX-ML too, and `list_categories` and `list_categorisations` read its
packaged copies without a request, as https://github.com/xippios/sdk-eurostat/issues/168
decided ("The category schemes hold a tree that the table of contents lacks"; "The
categorisations place datasets where the table of contents does not").

Three kinds of fixture beyond the recorded `<wrapper>/<case>.json`:

`tests/fixtures/data_query/*_compressed.json` holds a gzip file as its body, which no grep
reads: it is stored base64 (`body_base64`, recorded with `Scrub(allow_binary=True)`) and
decompresses to the plain recording beside it, byte for byte, which `tests/test_parse.py`
checks.

`tests/fixtures/files/<kind>/<case>.*` are the parser tests' samples, never written by
hand: `toc/` and `codelist/` of the answers `scripts/refresh_reference.py` reads, cut by
its `--samples` run from the answers it packaged; `sdmx-csv/` and `json-stat/` the
response bodies of the recorded `tests/fixtures/data_query/` exchanges, byte for byte.
`tests/fixtures/files/README.md` gives each one's release, URL, sha256 and fetch time
(sdk-core ADR-0020 decision 6).

`tests/fixtures/content_constraint_query/DS-045409.json` is a sample, never written by hand:
DS-045409's content constraint answers about 1 MB, over the cap, so
`scripts/cut_constraint_sample.py` cuts the answer recorded whole by whole elements as it
has them, every key value but `product`'s, which keeps the codes of CN chapter 12, and marks
it `sample: true` with the whole answer's `original_bytes` and `sha256` (conventions §10).
`tests/fixtures/category_scheme_query/all.json` and
`tests/fixtures/categorisation_query/all.json` are two more, of answers of about 1.6 MB and
24 MB, which `scripts/cut_navigation_samples.py` cuts and marks alike: it keeps the
category schemes of `KEPT_SCHEMES` and the categorisations in a category of
`KEPT_TARGETS`, each whole. Each of the three keeps the recorded request, headers and
`recorded_at`, its provenance; a test of it asserts shapes, never its sizes.
