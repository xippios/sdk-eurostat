# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/) (pre-1.0: breaking changes bump the minor).

## [0.5.1] - 2026-12-28

### Added

- `api.sdmx.category_scheme_query` and `api.sdmx.categorisation_query` call the SDMX 2.1 API's `categorySchemeQuery`
  and `categorisationQuery`, `category_scheme_query("ESTAT", "all")` for every category scheme, and return core's
  `Answer` around an `SdmxStructure`.
  That model gains `category_schemes`, `categorisations` and `prepared`, the time that Eurostat prepared the answer,
  and holds the new models `SdmxCategoryScheme`, `SdmxCategory`, `SdmxCategorisation` and `SdmxCategoryRef`.
  `category_scheme_path` and `categorisation_path` give the operations' paths, and `CATEGORY_SCHEME_ENDPOINT` and
  `CATEGORISATION_ENDPOINT` their names.
  (https://github.com/xippios/sdk-eurostat/issues/182)
- `folders()`, `categories()` and `categorisations()` of `xippios.eurostat.params` return the packaged records that
  `list_folders`, `list_categories` and `list_categorisations` search, each a `Folder`, a `SchemeCategory` or a
  `Categorisation`, new models of `xippios.eurostat.models`.
  The constants `FOLDERS`, `CATEGORIES` and `CATEGORISATIONS` name the lists, as in `packaged(FOLDERS)`.
  `ListInfo` gains `prepared`, the time that Eurostat prepared the answer behind the categories or the
  categorisations, which is `None` for every other list.
  (https://github.com/xippios/sdk-eurostat/issues/182)
- `list_datasets` answers a leaf's `source`, the institution that Eurostat names for its data: Eurostat itself on
  most leaves and another one, alone or beside it, on some.
  The text comes in English as Eurostat prints it, `search` does not read it, and the package does not judge a
  dataset's reuse by it.
  (https://github.com/xippios/sdk-eurostat/issues/169)
- `list_categories` and `list_categorisations` answer Eurostat's navigation tree, with what the table of
  contents lacks: the tree of pre-defined tables, the saved extractions of a dataset and the links to the
  Comext base's datasets.
  Both read copies that ship with the package, without a request, and `search` narrows what they answer.
  The MCP tools are `eurostat_list_categories` and `eurostat_list_categorisations`.
  (https://github.com/xippios/sdk-eurostat/issues/168)
- `list_folders` finds the folders of Eurostat's table of contents, each with its code, its English title and the code
  of the folder above it, from the package's copy and without a request.
  Its `search` keeps a folder whose code, title or folder above holds the text, and the MCP tool is
  `eurostat_list_folders`.
  (https://github.com/xippios/sdk-eurostat/issues/154)
- `list_datasets` answers a leaf's `short_description`, the English text that says what a pre-defined table
  shows, and its `folder`, the code of the folder the leaf stands in.
  The text comes as Eurostat prints it, with HTML in some, and is `None` on every dataset.
  The package's copy of the table of contents is fetched anew with them, so datasets that Eurostat added since 0.5.0 are
  found too and those it removed are gone.
  (https://github.com/xippios/sdk-eurostat/issues/155)

### Changed

- Over MCP a page of `eurostat_list_datasets` holds fewer leaves, about 100 on the first one without `search` where it
  held about 120, since each leaf carries its short description, its folder and its source too.
  The cap is still 200 rows or 64 KB, and the note of a cut answer names the `offset` to continue with, as before.
  (https://github.com/xippios/sdk-eurostat/issues/182)
- Every packaged list is fetched anew, on 2026-12-28.
  `list_dataflows` answers newer times of update for ten of the Comext base's eleven dataflows, `update_data` and
  `update_structure` of 2026-12-15 or 2026-12-16. Every codelist but UNIT and CXT_NC keeps the codes and the labels
  that it had in 0.5.0, CXT_INDICATORS at version 54.0 where it was 51.0.
  (https://github.com/xippios/sdk-eurostat/issues/157)
- The tests say in their docstrings which recorded body, sample or text is an input of the test, also where a route of
  the same test serves it, and which answer is composed for it. A comment in `models.py` names the four queries whose
  SDMX-ML messages the package reads. No answer of the package changes.
  (https://github.com/xippios/sdk-eurostat/issues/177, https://github.com/xippios/sdk-eurostat/issues/188)
- `CLAUDE.md` names the packaged lists beside the codelists and the ones that a refresh fetches together, the
  notes that `docs/upstream/OBSERVED.md` gained, and the samples and tasks of Eurostat's navigation tree.
  No answer of the package changes.
  (https://github.com/xippios/sdk-eurostat/issues/162)
- The README's scope leaves out the SDMX 2.1 API's `dataStructureQuery` and `conceptSchemeQuery`, which repeat
  what `get_dataset_structure` reads already, so 13 of the main base's 24 documented operations are in scope.
  (https://github.com/xippios/sdk-eurostat/issues/161)
- The packaged codelists UNIT and CXT_NC hold what Eurostat served on 2026-12-28, at versions 86.0 and 12.0.
  UNIT gains `C_RCH_M` and `C_RCH_A`, the contributions to the monthly and to the annual rate of change, which
  `get_data` now takes in a `unit` filter. CXT_NC, the products of the Comext trade datasets, gains 33 codes, and
  154 of its codes have a new label.
  (https://github.com/xippios/sdk-eurostat/issues/152)
- The README's scope leaves out the Statistics API's `getGeoCategoricalResponse` and
  `getCountryLabelResponse`, which Eurostat no longer supports. `get_data` with `geo_level` answers the geo
  codes of one level that a dataset holds, and `list_codes("geo")` a country's label.
  (https://github.com/xippios/sdk-eurostat/issues/160)

## [0.5.0] - 2026-12-04

### Added

- `download_dataset(..., format="JSON")` writes the dataset as JSON-stat, which the new
  `xippios.eurostat.parse.parse_json_stat` reads whole into a list of one `Cube`, telling a
  gzip file from a plain one by its first bytes. Its `meta.vintage` and
  `meta.published_at` come from the dataset's `updated`, with Eurostat's zone.
  (https://github.com/xippios/sdk-eurostat/issues/39)
- `download_dataset` takes every setting of the data query: `provider_ref`,
  `first_n_observations`, `detail`, `return_data`, `lang`, `label`, `format` and `compressed`,
  each left out by default, for Eurostat's own. `detail`, `return_data`, `label` and `format`
  take the new value sets `Detail`, `ReturnData`, `Label` and `DataFormat` of
  `xippios.eurostat.models` or their values as text, `lang` takes `Lang`, and a value outside
  its set is refused before the request.
  (https://github.com/xippios/sdk-eurostat/issues/39,
  https://github.com/xippios/sdk-eurostat/issues/122)
- `xippios.eurostat.errors.AsynchronousResponse`, an `InvalidRequestError`, is raised where
  Eurostat will answer a query asynchronously, which the package does not poll: the Statistics
  API's `ASYNCHRONOUS_RESPONSE` and the SDMX API's envelope that queues a download. An
  `except InvalidRequestError` catches it as before.
  (https://github.com/xippios/sdk-eurostat/issues/45)
- `api.sdmx.dataflow_query_json` calls the SDMX 2.1 API's `dataflowQuery` in JSON and returns
  its list of dataflows, `dataflow_query_json("ESTAT", "all", base_url=COMEXT_BASE_URL)` for
  the datasets of the Comext base. A DS- id goes to that base by itself.
  (https://github.com/xippios/sdk-eurostat/issues/36)
- `Dataset` carries `metadata_html`, the link to the page that explains the dataset, its
  reference metadata, from the table of contents, and a Comext dataset carries its
  dataflow's `esms_html`. Each is `None` where Eurostat gives none.
  (https://github.com/xippios/sdk-eurostat/issues/40)
- `list_dataflows` lists the trade and production datasets of the Comext base,
  `list_dataflows(search="DS-")` say, from the package's copy of that base's list of its
  dataflows, which the table of contents that `list_datasets` reads does not hold. Each is a
  `ComextDataflow` under its dataflow's own names: `id`, `label`,
  `dissemination_object_type`, `update_data` and `update_structure` with the zone that
  Eurostat prints, and `esms_html`. Over MCP it is the tool `eurostat_list_dataflows`, and
  `meta.vintage` is the list's `updated` as Eurostat prints it.
  (https://github.com/xippios/sdk-eurostat/issues/36,
  https://github.com/xippios/sdk-eurostat/issues/125)
- `list_datasets(search=...)` reads a leaf's `path` beside its code and title, so a folder's
  English title, `"Milk and milk products"` say, keeps the leaves below it, in the folders
  under it too. `search` is its one argument, since the table of contents takes none.
  (https://github.com/xippios/sdk-eurostat/issues/58,
  https://github.com/xippios/sdk-eurostat/issues/123)
- `get_dataset_structure(dataset_code)` describes a dataset: its title, last updates, number of
  values, first and last period, and its dimensions in key order, each with its label, its
  codelist and how many codes the dataset holds. It reads Eurostat's structure in SDMX-ML, one
  request, two for a `DS-` dataset, and an unknown dataset raises `NotFoundError`.
  (ADR-0001, https://github.com/xippios/sdk-eurostat/issues/41)
- `list_dataset_codes(dataset_code)` lists the codes a dataset holds, one row each with its
  dimension and label, narrowed by `dimension` and `search`: the values its filters take,
  fewer than its codelists hold. A `DS-` dataset's codes come from its content constraint and
  their labels from the codelists that `list_codes` reads.
  (ADR-0001, https://github.com/xippios/sdk-eurostat/issues/41)
- `list_codes` lists any of Eurostat's codelists by its id, `list_codes("na_item")` say, where
  it listed the eighteen that the package carries. Another one is asked of Eurostat, with two
  requests at most, and cached for five minutes, and the eighteen come from the package in
  English, as before. Its `meta.endpoint` is `codeListQuery`, and a page after the first over
  MCP sends no request, on either base.
  (https://github.com/xippios/sdk-eurostat/issues/35,
  https://github.com/xippios/sdk-eurostat/issues/59,
  https://github.com/xippios/sdk-eurostat/issues/128,
  https://github.com/xippios/sdk-eurostat/issues/129)
- `list_codes` takes `lang`, `"EN"`, `"FR"` or `"DE"`, the language of the labels, and
  `version`, one version of a codelist such as `"3.0"`, or `"latest"` for the newest where the
  package's copy may be older. Left out, `version` answers the package's copy of a packaged
  codelist in English, and `meta.request` names both.
  (https://github.com/xippios/sdk-eurostat/issues/35,
  https://github.com/xippios/sdk-eurostat/issues/130)

### Changed

- The package docstring of `xippios.eurostat.api` names each of its seven wrappers, the five
  endpoint constants and the folders of their recordings, among them `dataflow_query_json`,
  the second function on `dataflowQuery`. No answer of the package changes.
  (https://github.com/xippios/sdk-eurostat/issues/148)
- The docstrings of `scripts/refresh_reference.py` say that a packaged leaf of the table of
  contents is its `Dataset` whole, as `dump_upstream` writes it. Two of them, `toc_list`'s
  and that of the constant `DATAFLOW_TIMES`, now removed with its filter, named update times
  that `Dataset` does not have, `UPDATE_DATA` and `UPDATE_STRUCTURE`. The packaged
  `toc.json` is unchanged.
  (https://github.com/xippios/sdk-eurostat/issues/134,
  https://github.com/xippios/sdk-eurostat/issues/137)
- `parse_sdmx_csv` reads a file without `TIME_PERIOD` and `OBS_VALUE`, as
  `detail="serieskeysonly"` or `"nodata"` writes it: `SdmxCsvRow.time_period` and
  `obs_value` are `None` there, and stay text for every file the earlier calls wrote.
  (https://github.com/xippios/sdk-eurostat/issues/39)
- `download_dataset`'s refusal of a queued query says to send the same request again later,
  when Eurostat answers it with the file it prepared meanwhile, or to narrow it. It said to
  narrow it alone.
  (https://github.com/xippios/sdk-eurostat/issues/45)
- The client waits 120 seconds for the next bytes of an answer, where it waited core's 60:
  Eurostat's user guide says that a large cube can take up to one minute.
  (https://github.com/xippios/sdk-eurostat/issues/48)
- The packaged lists are refreshed on 2026-12-03, all twenty in one run. The table of
  contents, now `creationDate` `20261203T1000`, holds 10,464 leaves where it held 10,461:
  seven datasets came and six left, and the leaves of two folders moved to new paths, as
  Eurostat changed them. Seventeen of the eighteen codelists and the Comext base's list of
  its dataflows keep their codes and labels, with newer fetch times, and CXT_INDICATORS is
  version 51.0, while UNIT, refreshed again on 2026-12-04, gained the code `PC_ENT_AI_SANY`
  and is version 85.0.
  (https://github.com/xippios/sdk-eurostat/issues/36,
  https://github.com/xippios/sdk-eurostat/issues/141)
- The client's cache keeps answers of up to 16 MiB, where it kept 8, so that the products of
  Comext's trade datasets with French labels are not fetched again for each page. A cube of
  `get_data` between the two sizes is kept for five minutes too, within the cache's 64 MiB.
  (sdk-core ADR-0061, https://github.com/xippios/sdk-eurostat/issues/35)

### Fixed

- `Cube` reads a dimension's `category.index` and the cube's `status` as arrays too, the
  other form that JSON-stat 2.0 allows for each, where it refused them. `observations()`
  reads both forms alike.
  (https://github.com/xippios/sdk-eurostat/issues/48)

### Breaking

- `download_dataset` leaves `format` and `compressed` out by default, for Eurostat's own
  default, a plain SDMX-ML 2.1 Generic file, where it asked for gzip-compressed SDMX-CSV, and
  `format="SDMX-CSV", compressed=True` asks for the file it wrote before. `format` takes each
  of the guide's four forms, and a file in one that no parser reads gives `meta.vintage` and
  `meta.published_at` as `None`, with a note.
  (https://github.com/xippios/sdk-core/issues/657,
  https://github.com/xippios/sdk-eurostat/issues/122)
- `xippios.eurostat.parse.sdmx_csv` exports `parse_sdmx_csv` alone, the one parser of its
  file kind: `last_update_as_printed` is the package's own, and `api.sdmx.DATA_FORMAT` is
  gone with the default it named. A download's `meta.vintage` holds the text it gave.
  (https://github.com/xippios/sdk-eurostat/issues/127)
- A refusal of the SDMX API at HTTP 400 written as a SOAP fault, as `download_dataset` gets
  for a code that the dataset's structure does not allow in its `key`, raises
  `InvalidRequestError` with Eurostat's fault, and its fault 100, no results, `NotFoundError`.
  It was core's `UpstreamError`, so an `except UpstreamError` no longer catches it.
  (https://github.com/xippios/sdk-core/issues/658,
  https://github.com/xippios/sdk-eurostat/issues/110)
- A request whose URL is too long for Eurostat's network, such as a `get_data` filter of
  thousands of codes, raises `InvalidRequestError` with the length of the URL sent and how to
  send fewer codes. The page that Eurostat's network answers in place of its API was core's
  `UpstreamError`, so an `except UpstreamError` no longer catches it, and the route answers
  HTTP 422 where it answered 502.
  (https://github.com/xippios/sdk-core/issues/658,
  https://github.com/xippios/sdk-eurostat/issues/48)
- `get_data` names a filter that is no dimension of a `DS-` dataset, with the dataset's
  dimensions, where Eurostat refuses the query as too large or queues it without naming the
  filter, after one more request for the dataset's dataflow. It raises `InvalidRequestError`
  where the refusal as too large raised core's `QueryTooLarge`, so an `except QueryTooLarge`
  no longer catches it, while `except InvalidRequestError` does and the route's HTTP 422 is
  unchanged. Where every filter names a dimension, or the dataflow cannot be read,
  Eurostat's refusal stands.
  (https://github.com/xippios/sdk-core/issues/658,
  https://github.com/xippios/sdk-eurostat/issues/44)
- `list_codes` raises `NotFoundError` for a codelist that Eurostat does not hold, after both
  of its bases were asked, and names the closest packaged codelists. A codelist that the
  package does not carry raised `UnknownCode` without a request, so an `except UnknownCode` or
  `except InvalidRequestError` no longer catches an unknown one, and the route answers HTTP
  404 where it answered 422. `""`, `"."`, `".."` and `"all"`, refused without a request as
  before, raise `InvalidRequestError` itself and no longer its subclass `UnknownCode`, the
  route's HTTP 422 unchanged.
  (https://github.com/xippios/sdk-core/issues/658,
  https://github.com/xippios/sdk-eurostat/issues/35)

## [0.4.0] - 2026-11-28

### Added

- `xippios.eurostat.parse.sdmx_csv` exports `last_update_as_printed(path)`, the first row's
  `LAST UPDATE` of a downloaded SDMX-CSV file as Eurostat prints it, `"05/10/26 23:00:00"`,
  the text that `download_dataset` keeps as `meta.vintage`. It answers `None` for a file
  without a row.
  (https://github.com/xippios/sdk-eurostat/issues/99)
- `get_data`'s `meta.names` names each code of a checked filter with its label in the
  packaged codelist, `{"geo": {"AT": "Austria"}}`, under the key and the code as the caller
  gave them.
  (sdk-core ADR-0067, https://github.com/xippios/sdk-eurostat/issues/82)
- `eurostat_list_datasets` and `eurostat_list_codes` take `offset`, the rows of a cut
  answer already shown, and answer the rows after them by running the task again on its
  packaged table, which sends no request. The note of every page but the last names
  `search` and the `offset` to continue with, so an answer without a note is whole.
  (https://github.com/xippios/sdk-core/issues/314, https://github.com/xippios/sdk-eurostat/issues/82)

### Changed

- The README and the docstrings of `_client`, `errors`, `models`, `params` and `api.sdmx`
  cite the note of `docs/upstream/OBSERVED.md` that each fact rests on by its heading, where
  nine places named the file alone and two the notes as a group.
  (https://github.com/xippios/sdk-eurostat/issues/97)
- The text of `get_data`'s `filters` and the README name Eurostat's two country lists: GEO,
  the codelist of `geo`, writes Greece and the United Kingdom `EL` and `UK`, and
  CXT_FREE_ISO, the codelist of `reporter` and `partner`, writes them `GR` and `GB`.
  (https://github.com/xippios/sdk-eurostat/issues/52)
- The MCP server's instructions say what each tool lists, `eurostat_list_datasets` the
  datasets' codes and `eurostat_list_codes` the codes of eighteen codelists, and that the
  cube of `eurostat_get_data` lists the codes of any other dimension, where they promised a
  list tool for every value.
  (https://github.com/xippios/sdk-eurostat/issues/82)
- The packaged reference data are those of 2026-11-27, and `list_codes` no longer lists the
  codes Eurostat removed or renamed: MILKITEM 4.0 drops `FCA`, `PCA` and `PAT` and the units
  in the labels of `FAT`, `USM` and `UWM`, and STRUCPRO 11.0 writes `HLD_THS_NR` and
  `ANI_THS_NR` where 9.0 wrote `HOL` and `ANI`. GEO 29.0 labels `EUR` "Europe*" and lists
  `AM`, `AM_CAP`, `AZ` and `AZ_CAP` after `AD`, and the other fifteen codelists keep their
  records and versions. The table of contents that `list_datasets` reads, `creationDate`
  `20261126T2200`, holds 10,461 leaves, 7 more than on 2026-11-20 (34 added, 27 removed and
  1,066 changed in place, counted leaf by leaf at each code and folder path): its seven new
  codes are house price and rent datasets, `prc_hpi_reg_a` among them, and `road_if_rchtrat`
  is gone.
  (https://github.com/xippios/sdk-eurostat/issues/90)
- The upstream documentation snapshot is captured on core's frame, and
  `docs/upstream/FETCHED.md` takes the frame's form with a row of `OBSERVED.md` of its own.
  The user guide and the API documents are as on 2026-10-28, and the samples of
  `apro_mk_cola` carry Eurostat's update of 2026-11-05, which labels the code `FAT`
  "Fat content" where it read "Fat content (t)". The snapshot names the two pages of
  Eurostat's wiki, which require EU Login, and no longer requests them.
  (https://github.com/xippios/sdk-eurostat/issues/75)
- The answers of `get_data` are kept in core's cache for five minutes, the lifetime of every
  path, an expired answer dropped and the bodies held under core's bound of 64 MiB in all.
  (https://github.com/xippios/sdk-core/issues/479, https://github.com/xippios/sdk-eurostat/issues/82)
- The entry point's usage line and its error prefix name the command,
  `xippios-eurostat-mcp`, where they named the server, the help of `--allow-remote` takes
  core's one wording, and the server's instructions come from the tasks module,
  `tasks.MCP_INSTRUCTIONS`. The usage line changed with xippios-core 0.4.0 in 0.3.0, whose
  notes left it out, and 0.3.0's move of the bound to `xippios-core~=0.4.0` was a
  breaking change, which those notes carried under Changed.
  (https://github.com/xippios/sdk-core/issues/167, https://github.com/xippios/sdk-core/issues/476, https://github.com/xippios/sdk-eurostat/issues/79)
- The nightly live run compares each of the eighteen packaged codelists with the list
  Eurostat serves now, one request each, and leaves the table of contents out, since each of
  its leaves carries its dataset's last update. With its seven other tests the run asks for
  25 answers where 0.3.0's asked for 18, and the client's cache answers the second request
  for STATINFO when it comes within five minutes of the first. The refresh scripts run on
  core's frames, the snapshot through a client of Eurostat's website that waits as long as a
  429 asks.
  (https://github.com/xippios/sdk-eurostat/issues/54, https://github.com/xippios/sdk-eurostat/issues/55, https://github.com/xippios/sdk-eurostat/issues/56)
- A query that Eurostat refuses as too large, `EXTRACTION_TOO_BIG` at HTTP 413, raises
  core's `QueryTooLarge`, a subclass of `InvalidRequestError`, with Eurostat's estimate as
  `count` and its limit as `limit`, in `get_data` and `download_dataset` alike. Its message
  names the request, the estimate and the limit in core's words, and how to narrow the
  query. (https://github.com/xippios/sdk-core/issues/481, https://github.com/xippios/sdk-eurostat/issues/82)
- Every refusal of a call as given says `Nothing was sent.` after its first sentence:
  `get_data`'s of a filter, of `lang` or `geo_level` and of more than one time parameter,
  `download_dataset`'s of a key and of `dest`, `list_codes`'s of a codelist, which core's
  check of a packaged list now makes, and the MCP adapter's of an argument. A refusal of
  an answer names the request that was sent, and the refusals' classes are unchanged.
  (https://github.com/xippios/sdk-core/issues/481, https://github.com/xippios/sdk-eurostat/issues/50)
- The descriptions of `eurostat_get_data`, `eurostat_list_codes` and
  `eurostat_list_datasets` are their tasks' docstrings before `Args:`, each under 1,000
  characters, and the text of each of their arguments stands in the input schema.
  (https://github.com/xippios/sdk-core/issues/485, https://github.com/xippios/sdk-eurostat/issues/82)

### Removed

- `xippios.eurostat.enums` is removed: it held the template's empty `__all__` and no enum,
  since the package generates no enum from its nineteen packaged lists.
  `xippios.eurostat._client` no longer declares `API_KEY_ENV`, a key variable that no code
  read, and `ENV_VARS` names none. (https://github.com/xippios/sdk-template/issues/300)

### Breaking

- `list_codes` records `codelist` in `meta.request` as the caller gave it, `"geo"` for
  `list_codes("geo")`, where it recorded the packaged id, `"GEO"`. A caller that compares
  `meta.request["codelist"]` with the id reads it from `meta.endpoint`, which ends in the id.
  (https://github.com/xippios/sdk-eurostat/issues/96)
- `download_dataset` takes `flow_ref`, `start_period` and `end_period`, upstream's `flowRef`,
  `startPeriod` and `endPeriod`, in place of `dataset`, `since` and `until`, and its
  `meta.request` names `flow_ref`. A call that names `dataset`, `since` or `until` fails, and
  `key` stays second, by position or by name.
  (sdk-core ADR-0061, https://github.com/xippios/sdk-eurostat/issues/80,
  https://github.com/xippios/sdk-eurostat/issues/82)
- `get_data` raises `NotFoundError` for a cube that holds no cell, Eurostat's answer to a
  code the dataset does not use or to a period not yet released, where 0.3.0 returned the
  empty cube. The error names the dataset and the filters sent, and says that the request
  was sent.
  (sdk-core ADR-0061, https://github.com/xippios/sdk-eurostat/issues/43,
  https://github.com/xippios/sdk-eurostat/issues/82)
- `get_data` refuses before its request a filter's code that the one packaged codelist of
  its dimension lacks, `filters={"geo": "XX"}` say, with core's `UnknownCode`, which names
  the closest codes and says that nothing was sent, where 0.3.0 sent it and returned an empty
  cube. The twelve dimensions of the main base's codelists and `reporter`, `flow` and
  `indicators` of the Comext base are checked, and `product` and `partner` are sent
  unchecked. A code that the codelists of 2026-11-27 no longer hold is refused too,
  STRUCPRO's `HOL` and `ANI`, now `HLD_THS_NR` and `ANI_THS_NR`, and MILKITEM's `FCA`, `PCA`
  and `PAT`, and the refusal of `HOL` names no code in its place.
  (sdk-core ADR-0061, https://github.com/xippios/sdk-eurostat/issues/43,
  https://github.com/xippios/sdk-eurostat/issues/82)
- `get_data` takes the dataset as `dataset_code`, upstream's `datasetCode`, in place of
  `dataset`, and so do its MCP tool `eurostat_get_data`, its route and `meta.request`. A call
  that names `dataset` fails, and one that passes the code first by position works as before.
  (sdk-core ADR-0061, https://github.com/xippios/sdk-eurostat/issues/80,
  https://github.com/xippios/sdk-eurostat/issues/82)
- `get_data` takes `filters` by name alone, as in `get_data("apro_mk_cola", filters={"geo":
  "AT"})`, since every optional filter of a task is keyword-only. A call that passes the
  filters second, by position, fails with `TypeError`, and over MCP and HTTP, which take every
  argument by name, nothing changes.
  (sdk-core ADR-0061, https://github.com/xippios/sdk-usda-esr/issues/60,
  https://github.com/xippios/sdk-eurostat/issues/80)
- `SdmxCsvRow.obs_value` keeps the text that Eurostat prints, `"3247.05"` or `"KG"`, and
  `obs_value_number` beside it reads it as a `Decimal`, `None` where the text is no number,
  where 0.3.0 held a `Decimal` or the text in `obs_value`. A caller that reads the number
  takes `obs_value_number`.
  (sdk-core ADR-0060, https://github.com/xippios/sdk-eurostat/issues/80)
- `SdmxCsvRow.last_update` is a naive `datetime` read day first from `LAST UPDATE`, as in
  `"05/10/26 23:00:00"`, where 0.3.0 held the text, and `meta.vintage` of
  `download_dataset` keeps the text. A `LAST UPDATE` printed in another form is refused by
  `parse_sdmx_csv` at its row with `ValidationError`.
  (https://github.com/xippios/sdk-usda-esr/issues/60, https://github.com/xippios/sdk-eurostat/issues/82)
- `list_codes` and `list_datasets` take `search` by name alone, as in `list_codes("geo",
  search="austria")`. A call that passes it by position fails with `TypeError`, and over MCP
  and HTTP, which take every argument by name, nothing changes.
  (sdk-core ADR-0061, https://github.com/xippios/sdk-usda-esr/issues/60,
  https://github.com/xippios/sdk-eurostat/issues/80)
- `Dataset.last_update` and `Dataset.last_modified`, a leaf's `lastUpdate` and
  `lastModified` in the table of contents, are dates read day first from `"05.11.2026"`,
  where 0.3.0 held the text. `eurostat_list_datasets` answers them as ISO dates,
  `"2026-11-05"`.
  (https://github.com/xippios/sdk-usda-esr/issues/60, https://github.com/xippios/sdk-eurostat/issues/82)
- `api.statistics.get_data` and `api.sdmx.code_list_query` return core's `Answer` in place
  of `DataAnswer` and `CodelistAnswer`, with when the answer was retrieved as
  `retrieved_at`. The `payload` of `get_data` is a `PrintedCube`, the cube with its
  `updated` as Eurostat printed it, which `meta.vintage` holds, and that of
  `code_list_query` the parsed `Codelist`.
  (https://github.com/xippios/sdk-core/issues/479, https://github.com/xippios/sdk-eurostat/issues/82)
- The package depends on `xippios-core~=0.5.0`, its extras likewise, is updated to
  sdk-template v0.5.0 and applies conventions 1.30.
  (https://github.com/xippios/sdk-eurostat/issues/82)
- `xippios.eurostat.models.Freq` leaves with `get_trade`, `get_trade_hs` and
  `download_trade`, the tasks that took it. A `freq` filter of `get_data` takes the code
  itself, `"M"` or `"A"`, as the dataset's cube lists it.
  (sdk-core ADR-0060, https://github.com/xippios/sdk-core/issues/474,
  https://github.com/xippios/sdk-eurostat/issues/84)
- `list_cn8`, `list_hs` and `list_products` leave, with their MCP tools, their routes and
  their caps, by the boundary of a source package: each served one packaged codelist under a
  name of its own, cut by the length of its codes or whole. `list_codes("cxt_nc")` lists
  CXT_NC's eight-digit CN codes and its HS chapters, headings and subheadings together, and
  `list_codes("cxt_prodcom2_sold")` the PRODCOM products, each with the same `search`.
  (sdk-core ADR-0060, https://github.com/xippios/sdk-core/issues/474,
  https://github.com/xippios/sdk-eurostat/issues/84)
- `get_sold_production`, `get_total_production`, `get_trade`, `get_trade_hs` and the bulk
  `download_trade` leave, with their MCP tools, their routes and their caps, by the boundary
  of a source package: each fixed one Prodcom or Comext dataset and the filters of
  `get_data` or the series key of `download_dataset`. `get_data("DS-059358",
  filters={"reporter": "AT", "product": "10411200"})` and `download_dataset("DS-045409",
  "M.AT.DE.15071090..", dest=...)` read the same records, and `list_codes` lists the codes
  that the five checked before sending.
  (sdk-core ADR-0060, https://github.com/xippios/sdk-core/issues/474,
  https://github.com/xippios/sdk-eurostat/issues/84)
- `get_series`, `get_latest_period` and `get_cross_section` leave, with their MCP tools, their
  routes and their caps, by the boundary of a source package: a task that fixes the filters
  of one upstream operation is not the package's. `get_data` sends the same requests, with
  `since_time_period` and `until_time_period`, `last_time_period=1` or a `time` filter, and
  `result.data.observations()` reads the cube's cells with their codes and labels.
  (sdk-core ADR-0060, https://github.com/xippios/sdk-core/issues/474,
  https://github.com/xippios/sdk-eurostat/issues/84)

## [0.3.0] - 2026-11-20

### Added

- `xippios.eurostat.mcp` exports `build()`, which returns the tool set of xippios-core's
  package contract, `server`, built from it, and `ENV_VARS`, the variables the package
  reads, none since the API is open, so a host serves the package as `xippios-eurostat-mcp`
  does. (https://github.com/xippios/sdk-core/issues/245)

### Changed

- The packaged reference data are those of 2026-11-20, and two lists changed records:
  the table of contents that `list_datasets` reads, `creationDate` `20261120T1004`, holds
  10,454 leaves, 75 more than on 2026-10-28 (424 added, 349 removed and 2,433 changed in
  place, counted leaf by leaf at each code and folder path, the changes chiefly update
  times, periods and numbers of values), and the GEO codelist, version 28.1, relabels 6 of its 4,292 codes, `KR` as
  "Republic of Korea" among them. Nine codes are new to the table of contents, `tai13` and
  `tec00108` among them, and one is gone, `agr_r_accts_h`. The other seventeen codelists
  keep their records, CXT_INDICATORS under its new version 50.0.
  (https://github.com/xippios/sdk-eurostat/issues/70)
- The package's text cites each design decision by a public record, the pull request that
  took it, a convention of sdk-core or an open sdk-core issue, where it named a person, a
  date or a row that no reader could open. `docs/handover.md`, the hand-over of the 0.2.0
  release, is removed: what it said of the package stands in the README, `CLAUDE.md` and
  `src/xippios/eurostat/reference/README.md`.
  (https://github.com/xippios/sdk-eurostat/issues/22)
- A tool's error answer sets `isError` on its result beside the text
  `error: <ErrorClass>: <message>`, so a client tells a refusal from data without reading
  the text. (https://github.com/xippios/sdk-core/issues/168)
- A refusal that names another task to call, or the list task of the known codes, names
  that task's MCP tool too, as `list_codes("cxt_free_iso") lists them (over MCP, the tool
  eurostat_list_codes).`, so an agent calls the tool it is told of. `download_dataset` and
  `download_trade`, which have no tool, are named alone.
  (https://github.com/xippios/sdk-core/issues/111)
- A route answers an argument that its schema refuses, a `lang` outside `EN`, `FR` and `DE`
  say, as problem details before the task runs: HTTP 422, the title `InvalidRequestError`
  and the detail `<argument>: <message>`, where FastAPI's own 422 listed its error details
  with the input. (https://github.com/xippios/sdk-core/issues/66)
- Adopts sdk-template v0.4.0, from v0.3.4, with `core_version=0.4.0`. The package depends
  on `xippios-core~=0.4.0`, its extras likewise, and follows conventions 1.28.
  (https://github.com/xippios/sdk-template/releases/tag/v0.4.0,
  https://github.com/xippios/sdk-eurostat/issues/67)
- A refusal of a code the packaged list lacks ends with `If upstream added it since, the
  packaged list is out of date.`, where it named the maintainers' `/refresh-reference-data`,
  which an agent cannot run. (https://github.com/xippios/sdk-core/issues/111)
- Adopts sdk-template v0.3.4, from v0.3.3, with conventions 1.27 and no new core minor: the
  floor stays `xippios-core~=0.3.0`. The organization's checks of a pull request start on
  its opening, a push, a reopening and an edit, no longer on a label. `CLAUDE.md` cites
  sdk-core's decision records as `sdk-core ADR-NNNN`, and says that Conventional Commits
  binds a pull request's own commits, not the commit that lands it on `main`.
  (https://github.com/xippios/sdk-template/releases/tag/v0.3.4,
  https://github.com/xippios/sdk-eurostat/issues/31)
- Adopted sdk-template v0.3.3 and conventions 1.27 (conventions §15), with no new core
  minor: the floor stays `xippios-core~=0.3.0`, since core 0.3.1 changed documents only.
  The README lists the package's documents under `## Documents` and links its license by
  URL, `CLAUDE.md` holds the rules that `.claude/family.md` carried, which leaves with
  `/adopt-release`, and the answers record `has_files: true`, so `/add-endpoint` asks for
  a sample of each file kind the package parses. Changelog entries are fragments under
  `changelog/`, the package's own decisions go into `docs/adr/` with the index that
  `scripts/adr_index.py` writes, and a pull request runs the organization's checks from
  `organization.yml`, where `gates.yml` was. (https://github.com/xippios/sdk-eurostat/issues/20,
  https://github.com/xippios/sdk-eurostat/issues/21,
  https://github.com/xippios/sdk-eurostat/issues/29)
- Adopted sdk-template v0.3.1 (conventions §15), with no new core minor: the floor stays
  `xippios-core~=0.3.0`. `.github/CODEOWNERS` is rendered from the template's answers and
  names the code owner of the paths whose changes need one; `.gitignore` leaves copier's
  `*.rej` and `*.orig` out; `.claude/family.md`, `/adopt-release`, `/release-prep` and the
  PR template no longer have a session merge a pull request.

### Breaking

- `Dataset.values`, the number of values of a leaf that `list_datasets` returns, may be
  `None`, as `data_start` and `data_end` already may: the table of contents of 2026-11-20
  prints it empty for a pre-defined table, which stopped the reference refresh. A caller
  that reads it as an integer checks for `None` first.
  (https://github.com/xippios/sdk-eurostat/issues/72)
- A tool refuses an argument that it does not declare before it runs, whatever its value,
  with `error: InvalidRequestError: <argument>: Not an argument of this tool` and the
  arguments it takes, where the argument was dropped and the tool ran without it.
  (https://github.com/xippios/sdk-core/issues/84)

## [0.2.0] - 2026-10-28

Second release, on xippios-core 0.3.0 from PyPI (`~=0.3.0`), sdk-template v0.3.0 and
conventions 1.22, its floor. It adds Eurostat's Comext base,
`https://ec.europa.eu/eurostat/api/comext/dissemination`, where Eurostat serves its
Comext trade and Prodcom production datasets, whose codes start with `DS-`: the one
client requests such a dataset there and every other on the main base, so `get_data`,
the three slices and `download_dataset` serve both. Prodcom production comes as
`list_products`, `get_sold_production` and `get_total_production`; Comext trade as
`list_cn8`, `list_hs`, `get_trade`, `get_trade_hs` and `download_trade`, a bulk task in
Python only. Six codelists of the Comext base are packaged beside the twelve of the main
base, eighteen in all, and the table of contents is refreshed. A value is text where
Eurostat prints text, a unit or a flag among Prodcom's measures, and the four endpoint
wrappers are named after their upstream operations by the family's naming rule.
Eurostat's asynchronous answer, now recorded from both its Statistics API and its SDMX
API, is refused with how to narrow the query, never polled. Of the fifteen tasks,
thirteen are MCP tools and HTTP routes and two are bulk tasks; the nightly live run
sends eighteen requests. The renamed wrappers, the widened value types and
`params.CODELISTS`, now a mapping, change 0.1.0's public surface, which makes this a
minor release.

### Added

- Upstream documentation snapshot refreshed on 2026-10-28 with the second API base,
  `https://ec.europa.eu/eurostat/api/comext/dissemination`, which serves the `DS-`
  datasets of Comext and Prodcom: the user guide's page "API - Getting started for DS-
  prefixed datasets from Comext database" as Markdown; the base's five WADL files
  (Statistics, SDMX 2.1, SDMX 3.0, Catalogue and asynchronous APIs) verbatim under
  `docs/upstream/api/comext/`; and one JSON-stat and one SDMX-CSV answer for the Prodcom
  dataset `DS-059358` as structural samples beside the two existing ones.
  `scripts/refresh_upstream.py` captures them, and `FETCHED.md` lists the Comext page's
  four links outside the user guide that it does not request. The pages and documents
  already in the snapshot are unchanged upstream.
- The Comext base, `https://ec.europa.eu/eurostat/api/comext/dissemination`, where
  Eurostat serves its Comext trade and Prodcom production datasets, whose codes start
  with `DS-`: `get_data`, the three slices and `download_dataset` request a `DS-`
  dataset there and every other on the main base, by upstream's rule ("DS- prefixed
  dataset code"), through the one client with its one pace, cache and error mapping
  (`_client.url_for`, `_client.COMEXT_BASE_URL`); the main base's requests are
  unchanged, and `api.sdmx.code_list_query` takes the base as `base_url`. Fixtures
  recorded on the Comext base mirror the main base's: Prodcom's `DS-059358` as a cube
  and as SDMX-CSV, plain and compressed, with their samples; an unknown `DS-` dataset;
  an unknown reporter, an empty cube; and a filter on a dimension `DS-059358` lacks,
  which the Comext base does not refuse as the main base does but answers with HTTP 413
  as too large (the estimate, 151,971,120 rows, is that of an unfiltered query, so the
  unknown filter seems to be ignored), with an `error` array whose label, upstream's
  `EXTRACTION_TOO_BIG` text, now reaches the caller: the error mapping reads the faults
  of an `error` array at HTTP 413 as it does at 400 and 404. For `DS-045409`, EU trade
  since 1988 by HS2-4-6 and CN8, the first asynchronous answer and the first
  `EXTRACTION_TOO_BIG` fault recorded replace the tests that served the user guide's two
  documented SDMX bodies, the envelope that queues an asynchronous answer and the
  `EXTRACTION_TOO_BIG` SOAP fault; the tests on the Statistics API's documented
  `warning` and single-object `error` stay. One more live test, on `DS-059358`, checks
  nightly that the Comext base answers.
- Prodcom production, the agricultural focus of this version, on the Comext base:
  `get_sold_production(product, reporters=None, since=None, until=None,
  indicators=None)` reads `DS-059358`, sold production, exports and imports, and
  `get_total_production(product, reporters=None, since=None, until=None,
  indicators=None)` reads `DS-059359`, total production, one product at a time. Each
  sends one getData request, as the slices do, and returns the cube's observations in
  cube order with `get_data`'s `meta`: `reporters` are sent as `reporter`, `since` and
  `until` as `sinceTimePeriod` and `untilTimePeriod`, `indicators` as `indicators`. The
  product is checked against the dataset's packaged product list and each indicator
  against `CXT_INDICATORS` before sending, so a code they lack raises `UnknownCode`
  naming the closest codes; each reporter is checked against the packaged
  `CXT_FREE_ISO`, as the product and the indicators are; a reporter the list holds and
  the dataset lacks is Eurostat's to answer, as an indicator the dataset lacks was (an
  empty cube, recorded for `PRODVAL` on `DS-059359`); no such answer is recorded. Over
  MCP each keeps 200 rows, with a note naming `reporters`, `indicators` and `since`.
- `list_products(search=None)`: the PRODCOM products of `DS-059358` from the packaged
  `CXT_PRODCOM2_SOLD`, without a request, `meta.vintage` the codelist's version and
  `meta.published_at` its last update, with Eurostat's zone. Its description names the
  agricultural products an agent looks for, with their codes: oils and fats, oil-cakes,
  ethanol, biodiesel, sugar, animal feed, meat, dairy, beverages and fertilisers. Over
  MCP it takes up to 1,000 rows within 64 KB, with a note naming `search`.
- Three codelists of the Comext base packaged, fetched on 2026-10-28:
  `CXT_PRODCOM2_SOLD` (version 6.0, 4,788 codes), the products of `DS-059358`;
  `CXT_PRODCOM2_TOTAL` (4.0, 822 codes, all of them in the first), the products of
  `DS-059359`; and `CXT_INDICATORS` (49.0, 44 codes), the indicators of both.
  `list_codes` serves them as it serves the twelve of the main base, and the packaged
  file's `endpoint` is the codelist's full URL on the Comext base.
- `scripts/refresh_reference.py --only <name> [<name> ...]` fetches the named lists
  alone, each named by its id as upstream writes it or by its file, writes their files,
  replaces their records in `lists.json` and their rows in `reference/README.md`, and
  keeps every other list's; the index's `fetched` becomes the latest `fetched` among
  all the packaged lists. Without `--only` the run is the whole refresh, as before.
- Comext trade, the EU side of the trade picture, on the Comext base:
  `get_trade(product, reporters=None, partners=None, flow=None, since=None, until=None,
  freq=Freq.M, indicators=None)` reads `DS-045409`, EU trade since 1988 by HS2-4-6 and CN8,
  and `get_trade_hs(...)`, with the same parameters, `DS-059341`, international trade of
  EU and non-EU countries since 2002 by HS2-4-6, one product at a time. Each sends one
  getData request and returns the cube's observations in cube order with `get_data`'s
  `meta`: `freq` (`models.Freq`, `M`, monthly, by default, or `A`, a hand-written
  enumeration of the codelist `CXT_FREQ`) and the filters given, `reporters` as
  `reporter`, `partners` as `partner`, `flow` and `indicators`, in the data structure's
  order, and `since` and `until` as `sinceTimePeriod` and `untilTimePeriod`. Every code
  is checked before sending, the product against `CXT_NC`, reporters and partners
  against `CXT_FREE_ISO`, the flow against `CXT_EU_FLUX` and indicators against
  `CXT_INDICATORS`, so a code they lack raises `UnknownCode` naming the closest codes,
  and a `freq` other than `A` or `M` raises `InvalidRequestError`. `DS-059341` takes
  `CXT_NC` as its product list too, so a CN8 code passes the check there; it answers one
  asynchronously, HTTP 413 with an `error` array labelled `ASYNCHRONOUS_RESPONSE`, the
  Statistics API's asynchronous answer as recorded, which this package does not poll and
  refuses with `InvalidRequestError`: send it again later, or give an HS code. The error
  mapping refuses that shape by its label as it refuses the user guide's documented
  `warning`, before its refusal of `EXTRACTION_TOO_BIG` as too large, which shares the
  status and the id. Over MCP each keeps 200 rows, with a note naming `partners`,
  `indicators`, `since` and `freq`. Fixtures recorded on the Comext base for Austria's
  trade with Germany over 2023, monthly, in crude soya-bean oil (CN8 `15071090`) and
  soya-bean oil (HS `1507`), and that CN8 code on `DS-059341`.
- `list_cn8(search=None)` and `list_hs(search=None)`: the eight-digit CN codes, and the
  HS chapters, headings and subheadings, of the packaged `CXT_NC`, without a request,
  `meta.vintage` the codelist's version and `meta.published_at` its last update, with
  Eurostat's zone. Their descriptions name the agricultural chapters and codes an agent
  looks for: oil seeds, fats and oils, oil-cakes and animal feed, ethanol and beverages,
  biodiesel, sugar, meat, dairy, cereals and fertilisers. Over MCP each takes up to
  1,000 rows within 64 KB, with a note naming `search`.
- `download_trade(product=None, reporters=None, partners=None, flow=None, since=None,
  until=None, freq=Freq.M, indicators=None, *, dest)`, a bulk task like `download_dataset`,
  in Python only: it builds `DS-045409`'s series key from `get_trade`'s arguments in the
  dataset's order, `+` between codes and an empty position for an argument left `None`,
  checks every code as `get_trade` does, refuses a call with neither `product` nor
  `reporters` before any request, since Eurostat serves no Comext trade dataset whole,
  and streams the gzip-compressed SDMX-CSV file to `dest`; `meta.request` records the
  arguments and the key sent. Its fixture's bodies, compressed and plain, are new
  `sdmx-csv` samples.
- Three more codelists of the Comext base packaged, fetched on 2026-10-28, those of the
  trade datasets: `CXT_NC` (version 11.0, 40,409 codes: 29,032 CN8 codes and 11,376 HS
  chapters, headings and subheadings, earlier years' codes and Eurostat's lettered
  positions for trade no regular code holds among them), their `product` codes;
  `CXT_FREE_ISO` (10.0, 313 codes, countries and aggregates), their `reporter` and
  `partner` codes; and `CXT_EU_FLUX` (1.0, 3 codes), their `flow` codes. `list_codes`
  serves them as it serves the others; `CXT_EU_FLUX` names no last update, so its
  `meta.published_at` is `None`. `cxt_nc.json` is about 7 MB, the largest packaged file.

### Changed

- The four endpoint wrappers are named after their upstream operations in snake case,
  by the family's naming rule (conventions 1.22 §2 and §10): `api.statistics.getData`
  is now `api.statistics.get_data`, `api.catalogue.getTocXml` `api.catalogue.get_toc_xml`,
  `api.sdmx.codeListQuery` `api.sdmx.code_list_query` and `api.sdmx.dataQuery`
  `api.sdmx.data_query`, each in its module as before. The recorded fixtures moved to the
  wrappers' names, `tests/fixtures/getData/` to `tests/fixtures/get_data/` and
  `tests/fixtures/dataQuery/` to `tests/fixtures/data_query/`, their contents unchanged.
  `meta.endpoint` still names upstream's operation (`getData`, `dataQuery`), and the
  tasks, MCP tools and HTTP routes are unchanged.
- A value is text where upstream prints text: `Observation.value` and the values of
  `Cube.value` are `int | float | str | None`, and `SdmxCsvRow.obs_value` is
  `Decimal | str | None`, a number where the text is one and the text as printed
  otherwise, an empty cell still `None`. Prodcom's `indicators` dimension carries units
  and flags among its measures, which Eurostat prints as values (`"KG"` for `QNTUNIT`,
  `":E"` for `SCQNTFLAG`). `parse_sdmx_csv` no longer refuses an `OBS_VALUE` that is no
  number.
- `params.CODELISTS` maps each packaged codelist's id to the base that serves it and the
  dimension it feeds (`params.CodelistOrigin`), in place of a tuple of ids; iterating it
  still gives the ids. `lists.json`'s `fetched` is the latest `fetched` among the
  packaged lists, which a full refresh writes as before.
- The packaged reference data refreshed on 2026-10-28, every list in one run: the table
  of contents, now `creationDate` `20261028T1000`, holds 10,379 leaves, four more than
  on 2026-10-27 (the air passenger tables `ttr00012`, `ttr00016` and `ttr00017`, and
  `sdg_07_10` filed under one more folder) and none fewer, with newer update times and
  periods on some leaves. The eighteen codelists are unchanged upstream, their versions,
  last updates, codes and labels the same; only their fetch times are newer. The
  parser-test samples were cut again from the same run: the cut of the table of
  contents differs only in its `creationDate` and its provenance comment, the STATINFO
  answer not at all.

## [0.1.0] - 2026-10-28

First release, on xippios-core 0.3.0 from PyPI (`~=0.3.0`), sdk-template v0.3.0 and
conventions 1.21, its floor. It wraps Eurostat's dissemination API, which needs no key:
the Statistics API's JSON-stat cubes through `get_data` and the three slices
`get_series`, `get_latest_period` and `get_cross_section`; Eurostat's table of contents
and twelve SDMX codelists, packaged with this version as fetched on 2026-10-27 and read
without a request through `list_datasets` and `list_codes`; and the bulk task
`download_dataset`, in Python only, with no MCP tool and no route, which streams an
SDMX-CSV file to disk for `parse.parse_sdmx_csv` to read. The other six tasks are MCP
tools and HTTP routes. The client keeps a self-imposed pace of 30 requests per minute,
since Eurostat documents no rate in numbers, and caches its answers of HTTP 200 for five
minutes. Comext and Prodcom datasets, polling an asynchronous answer, which is refused
with how to narrow the query, and codelists beyond the twelve are not part of it.
Nothing was published before, so the entries under Changed record steps on the way to
this release.

### Added

- Scaffold from [sdk-template](https://github.com/xippios/sdk-template): configured
  client for Eurostat dissemination API, empty task layer, MCP server and FastAPI router
  wired to it, test harness with core's family check, CI, the nightly live tests and
  the release train, in which a release PR's merge tags and publishes.
- Upstream documentation snapshot of 2026-10-27 in `docs/upstream/`: 17 pages of
  Eurostat's user guide "Data access via API" as Markdown, the WADL files of the
  Statistics, SDMX 2.1, Catalogue and asynchronous APIs and the consolidated OpenAPI
  document verbatim, and one JSON-stat and one SDMX-CSV answer as structural samples;
  written by `scripts/refresh_upstream.py` (standard library only, no key), whose
  `FETCHED.md` records each file's URL, fetch time, size and sha256, the pages not
  fetched and why, and Eurostat's licence and reuse lines, its exceptions to commercial
  reuse, its clause on modified reuse with the snapshot's disclaimer, and its citation
  form.
- `get_data(dataset, filters=None, *, lang=Lang.EN, since_time_period=None,
  until_time_period=None, last_time_period=None, geo_level=None)`: one Statistics API
  request (`getData`, `statistics/1.0/data/{datasetCode}`) answered as a `Cube`, the
  JSON-stat 2.0 dataset member by member, with `Cube.observations()` reading out the
  cells that have a value or a status, each an `Observation` with its codes and labels;
  `meta.published_at` is the cube's `updated`, with `meta.published_at_naive` set should
  Eurostat print it without a zone (never seen; ADR-0022 rule 2), and `meta.vintage` its
  text as printed. The StrEnums `Lang` and `GeoLevel` type `lang` and `geo_level`; more
  than one time parameter, other than `since_time_period` with `until_time_period`, is
  refused before sending. The MCP tool `eurostat_get_data` and the route
  `POST /eurostat/get_data`.
- `classify` for the Statistics API's refusals (`errors.py`): an unknown dataset, and an
  HTTP 400 whose faults are all 100 ("No results found"), are `NotFoundError`; any other
  HTTP 400 `error`, as an array or as one object, is `InvalidRequestError` with
  Eurostat's label; the asynchronous answer is `InvalidRequestError` saying to send the
  request again later or to narrow it, and an HTTP 413 `InvalidRequestError` naming how
  to narrow it. An unknown code is an empty cube, not an error.
- `get_series(dataset, filters, *, since=None, until=None, lang=Lang.EN)`,
  `get_latest_period(dataset, filters=None, *, lang=Lang.EN)` and
  `get_cross_section(dataset, period, filters=None, *, lang=Lang.EN)`: the task-shaped
  slices, each one `getData` request through `get_data` (`sinceTimePeriod` and
  `untilTimePeriod`, `lastTimePeriod=1`, `time=<period>`) answered as a list of
  `Observation` with `get_data`'s `meta`. `get_series` refuses, after the request, an
  answer that spans more than one series, naming the dimensions to pin and their codes;
  each slice refuses a `time` filter before sending, and `get_cross_section` an empty
  `period`; a code that matches nothing gives an empty list. The MCP tools
  `eurostat_get_series`, `eurostat_get_latest_period` and `eurostat_get_cross_section`,
  each with a result cap of its own in `MCP_CAPS` (the family's 200 rows or 64 KB, with
  a note on how to see the rest), and the routes `POST /eurostat/get_series`,
  `/eurostat/get_latest_period` and `/eurostat/get_cross_section`.
- `list_datasets(search=None)` and `list_codes(codelist, search=None)`: packaged answers
  (ADR-0022) without a request. `list_datasets` reads the Catalogue API's table of
  contents (`catalogue/toc/xml`, 10,375 leaves on 2026-10-27), each leaf a `Dataset`
  with its code, type (`LeafType`), English title, the folders above it as `path`,
  `lastUpdate`, `lastModified`, `dataStart`, `dataEnd` and `values` as printed;
  `meta.vintage` is the TOC's `creationDate` as printed and `meta.published_at` its
  time without a zone, `published_at_naive` set. `list_codes` reads one of the twelve
  codelists of the dimensions of apro_cpnh1, apro_mk_cola and ef_m_farmleg (FREQ, GEO,
  UNIT, CROPS, STRUCPRO, MILKITEM, DAIRYPROD, STATINFO, LEG_FORM, FARMTYPE, SO_EUR,
  UAAREA; `sdmx/2.1/codelist/ESTAT/<ID>`, latest version, English labels), each code a
  `Code`; the name is case-insensitive, an unknown one raises `UnknownCode` naming the
  closest; `meta.vintage` is the codelist's version and `meta.published_at` its
  `LAST_UPDATED`. `search` keeps the records whose code or title (label) contains the
  text, ignoring case. `meta.retrieved_at` is the list's fetch time. The MCP tools
  `eurostat_list_datasets` (the family's cap) and `eurostat_list_codes` (1,000 rows
  within the family's 64 KB), each with a note naming `search`, and the routes
  `GET /eurostat/list_datasets` and `/eurostat/list_codes`.
- `scripts/refresh_reference.py` fetches the table of contents (downloaded whole to a
  temporary file with core's `download`, which streams the body to disk, then read from
  that file a megabyte at a time with the standard library's ElementTree pull parser;
  the script is the only code that parses XML, the package parses none) and the twelve
  codelists as JSON-stat through the new endpoint wrappers `api.catalogue.getTocXml`
  and `api.sdmx.codeListQuery`. It writes `reference/toc.json` and one
  `reference/<codelist>.json` each with `PackagedList.write`, and `reference/lists.json`,
  a derived index in plain JSON (`fetched` and `lists`) that holds upstream's release
  identifiers of every list; `--samples` cuts the parser tests' samples under
  `tests/fixtures/files/` from the same run. Thirteen keyless requests.
- `download_dataset(dataset, key="", *, since=None, until=None,
  last_n_observations=None, dest)`, the bulk task: one SDMX 2.1 data query through the
  new wrapper `api.sdmx.dataQuery` (`sdmx/2.1/data/{flowRef}/{key}`, `format=SDMX-CSV`,
  `compressed=true`), streamed to `dest` with core's `download` and returned as
  `Result[Downloaded]`; `key` is Eurostat's series key as given, `since`, `until` and
  `last_n_observations` its `startPeriod`, `endPeriod` and `lastNObservations`.
  `meta.vintage` is the first row's `LAST UPDATE` as printed and `meta.published_at` its
  time, day first, without a zone, `published_at_naive` set. Named in `BULK_TASKS`, so
  Python only: no MCP tool and no route.
- `parse.parse_sdmx_csv(path)`: an SDMX-CSV file, gzip-compressed or plain, read row by
  row (plain through core's `decode_csv`), each row an `SdmxCsvRow` with `dataflow`,
  `last_update`, the `dimensions` in column order, `time_period`, `obs_value` as a
  `Decimal`, `obs_flag`, `conf_status` and any other `attributes`.
- `classify` refuses a 2xx answer to an SDMX data query whose `Content-Type` is not
  SDMX-CSV's, such as the XML envelope that queues an asynchronous answer, with
  `InvalidRequestError` naming how to narrow the query.

### Changed

- `xippios-core` 0.3.0 from PyPI (`core_version` 0.3.0: `~=0.3.0` and its `mcp`, `http`
  and `testing` extras likewise), with no git pin, while the template was still v0.2.2;
  template v0.3.0 came in an adoption of its own, the last entry below. Core 0.3.0 keeps
  the SDMX series `key` of this keyless source as data, not as a credential (ADR-0019,
  decision 6), and brings `AsyncClient.download`, `decode_text` and `decode_csv` for
  bulk files (ADR-0019, decisions 1 and 2); `pydantic-settings`, which core no longer
  depends on, and `python-dotenv` with it leave `uv.lock`.
- `scripts/refresh_reference.py` renders `enums.py` with one `render_enums` call, value
  lists and id lists in one module, each list with its own fetch date, and formats it
  with `ruff format` and `ruff check --fix`, since core 0.3.0 removed `render_str_enums`
  and `render_int_enums` (ADR-0008, amendment 2026-10-27): the port of core 0.3.0's
  Hand-apply entry; `scripts/` is the package's, so template v0.3.0 reaches it only
  through its Hand-apply list. `enums.py` is re-rendered by the script's first run, the
  renderer's empty module, since Eurostat's packaged lists are tables and none is an
  enum; the reference README and `/refresh-reference-data` name the new call.
- The client caches answers of HTTP 200 in core's `MemoryCache`, five minutes each, up
  to core's `cache_max_bytes` of 8 MiB a body, so a larger cube is fetched again
  (ADR-0019 decision 3); `getData` reads its answer with core 0.3.0's
  `AsyncClient.get_answer`, so `get_data`'s `meta.retrieved_at` on a cache hit is the
  time the answer was stored (conventions §4, ADR-0015 decision 5).
- Adopted xippios-core 0.3.0, sdk-template v0.3.0 and conventions 1.21 (conventions §15).
