# Layout

The files that every source of the family holds are laid out once, in the tree of
sdk-template's README,
[What gets generated](https://github.com/xippios/sdk-template/blob/main/README.md#what-gets-generated).
This file holds what `xippios-eurostat` adds to that tree, a module, a task file, a
script or a test of its own, each with what it holds, and the change that adds one updates it.

The import path is `xippios.eurostat` (sdk-core ADR-0006); `src/xippios/` is a
namespace package.
Where the API's operation ids repeat across its services, `api/` keeps one module per service
instead, named after the service, and this file says so (conventions §2).

```
src/xippios/eurostat/
  _client.py       the one client of both base URLs, url_for, which sends a DS- code to the
                   Comext base, codelist_bases, the order in which the two are asked for a
                   codelist, READ_TIMEOUT, twice core's, DATA_MEDIA_TYPES, the media type
                   of each form of a data query, and classify, which maps
                   EXTRACTION_TOO_BIG to core's QueryTooLarge, an answer Eurostat will
                   give asynchronously, a data query's in another form than it asked
                   for among them, to AsynchronousResponse, a SOAP fault at 400 or 404
                   to InvalidRequestError or NotFoundError and the page of Eurostat's
                   network for a URL too long to InvalidRequestError, and cached, whether
                   the cache holds the answer to a URL
  _sdmx_ml.py      read_structure, the SDMX-ML 2.1 structure message of an API answer, a
                   dataset's structure, or the navigation tree for the reference script,
                   read with ElementTree into SdmxStructure, a document type refused
                   (ADR-0001)
  errors.py        the Statistics API's fault model and its parsing, the SOAP fault's
                   too, for classify, and AsynchronousResponse, the InvalidRequestError of
                   an answer Eurostat will give asynchronously
  models.py        Cube, the JSON-stat 2.0 dataset, Codelist, Code, Dataset and Folder, a
                   leaf and a folder of the table of contents, SdmxCsvRow,
                   DataflowCollection, a list of dataflows in JSON, whose Dataflow reads as
                   a ComextDataflow under its own names, the Sdmx* models of a structure
                   message, DatasetStructure, DatasetDimension and DatasetCode,
                   SchemeCategory and Categorisation, a node of the navigation tree and
                   what stands in one, and the value sets written by hand, Lang, GeoLevel
                   and LeafType, and the data query's DataFormat, Detail, ReturnData and
                   Label
  api/
    statistics.py  getData, statistics/1.0/data/{datasetCode}: the cube with its updated
                   as printed, a PrintedCube
    sdmx.py        codeListQuery, one codelist in one version and language, with
                   code_list_url, the URL it sends, dataflowQuery and
                   contentConstraintQuery, a dataset's structure in SDMX-ML,
                   categorySchemeQuery and categorisationQuery, the navigation tree in
                   SDMX-ML, which the reference script alone reads, dataflowQuery in
                   JSON, dataflow_query_json, a list of dataflows, and dataQuery, a data
                   query with each of its settings streamed to a file in the form asked
    catalogue.py   getTocXml, the table of contents streamed to a file, which the reference
                   script alone reads
  parse/           one module per file kind, each exporting its one parser of a file
    sdmx_csv.py    parse_sdmx_csv, the SDMX-CSV 1.0 file that download_dataset writes with
                   format SDMX-CSV, gzip or plain, row by row, with TIME_PERIOD and
                   OBS_VALUE or without them, as detail writes it, and the package's own
                   _last_update_as_printed, the first row's LAST UPDATE as printed,
                   download_dataset's meta.vintage
    json_stat.py   parse_json_stat, the JSON-stat file that download_dataset writes with
                   format JSON, gzip or plain, read whole into a list of one Cube, and the
                   package's own _read_updated, its updated as printed and as read from one
                   read, download_dataset's meta.vintage and meta.published_at
  params.py        CODELISTS, each codelist's base and dimension, which get_data's check of a
                   filter's code reads (tasks.CHECKED_FILTERS), and the readers of the
                   packaged lists: packaged(), a list's file, datasets(), the table of
                   contents' leaves, folders(), its folders, dataflows(), the Comext base's
                   datasets, categories() and categorisations(), the navigation tree and
                   what stands in it, codes(), a codelist, list_info(), the index
                   lists.json
  reference/       the table of contents (toc) and its folders (folders), twelve codelists
                   of the main base and six of the Comext base (CXT_PRODCOM2_SOLD,
                   CXT_PRODCOM2_TOTAL, CXT_INDICATORS, CXT_NC, CXT_FREE_ISO,
                   CXT_EU_FLUX), the Comext base's list of its dataflows
                   (comext_dataflows), the navigation tree (categories) and what stands
                   in it (categorisations) and the index lists.json
scripts/
  refresh_reference.py   declares LISTS, the twenty-three lists, with the reader of the
                         table of contents, its leaves and its folders, the cut of the
                         samples and the cap of twenty-two requests a run; --samples
                         writes the samples under tests/fixtures/files/
  refresh_upstream.py    declares SNAPSHOT, its client of the website, the converter of the
                         user-guide pages and the rule that keeps a WADL file as recorded
  cut_constraint_sample.py  cuts DS-045409's content constraint, recorded whole, to the
                         sample tests/fixtures/content_constraint_query/DS-045409.json
  cut_navigation_samples.py  cuts the category schemes and the categorisations, recorded
                         whole, to the samples tests/fixtures/category_scheme_query/all.json
                         and tests/fixtures/categorisation_query/all.json
tests/
  fixtures/        recorded responses, <wrapper>/<case>.json; data_query/*_compressed.json
                   holds a gzip body, stored base64, and content_constraint_query/DS-045409.json,
                   category_scheme_query/all.json and categorisation_query/all.json each a
                   sample of its answer, cut by whole elements
  fixtures/files/  a sample of each file kind the parsers and the reference script read,
                   <kind>/<case>.*: toc/, codelist/, sdmx-csv/ and json-stat/
  test_client.py   classify against the recorded refusals and the documented ones, and the
                   order of the two bases for a codelist
  test_models.py   Cube against the recorded answers and JSON-stat's array forms built
                   from them, Lang, GeoLevel and LeafType against the snapshot's pages, and
                   DataFormat, Detail, ReturnData and Label against its data query's page
                   and the Open API document
  test_navigation.py  read_structure on the navigation tree's samples, their cut, the two
                   wrappers, and list_categories and list_categorisations
  test_observed.py docs/upstream/OBSERVED.md as committed: each note's probe and sample, a
                   note for each lookup and structure query settled on its answer,
                   no dated note of what Eurostat answered outside it, each citation
                   of a note by its heading, and the packaged version that one note names
  test_parse.py    parse_sdmx_csv on the samples under tests/fixtures/files/sdmx-csv/ and
                   the guide's layouts, parse_json_stat and _read_updated on the sample
                   under tests/fixtures/files/json-stat/, and the one parser each module
                   exports
  test_readme.py   README.md's scope against the snapshot's WADL files and guide pages:
                   each documented operation once, in the numbers the scope gives, each
                   parameter and each form of format that a task takes or the scope places
                   beside it, each element of a leaf that no field of Dataset holds, what
                   a leaf's source is, the two lookups that Eurostat no longer supports, the
                   four structure queries each served or left out, the two country lists
                   against the packaged ones, and the api package's docstring against the
                   wrappers, endpoint constants and folders of recordings
  test_refresh_reference.py  the reference script's declaration, readers and cuts, and the
                   frame's run of it, offline
  test_refresh_upstream.py   the snapshot's declaration and hooks, offline
  test_structure.py          read_structure on the guide's samples and the recorded
                   answers, its refusal of a document type, the sample's cut, the two
                   wrappers, and get_dataset_structure and list_dataset_codes
docs/upstream/
  OBSERVED.md      what upstream does but never documents, each note with its evidence
```
