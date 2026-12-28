# What Eurostat does but never documents

Notes, written by hand, on what the Eurostat dissemination API does that no page of this
snapshot states (sdk-core's conventions §3). `scripts/refresh_upstream.py` neither writes
nor checks this file, and `FETCHED.md` lists it in a row of its own. `CLAUDE.md`, the
README and the package's modules say what the package does with a note and cite it by its
heading; none of them repeats its probe.

Each note ends with its probe: the date, the operation and the sample. A recording is named
by its path under `tests/fixtures/`, and its `recorded_at` gives the time; a sample kept
under `tests/fixtures/files/` is named by its path there, and its row in that folder's
`README.md` gives the release, URL, bytes and sha256 of the full answer. A probe that kept
no answer names its request.

## Statistics API

### A code that matches nothing answers an empty cube

The Statistics API answers a filter whose code matches nothing in the dataset with HTTP 200
and a cube in which that filter's dimension has size 0 and no cell has a value or a status,
where its fault table gives "No results found" for "The result from the query is empty"
(`docs/upstream/user-guide/api-detailed-guidelines/api-statistics.md`, "Error messages
returned in case of invalid queries"). It answers so a code that no codelist of the
dataset holds, `XX` for `geo` on the main base and for `reporter` on the Comext base, and
a code that the dataset's codelist holds and the dataset does not use: DS-059359 answered
the indicator `PRODVAL`, which CXT_INDICATORS holds, with the reporter `AT` and the product
`20158000`, which CXT_FREE_ISO and CXT_PRODCOM2_TOTAL hold, with its `indicators` of size 0.
`get_data` refuses the first kind before its request, by the check of a packaged codelist,
and answers the second with `NotFoundError` after it.

Probe: 2026-10-27 and 2026-10-28, `getData`: `geo=XX` on apro_mk_cola on the main base,
`tests/fixtures/get_data/unknown_code.json` (2026-10-27); on the Comext base `reporter=XX`
on DS-059358, `tests/fixtures/get_data/DS-059358_unknown_code.json`, and `PRODVAL` on
DS-059359, `tests/fixtures/get_data/DS-059359_AT_20158000_indicator_not_in_dataset.json`
(2026-10-28).

### The refusal of `geo` with `geoLevel` comes as an array

The user guide documents the refusal of a query with both as one fault, an object whose
status is text and which has no id:
`{"error":{"status":"400","label":"'geo' parameter and 'geoLevel' parameter cannot be set
at the same time. Please choose one or the other."}}`
(`docs/upstream/user-guide/api-detailed-guidelines/api-statistics.md`, "The geoLevel
parameter"). Eurostat answered with HTTP 400 and an `error` array of one fault under the
same label, its status a number and its id 400. `errors.error_faults` reads both shapes.

Probe: 2026-10-27, `getData`, `geo=AT` with `geoLevel=country` on apro_mk_cola,
`tests/fixtures/get_data/geo_with_geo_level.json`.

### The asynchronous answer comes as an `error` array

The user guide documents the Statistics API's answer to a request that it will treat
asynchronously as a `warning` member, `{"warning":{"status":413,
"label":"ASYNCHRONOUS_RESPONSE. ..."}}`, at an HTTP status it does not name
(`docs/upstream/user-guide/api-detailed-guidelines/api-statistics.md`, "Asynchronous
response in case of big extractions"). Eurostat answered with HTTP 413 and an `error` array
of one fault, its status and its id 413, labelled "ASYNCHRONOUS_RESPONSE. Your request will
be treated asynchronously. Please try again later.": the status and the id of its refusal
of an extraction too large, `EXTRACTION_TOO_BIG`, so the label alone tells the two apart
(`errors.asynchronous_fault`). The documented `warning` was never answered: four requests
without a filter on the main base, to the datasets apro_ec_poulm, ef_mp_digicr, ef_ah_pigt
and env_air_emis, were answered at once with HTTP 200, 9.9 to 19.2 MB in 3.0 to 5.5 s
(https://github.com/xippios/sdk-eurostat/pull/4, its live calls).

Probe: 2026-10-27 and 2026-10-28, `getData`: on the main base
`GET statistics/1.0/data/apro_ec_poulm`, `GET statistics/1.0/data/ef_mp_digicr`,
`GET statistics/1.0/data/ef_ah_pigt` and `GET statistics/1.0/data/env_air_emis`, each
without a filter as https://github.com/xippios/sdk-eurostat/pull/4 names them, the rest of
their query not recorded, kept no answer (2026-10-27); on the Comext base DS-059341, by
HS2-4-6, answered so the CN8 product `15071090` with the reporter `AT` and the partner `DE`,
`tests/fixtures/get_data/DS-059341_AT_DE_15071090_cn8_on_hs_flow.json` (2026-10-28).

### The Comext base judges a query's size before its dimensions

On both bases a filter on a dimension the dataset lacks is refused with HTTP 400 and the
fault 150, "INVALID_QUERY_DIMENSION: Query is invalid as per its structure's definition",
which names the dimension in capitals, `Dimension "GEO" is not defined`. On the Comext base
a query over Eurostat's limit is refused as too large first: `geo=AT` alone on DS-059358,
whose dimensions are `freq`, `reporter`, `product`, `indicators` and `time`, was refused with
HTTP 413 and `EXTRACTION_TOO_BIG`, "estimated 151971120 rows, max authorised is 5000000",
the product of the numbers of codes that its content constraint holds, 1, 46, 4,788, 23 and
30, so an estimate of the whole dataset that leaves the filter out; with `reporter=AT`,
`product=10411200` and two years beside it, a slice of 46 cells, the same filter was
refused with the fault 150. Eurostat does not ignore the filter. `classify` maps the fault
to `InvalidRequestError` and the refusal as too large to core's `QueryTooLarge`, and
`get_data` reads the dataflow of a `DS-` dataset after such a refusal, or after a queued
answer, to name a filter that is none of its dimensions.

Probe: 2026-10-27, 2026-10-28 and 2026-12-03, `getData`: `nosuchdim=AT` on apro_mk_cola on
the main base, `tests/fixtures/get_data/unknown_dimension.json` (2026-10-27); `geo=AT` on
DS-059358 on the Comext base,
`tests/fixtures/get_data/DS-059358_unknown_dimension_too_big.json` (2026-10-28), and beside
the reporter, the product and 2022 to 2023,
`tests/fixtures/get_data/DS-059358_AT_10411200_geo.json` (2026-12-03); its content
constraint, `contentConstraintQuery`,
`tests/fixtures/content_constraint_query/DS-059358.json` (2026-12-03).

### A URL too long is answered with a page of Eurostat's network

The user guide says that Eurostat's network appliance may refuse a request with HTTP 400,
mainly a URL longer than it takes, and states no length (`docs/upstream/user-guide/api-faq.md`,
"Case 1 : Invalid request"). The main base answered a `getData` URL of 15,130 characters,
demo_r_gind3 with 1,500 `geo` codes, with its cube, and one of 25,170 characters, with
2,504 codes, with HTTP 400 and an HTML page, `text/html`, "Request Error
(invalid_request)", which is no fault of the API: the limit lies between the two lengths.
`classify` refuses such a page with `InvalidRequestError`, naming the length of the URL sent.

Probe: 2026-12-03, `getData`, demo_r_gind3 for `freq=A`, `indic_de=JAN` and `time=2022` with
the first five-character codes of the packaged GEO,
`tests/fixtures/get_data/demo_r_gind3_1500_geo.json` and
`tests/fixtures/get_data/demo_r_gind3_2504_geo.json`.

### The lookup of geo codes by level is no longer supported

The Statistics API's WADL lists `getGeoCategoricalResponse` at
`rest/geo_categorical/{wsVersion}/{outputFormat}/{language}/{geoLevel}/`
(`docs/upstream/api/statistics-rest.wadl`), and no page of the user guide names it. Asked
for the level `country` with the version `1.0`, the format `JSON` and the language `EN`,
the values that the guide gives the data query
(`docs/upstream/user-guide/api-detailed-guidelines/api-statistics.md`), the main base
answered with HTTP 400 and an `error` array of one fault, its status and its id 400: "UNICODE
requests, as well as the 'getCountryLabel' and 'getRegionalCategorization' methods are not
supported anymore." The fault names methods, neither by its id in the WADL, and no
parameter, so no other value was asked. The Comext base, whose WADL lists the lookup too, was
not asked. `get_data` with `geo_level` answers the geo codes of one level that a dataset
holds, each with its label; no task lists the codes of a level without a dataset.

Probe: 2026-12-27, `getGeoCategoricalResponse`,
`GET statistics/rest/geo_categorical/1.0/JSON/EN/country/`, sent once, which kept no answer.

### The lookup of a country's label is no longer supported

The Statistics API's WADL lists `getCountryLabelResponse` at
`rest/country_label/{wsVersion}/{language}/{countryCode}/`
(`docs/upstream/api/statistics-rest.wadl`), and no page of the user guide names it. Asked
for `FR` with the version `1.0` and the language `EN`, the guide's values too, the main base
answered with HTTP 400 and the same fault, which names `getCountryLabel`, so no other value
was asked, nor the Comext base, whose WADL lists the lookup too. `list_codes("geo")` answers
a country's label, "France" for `FR`, in English from the package's copy of GEO and in French
or German from Eurostat.

Probe: 2026-12-27, `getCountryLabelResponse`,
`GET statistics/rest/country_label/1.0/EN/FR/`, sent once, which kept no answer.

## SDMX 2.1 API

### A data query answers SDMX-CSV under one media type, compressed or not

`format=SDMX-CSV` is answered with HTTP 200 and the media type
`application/vnd.sdmx.data+csv;version=1.0.0`, which no page of the user guide names, and
Eurostat's file name in `Content-Disposition`, `estat_apro_mk_cola_filtered_en.csv`. With
`compressed=true` the media type stays the same, the file name ends in `.gz`, and the body
is a gzip file that decompresses to the plain answer byte for byte. `_client.SDMX_CSV` is
this media type, and `classify` refuses an answer to `format=SDMX-CSV` under any other.

Probe: 2026-10-27 and 2026-10-28, `dataQuery`: apro_mk_cola's key `A...THS_T.AT` for 2022
and 2023 on the main base, plain and compressed,
`tests/fixtures/data_query/apro_mk_cola_AT_THS_T_2022_2023.json` and
`tests/fixtures/data_query/apro_mk_cola_AT_THS_T_2022_2023_compressed.json` (2026-10-27),
and DS-059358's key `A.AT.10411200.` alike on the Comext base,
`tests/fixtures/data_query/DS-059358_A_AT_10411200_2022_2023_compressed.json`
(2026-10-28).

### A data query to be queued answers HTTP 200 with its envelope

The user guide documents the answer to a data query that the service treats asynchronously
as an XML envelope that queues it with the status `SUBMITTED`
(`docs/upstream/user-guide/api-detailed-guidelines/asynchronous-api.md`, "Step 1: Initial
request"), and names no HTTP status for it. Eurostat answered a request for SDMX-CSV so with
HTTP 200, the media type `application/xml` and a SOAP envelope whose `queued` element holds
the request's id and `SUBMITTED`. `classify` refuses it by its media type, since the
package does not poll.

Probe: 2026-10-28, `dataQuery`, DS-045409's whole monthly flow, the key `M.....`,
compressed, on the Comext base, `tests/fixtures/data_query/DS-045409_asynchronous.json`.

### A queued data query sent again later is answered with the file

The user guide follows a queued data query by its id, through the asynchronous API's status
and data requests (`docs/upstream/user-guide/api-detailed-guidelines/asynchronous-api.md`,
"How to implement asynchronous requests?"), and says that an extraction it has cached is
answered at once, without saying whether a query it queued is cached once ready. The same data query, sent
again 171 seconds after Eurostat answered it with the envelope that queued it, was answered
with HTTP 200 and the file, SDMX-CSV compressed, 1,897,124 bytes holding 327,048 rows. The
refusal of the envelope says to send the same request again later before it says to narrow
it, since the package does not poll.

Probe: 2026-12-03, `dataQuery`, DS-045409's key `A.AT.CZ..2.QUANTITY_IN_100KG`, compressed,
on the Comext base: the envelope, `tests/fixtures/data_query/DS-045409_queued.json`; the
same request 171 seconds later,
`GET https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/DS-045409/A.AT.CZ..2.QUANTITY_IN_100KG?format=SDMX-CSV&compressed=true`,
its status, headers and size read and its body not kept.

### A data query without a key answered a whole dataset at once

A data query without a key, `data/{flowRef}`, filters no dimension
(`docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/data-query.md`). Eurostat
answered one for ef_m_farmleg, 6.2 million values, with HTTP 200 and SDMX-CSV, at once,
and one for sdg_13_70a, 308 values of every country and year, alike.
`download_dataset` sends the key `""` so, for the whole dataset.

Probe: 2026-10-27 and 2026-12-03, `dataQuery`:
`GET sdmx/2.1/data/ef_m_farmleg?format=SDMX-CSV`, its status and headers read and its body
not kept
([fb9c058](https://github.com/xippios/sdk-eurostat/commit/fb9c0580106445b43bacb3c6b324711ea3a1192a))
(2026-10-27); sdg_13_70a without a key, `tests/fixtures/data_query/sdg_13_70a.json`
(2026-12-03).

### A data query with `label=both` writes a code and its name in one column

The SDMX 2.1 WADL lists a data query's `label` of the type `common:labelType`, whose
values no file of the snapshot gives (`docs/upstream/api/sdmx-rest.wadl`). The Open API document gives the SDMX 3.0 data query's
`labels` the values `id`, `name` and `both`, and says that with `both` "two columns are used
for each dimension / attribute", the code and the localized name
(`docs/upstream/api/sdmx-rest.yaml`). Eurostat answered `label=both` on an SDMX 2.1 data
query in SDMX-CSV with the header of the file without it, one column per dimension, each
cell holding the code and its English name joined by a colon, `AT:Austria`, and the
attribute `CONF_STATUS` with its code alone, `C`. `parse_sdmx_csv` reads each cell as
written.

Probe: 2026-12-03, `dataQuery`, apro_mk_cola's key `A...THS_T.AT` for 2022 and 2023 on the
main base with `label=both`,
`tests/fixtures/data_query/apro_mk_cola_AT_THS_T_2022_2023_label_both.json`, beside the
same query with `providerRef` ESTAT and no `label`,
`tests/fixtures/data_query/apro_mk_cola_AT_THS_T_2022_2023_provider_ESTAT.json`.

### A codelist in JSON-stat carries one version

The user guide says that a structure query without a version answers "all existing
versions" of the artefact
(`docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/structure-queries.md`, "About
versioned artefacts"). A codelist asked for in JSON-stat without a version answers one, its
latest, as the sample `tests/fixtures/files/codelist/statinfo.json` carries one: UNIT
answered with its version 84.0, newer than the 82.0 and 75.0 that the data structures of
apro_mk_cola and ef_m_farmleg name. `api.sdmx.code_list_query` leaves the version out for
the latest, and the reference refresh packages the version it answers.

Probe: 2026-10-27, `codeListQuery`, `GET sdmx/2.1/codelist/ESTAT/UNIT?format=JSON&lang=en`,
written here as `api.sdmx.code_list_query` builds it, since no record holds the request as
sent, version 84.0, which kept no answer; the refresh of 2026-11-27 packaged UNIT at 84.0
again, that of 2026-12-04 at 85.0 and those of 2026-12-27 and 2026-12-28 at 86.0,
`src/xippios/eurostat/reference/lists.json`.

### The main base does not serve the Comext base's CXT_FREQ

No page of the user guide says which base serves a codelist. The Comext base answers CXT_FREQ
and the main base refuses it with HTTP 404 and, the query asking for JSON, an `error` array of
one fault with the id 100, "ERR_NOT_FOUND_4: CXT_FREQ (CODE_LIST:ESTAT,*) is not available for
dissemination.", as it refuses MILK_ITEMS, the id of no codelist. Whether the Comext base
serves a codelist of the main one was not asked. `list_codes` asks the Comext base first for
an id that starts with `CXT_` and the main base first for every other, and the other one where
the first refuses so (`_client.codelist_bases`).

Probe: 2026-12-03, `codeListQuery`: CXT_FREQ on the Comext base,
`tests/fixtures/code_list_query/CXT_FREQ.json`, and on the main base,
`tests/fixtures/code_list_query/CXT_FREQ_main_base.json`, and MILK_ITEMS on the main base,
`tests/fixtures/code_list_query/unknown_codelist.json`.

### A codelist in French or German holds English labels too

The user guide says that `lang` is for "responses in languages other than English (if
supported by the content provider)"
(`docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/structure-queries.md`, the table of
the parameters), and not what a codelist holds where Eurostat has no translation of a label:
FREQ labels its code `A3` "Triannual" in French and in German as in English, beside "Mensuel"
and "Monatlich" for `M`. `list_codes` gives each label as it came.

Probe: 2026-12-03, `codeListQuery`, FREQ with `lang=fr`,
`tests/fixtures/code_list_query/FREQ_fr.json`, and with `lang=de`,
`tests/fixtures/code_list_query/FREQ_latest_de.json`.

### The Comext base's datasets take these codelists

The data structures of the Comext base's datasets name the codelists of their dimensions,
which no page of the user guide lists. Prodcom's DS-059358 2.7 and DS-059359 2.7 take
CXT_FREE_ISO for `reporter`, CXT_PRODCOM2_SOLD and CXT_PRODCOM2_TOTAL for `product` and
CXT_INDICATORS for `indicators`. Comext's trade datasets DS-045409 6.6 and DS-059341 3.7
take CXT_FREQ for `freq` (`A`, `M`), CXT_FREE_ISO for `reporter` and `partner`, CXT_NC for
`product`, CXT_EU_FLUX for `flow` and CXT_INDICATORS for `indicators`, in the order
freq.reporter.partner.product.flow.indicators; DS-045409's cube holds the indicators
VALUE_IN_EUROS, QUANTITY_IN_100KG and SUPPLEMENTARY_QUANTITY, and DS-059341's VALUE_EUR,
VALUE_NAC and QUANTITY_KG. `params.CODELISTS` declares each packaged codelist's base and
dimension from them.

Probe: 2026-10-28, `dataStructureQuery` on the Comext base, one request for each data
structure in SDMX-ML, written here in the WADL's form
(`docs/upstream/api/comext/sdmx-rest.wadl:983`), since no record holds the requests as
sent:
`GET https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/datastructure/ESTAT/DS-059358/2.7`,
`GET https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/datastructure/ESTAT/DS-059359/2.7`,
`GET https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/datastructure/ESTAT/DS-045409/6.6`
and
`GET https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/datastructure/ESTAT/DS-059341/3.7`
kept no answer (https://github.com/xippios/sdk-eurostat/pull/14 counts DS-059341's read, and
[2362757](https://github.com/xippios/sdk-eurostat/commit/2362757ca9b7b70db177b5d10cfec9696efdc8e2)
states the versions 6.6 and 3.7); and `getData`, the cubes
`tests/fixtures/get_data/DS-045409_AT_DE_15071090_2023.json` and
DS-059341's for the reporter `AT`, the partner `DE` and the product `1507` in 2023,
recorded the same day and removed with the trade tasks in 0.4.0, as it stands at
https://github.com/xippios/sdk-eurostat/blob/1713cf7ff17283a012f1b40721140b10a82b54c3/tests/fixtures/get_data/DS-059341_AT_DE_1507_2023.json.

### A structure query answers an unknown dataflow with a SOAP fault

The user guide shows the SOAP fault of the SDMX API for a data query whose codes the dataset
does not hold, fault 150 at HTTP 400 (`docs/upstream/user-guide/api-faq.md`), and for an
asynchronous extraction (`docs/upstream/user-guide/api-detailed-guidelines/asynchronous-api.md`),
and not what a structure query answers for a dataflow that Eurostat does not hold. The
main base answered the dataflow APRO_MK_XXXX with HTTP 404, `application/xml`, and a SOAP
fault with the `faultcode` 100 and the `faultstring` "ERR_NOT_FOUND_4: APRO_MK_XXXX
(DATA_FLOW:ESTAT,*) is not available for dissemination.", the text of the Statistics API's
`error` array for an unknown dataset in another form. `classify` reads a SOAP fault at
HTTP 404 as `NotFoundError` on any path, and `get_dataset_structure` and
`list_dataset_codes` refuse the dataset so.

Probe: 2026-12-03, `dataflowQuery`, APRO_MK_XXXX with `references=descendants` and
`detail=referencepartial` on the main base,
`tests/fixtures/dataflow_query/unknown_dataset.json`.

### A dataflow of the Comext base carries none of the `OBS_` annotations

The user guide's dataflow of ISOC_CI_ID_H carries the annotations `OBS_COUNT`,
`OBS_PERIOD_OVERALL_OLDEST` and `OBS_PERIOD_OVERALL_LATEST`
(`docs/upstream/user-guide/api-getting-started/sdmx2.1.md`), as apro_mk_cola's on the main
base does. The Comext base's dataflows of DS-059358 and DS-045409 carry `UPDATE_DATA` and
`UPDATE_STRUCTURE` and none of the three, so `get_dataset_structure` gives a `DS-` dataset no
number of values and no first or last period, and counts its codes in its content
constraint. Asked with `references=children`, which leaves out the codelists and concept
schemes (`docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/structure-queries.md`),
the answers name each dimension's concept by a `Ref` into a concept scheme they do not hold,
so no dimension has a label.

Probe: 2026-12-03, `dataflowQuery` with `references=children` on the Comext base,
`tests/fixtures/dataflow_query/DS-059358.json` and
`tests/fixtures/dataflow_query/DS-045409.json`.

### The Comext base's list of its dataflows in JSON is a collection

The user guide documents `format` "JSON for JSON-stat" for dataflows without its shape
(`sdmx2-1/structure-queries.md`), and lists the annotations of a dataflow in SDMX-ML
(`user-guide/api-getting-started/sdmx2.1.md`). The Comext base answered its list of every
dataflow, `resourceID` `all`, in JSON as a JSON-stat `collection` with an `updated` and one
item per dataset under `link.item`: its `label`, and its id, version, data structure and
annotations under `extension`. Each of the eleven items carried its type
(`DISSEMINATION_OBJECT_TYPE`, `DATASET`), `UPDATE_DATA`, `UPDATE_STRUCTURE`, the three
`DISSEMINATION_TIMESTAMP_*` and `ESMS_HTML`, a time under `date` and a link under `href`;
the Prodcom datasets also carried `DISSEMINATION_EXPLANATORY_LINK`. None carried
`OBS_COUNT` or an `OBS_PERIOD_*`, as "A dataflow of the Comext base carries none of the
`OBS_` annotations" has it of the answers in SDMX-ML, so `list_dataflows` gives a DS-
dataset no period and no number of values.

Probe: 2026-12-03, `dataflowQuery` on the Comext base,
`tests/fixtures/dataflow_query/comext_all.json`.

### A data structure query repeats the dataflow's data structure

The user guide lists `datastructure` among the structures a query takes and describes none of
its answers beside the one it prints for ISOC_CI_ID_H
(`docs/upstream/user-guide/api-getting-started/sdmx2.1.md`). Asked for APRO_MK_COLA's, the
main base answered one data structure, version 62.0, the one that the dataset's dataflow
answers with `references=descendants`: its 73 elements are the same in both, attribute by
attribute and text by text. `get_dataset_structure` reads that dataflow and answers the
dimensions of its data structure in key order. Both answers hold two more parts that no task
answers, the attributes of an observation, `OBS_FLAG` and `CONF_STATUS`, each with its
codelist. Without a version the main base answered one version, where the guide says that such a
query returns "all existing versions"
(`docs/upstream/user-guide/api-detailed-guidelines/sdmx2-1/structure-queries.md`).

Probe: 2026-12-27, `dataStructureQuery`, `GET sdmx/2.1/datastructure/ESTAT/APRO_MK_COLA`, sent
once, whose answer was compared with the dataflow of 2026-12-03,
`tests/fixtures/dataflow_query/apro_mk_cola.json`, and not kept.

### A concept scheme query repeats the dataflow's concept scheme

Asked for APRO_MK_COLA's concept scheme, the main base answered one, version 58.0, with the
nine concepts that the dataset's dataflow holds with `references=descendants`, each with its
names in English, French and German. Of its 61 elements one differs: the scheme that comes
with the dataflow carries the attribute `isPartial`, `false`, and the query's own does not.
`get_dataset_structure` labels each dimension from that scheme, and Eurostat answered one
version here too without one in the request.

Probe: 2026-12-27, `conceptSchemeQuery`, `GET sdmx/2.1/conceptscheme/ESTAT/APRO_MK_COLA`, sent
once, whose answer was compared with the dataflow of 2026-12-03,
`tests/fixtures/dataflow_query/apro_mk_cola.json`, and not kept.

### The category schemes hold a tree that the table of contents lacks

The user guide calls the category schemes and the categorisations the navigation tree "as SDMX
artefacts" and says of a category scheme that it is a "Hierarchy of categories"
(`docs/upstream/user-guide/api-getting-started/sdmx2.1.md`), and not how they relate to the
table of contents. The main base answered twenty category schemes with 2,122 categories, each
with its name in English, French and German and some with a link to their explanation
(`ESMS_HTML`). An annotation of the scheme, `DISSEMINATION_PERSPECTIVE_ID`, which the guide
does not name, tells three trees apart:

- `ALL_DATA`, nine schemes with 1,467 categories, are the folders below "Database by themes";
- `OTHER`, two schemes with 486 categories, are the folders of the policies and of the cross
  cutting topics;
- `T`, nine schemes with 169 categories, whose ids start with `t_`, hold Eurostat's
  pre-defined tables by theme, and none of them is a folder.

Compared by their ids with the 1,913 folder codes of the packaged table of contents, 184 of the
2,142 schemes and categories are no folder: the 178 of `T` and six of `ALL_DATA`, `prom`,
`prom_`, `ext_go_detail`, `rail_go_h`, `rail_ac_h` and `hsw_exp`. The other way, one folder is
neither, `data`, the "Database by themes" above the nine schemes. The answer's `Prepared`,
2026-12-27 at 11:15 CET, lies between two tables of contents with the same leaves and folders,
`creationDate` `20261227T1000` and `20261227T2200`, which are printed without a zone, whether
they are read as UTC or as CET. So a publication between the two answers does not explain the
difference. The answer prepared at 23:15 CET that day held the same schemes and categories, the
schemes in another order. Every leaf of the seven versions of the table of contents packaged up
to 2026-12-28 stands below "Database by themes", "EU policies" or "Cross cutting topics", the
tops of the other two trees beside `T`. `list_categories` answers all three trees.

Probe: 2026-12-27, `categorySchemeQuery`, the agency's `all`, 1,572,613 bytes, a sample of
them at `tests/fixtures/category_scheme_query/all.json`, and 2026-12-28 by the refresh,
`GET sdmx/2.1/categoryscheme/ESTAT/all`, the same counts, packaged as
`src/xippios/eurostat/reference/categories.json`; the folders in
`src/xippios/eurostat/reference/folders.json`.

### The categorisations place datasets where the table of contents does not

The user guide says that "one categorisation is referencing one dataset into a category of a
Category Scheme" (`docs/upstream/user-guide/api-getting-started/sdmx2.1.md`). The main base
answered 11,388 categorisations in about half a minute, each with a dataflow as its source, a
category as its target and its kind in the annotation `DISSEMINATION_OBJECT_TYPE`: 10,825
`DATASET`, 545 `EXTRACTION` and 18 `EXTERNAL_LINK`. Compared with the leaves of the packaged
table of contents by code and folder, a link by its `EXTERNAL_CODE`, 1,276 of them stand where
the table of contents has no such leaf, in four kinds:

- 639 in the tree `T`, of 590 pre-defined tables and datasets, 562 of which the table of
  contents lists in another folder;
- 545 extractions, each a view cut from a dataset, which it names in
  `DISSEMINATION_PARENT_ID` and the table of contents lists;
- 18 links, to the eleven datasets of the Comext base and to Comext itself;
- 74 datasets in a category that no category scheme holds.

Those 74 and 45 others, 119 in all, name such a category. The other way, 540 of the table of
contents' 10,330 places by code and folder have no categorisation, though each of its codes has
one elsewhere. The name of every categorisation but the 18 links reads `MISSING_CONTENT`, and
`EXTERNAL_URL` holds an address on 177 of the 563 that carry it. The answer's `Prepared`,
2026-12-27 at 11:03 CET, lies between the two tables of contents of the note above too, read as
UTC or as CET. So a publication between the two answers does not explain these differences
either. The answer prepared at 23:03 CET that day held the same categorisations in another
order. `list_categorisations` answers them all, those of a category that no scheme holds too.

Probe: 2026-12-27, `categorisationQuery`, the agency's `all`, 24,190,086 bytes, a sample of
them at `tests/fixtures/categorisation_query/all.json`, and 2026-12-28 by the refresh,
`GET sdmx/2.1/categorisation/ESTAT/all`, the same counts, packaged as
`src/xippios/eurostat/reference/categorisations.json`; the leaves in
`src/xippios/eurostat/reference/toc.json`.

## Catalogue API

### A leaf may print its number of values empty

A leaf of the table of contents may print its `values` element empty, `<nt:values/>`,
where the user guide describes the number of values as the "Number of actual values
included in the dataset" and marks only the data start and the data end "(if
available)" (`user-guide/api-detailed-guidelines/catalogue-api/toc.md`). The element is
present, as on every other leaf, and the leaf's other elements are printed as on any
other leaf. A data start or end that is not available is printed the same way, as an
empty `dataStart` and `dataEnd`. The package reads an empty `values` as `None`
(`Dataset.values`). The XML schema the file names, `TableOfContent.xsd`, is not in this
snapshot.

Probe: 2026-11-20, `getTocXml` (`catalogue/toc/xml`), one download, creationDate
`20261120T1004`. Of its 10,454 leaves, one pre-defined table, `tai13` ("Share of
agricultural holdings by type of manure storage facilities"), listed at two places of
the tree, printed `values` empty, and five leaves printed `dataStart` and `dataEnd`
empty; no leaf left any of the three elements out. Sample
`tests/fixtures/files/toc/ai.xml`. The table of contents fetched on 2026-10-28,
creationDate `20261028T1000`, printed a number on each of its 10,379 leaves and did not
list `tai13`.

### A leaf's short description is a table's, in plain text or HTML

The user guide lists a short description in English, French and German among what the table
of contents in XML holds
(`docs/upstream/user-guide/api-detailed-guidelines/catalogue-api/toc.md`, "TOC by format and
type of information") and says neither which leaves have one nor in what form. Eurostat
prints the element in the three languages on every leaf, empty on each dataset and on some
of the pre-defined tables. Where it holds a text, the text is plain on some tables and HTML
on others, with entities such as `&nbsp;`, a link, a list or its paragraphs in `<p>`, and
nothing on the element, whose one attribute is its language, tells the two apart. The same
text may stand in `<p>` in one release of the table of contents and without it in a later
one. The package keeps the English text as printed (`Dataset.short_description`), `None`
where the element is empty.

Probe: 2026-11-20, `getTocXml` (`catalogue/toc/xml`), one download, creationDate
`20261120T1004`: 1,445 of its 1,541 pre-defined tables held a short description, in each of
the three languages, 658 of the English ones with a tag and 787 without, and none of its
8,913 datasets did. Sample `tests/fixtures/files/toc/ai.xml`. The table of contents fetched
on 2026-12-28, creationDate `20261227T2200`, held one in English on 1,469 of its 1,572
pre-defined tables, 46 of them with a tag, and on none of its 9,069 datasets.

### A leaf names its source and no sub-title

The user guide's list of what the table of contents in XML holds
(`docs/upstream/user-guide/api-detailed-guidelines/catalogue-api/toc.md`, "TOC by format and
type of information") names a sub-title in three languages and a download in SDMX format,
and neither a source nor a unit. Eurostat prints no element of a sub-title and one
`downloadLink`, in TSV, the data query of the leaf's code. Beside them each leaf has a
`source` and a `unit` in the three languages, the `unit` empty and the `source` the
institution the data comes from, "Eurostat" on most leaves and another one, alone or beside
Eurostat, on the others. Several institutions stand in one text, joined by a semicolon, a
comma or an "and", so the package keeps the English text whole as printed
(`Dataset.source`).

Probe: 2026-11-20, `getTocXml` (`catalogue/toc/xml`), one download, creationDate
`20261120T1004`: of its 10,454 leaves 265 named another institution in `source`, among them
"European Environment Agency (EEA)", every `unit` was empty and no leaf held a second
`downloadLink`. Sample `tests/fixtures/files/toc/ai.xml`. The table of contents fetched on
2026-12-28 by the same request, `GET catalogue/toc/xml`, creationDate `20261227T2200`, named
Eurostat alone on 10,373 of its 10,641 leaves and another institution on 268, 179 of them
without Eurostat and 89 beside it, and left the `source` of none empty. An English text that
reads "Eurostat" and nothing more counts as Eurostat alone, a longer one with that word in it
as another institution beside Eurostat, and one without the word as another alone.

### The Comext base answers the table of contents with HTTP 404

The Comext base's Catalogue WADL lists `getTocXml` at `catalogue/toc/xml`
(`docs/upstream/api/comext/catalogue.wadl`), as the main base's does, and the user guide
gives the Comext base as the base of the `DS-` datasets
(`docs/upstream/user-guide/api-detailed-guidelines/prefixed-datasets.md`). The Comext base
answered the table of contents with HTTP 404, so no table of contents lists its datasets,
and `list_dataflows` reads them from the Comext base's list of its dataflows
(`dataflowQuery`).

Probe: 2026-10-28, `getTocXml`,
`GET https://ec.europa.eu/eurostat/api/comext/dissemination/catalogue/toc/xml`, which kept
no answer.

## Eurostat's website

### The website's request budget runs out within a few requests

The pages of the user guide are served by Eurostat's website, for which no page of the
snapshot gives a rate, and the API's fair-use rule names no number
(`docs/upstream/user-guide/api-detailed-guidelines/asynchronous-api.md`, "Fair use of the
service"). The website reports a small request budget in `X-Rate-Limit-Remaining`, which a
series of requests a few seconds apart drains, and then answers HTTP 429 "Quota Exhausted",
naming the wait in `X-Rate-Limit-Retry-After-Seconds` or `Retry-After`. Five seconds apart,
`scripts/refresh_upstream.py`'s pace, a capture of its 33 pages met three 429s, each
answered at the one retry after the wait the website named. The script's `PAUSE`,
`QUOTA_PAUSE` and `MAX_QUOTA_WAIT` follow from it.

Probe: 2026-10-27 and 2026-11-27, the website's pages: the first runs of the capture
script, whose requests were the snapshot's pages from
`GET https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-introduction`
on, kept no answer, and the budget, its header and the 429 stand in the script's text since
[564652c](https://github.com/xippios/sdk-eurostat/commit/564652ceb5bb7591564e12308e67c29998d7ac35)
(2026-10-27); the capture of 2026-11-27 met a 429 once at each of
`GET https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-detailed-guidelines`,
`GET https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-detailed-guidelines/catalogue-api/dcat`
and `GET https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-faq`,
retried after 25, 28 and 29 s, and kept no answer
(https://github.com/xippios/sdk-eurostat/pull/91, its live calls).
