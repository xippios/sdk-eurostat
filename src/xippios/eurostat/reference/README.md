# Reference data for Eurostat dissemination API

The lists that `list_datasets`, `list_folders`, `list_dataflows`, `list_categories`,
`list_categorisations` and `list_codes` answer from ship here as JSON, versioned with the
package: the twenty-three lists are packaged-list files (conventions §3, sdk-core ADR-0041) that `xippios.core.PackagedList.load` reads through
`params.py`, and `lists.json` beside them is a plain derived index, read with `load_json`:

```python
from xippios.core import PackagedList

geo = PackagedList.load("xippios.eurostat", "geo")
geo.records[0]  # {"code": "EUR", "label": "Europe*"}
```

- `toc.json`: every leaf of the Catalogue API's table of contents, datasets and
  pre-defined tables (about 7.9 MB, the largest file here), with its code, type, English title, the folders above it
  (`path`, their English titles joined with ` > `), `lastUpdate` and `lastModified`,
  which the table of contents prints day first (`05.11.2026`) and the script, from 0.4.0
  on, writes as ISO dates (`2026-11-05`), the form `dump_upstream` writes a date in, and
  `dataStart`, `dataEnd` and `values` as printed, and from 0.5.0 on `metadata_html`, the
  leaf's `metadata` in the `html` format, the page that explains the dataset, and from
  0.5.1 on `shortDescription`, its short description in English as printed, `null` where
  Eurostat prints none, `folder`, the code of the folder it stands in, and `source`, the
  institution that Eurostat names for its data, in English as printed. The package
  reads a date in either form, as the file written on 2026-11-27 held the printed one, and
  a leaf without one of the four later fields as one without that value.
- `folders.json`: every folder of the same table of contents, from 0.5.1 on, with its code,
  its English title and the code of the folder above it (`parent`), `null` at the top. It
  comes from the answer that `toc.json` comes from, without a request of its own, so a
  refresh writes both or neither; its `param` is `folder`, the field of a leaf that holds
  its code.
- `<codelist>.json`, the codelist's id lower-cased: the codes and English labels of one
  SDMX codelist, the latest version, in upstream's order, its `param` the dimension it
  feeds (`params.CODELISTS`). Twelve come from the main base, the codelists of the
  dimensions of apro_cpnh1, apro_mk_cola and ef_m_farmleg, each feeding the dimension
  named as its id lower-cased; six from the Comext base,
  `https://ec.europa.eu/eurostat/api/comext/dissemination`. Three are the codelists of the
  Prodcom datasets DS-059358 and DS-059359: `cxt_prodcom2_sold.json` and
  `cxt_prodcom2_total.json`, their `product` codes (the second a part of the first), and
  `cxt_indicators.json`, the `indicators` codes of both, which Comext's trade datasets
  share. Three are the codelists of the Comext trade datasets DS-045409 and DS-059341:
  `cxt_nc.json`, their `product` codes, the Combined Nomenclature's eight-digit codes with
  the HS chapters, headings and subheadings (about 7 MB);
  `cxt_free_iso.json`, their `reporter` and `partner` codes, its `param` the first of the
  two, which the Prodcom datasets' `reporter` takes too; and `cxt_eu_flux.json`, their
  `flow` codes, a codelist without a `LAST_UPDATED` annotation.
- `comext_dataflows.json`: the Comext base's list of its dataflows, its DS- datasets of
  trade and production, which its table of contents does not list: each dataflow as
  Eurostat sent it in JSON, its `label`, its `extension` with its id and version, the data
  structure it follows and its annotations, the times of its last data update and
  structure change (`UPDATE_DATA`, `UPDATE_STRUCTURE`) and the page that explains it
  (`ESMS_HTML`) among them. `list_dataflows` reads each as a `ComextDataflow`.
- `categories.json`: the category schemes of the SDMX 2.1 API, Eurostat's navigation tree,
  from 0.5.1 on: each scheme and each category below it, with its `category_scheme`, its
  `category`, the ids from the scheme's top down to it, joined with dots, which a scheme's
  own row lacks, its `id`, its English `label` and, where Eurostat gives them, the tree it
  stands in (`dissemination_perspective_id`) and the page that explains it (`esms_html`).
  Its `param` is `category`, the field of a categorisation that names one.
- `categorisations.json`: the categorisations of the same API, what stands in each
  category, from 0.5.1 on (about 3.2 MB): the `source`, a dataset's code in capitals,
  its `category_scheme` and `category`, and the annotations that tell a dataset, an
  extraction and a link apart, their names in snake case as `Categorisation` has them,
  each where Eurostat gives it. A `label` stands on the links alone, the only ones that
  Eurostat names.
- `lists.json`: not a packaged list but a derived index, plain JSON read with
  `load_json`: `fetched`, the latest `fetched` among the packaged lists, and `lists`,
  one record per packaged list with upstream's release identifiers, the TOC's
  `creationDate`, for its folders too, a codelist's `version` and `LAST_UPDATED`, the list of
  dataflows' `updated` and the categories' and the categorisations' `Prepared`, which the
  list tasks read for `meta.vintage` and `meta.published_at`; a packaged-list file has no key for
  them (sdk-core ADR-0041, decision 5; https://github.com/xippios/sdk-core/issues/81). It
  is derived from the twenty-two answers the packaged lists come from and names no upstream
  operation, so it has no origin and no row in the table below.

The script, not the package, parses the TOC's XML, and it reads the codelists and the list
of dataflows as JSON-stat (decision D1 of https://github.com/xippios/sdk-eurostat/pull/6)
and the categories and the categorisations in SDMX-ML, the one form they come in, through
the package's reader; at run time the package parses a dataset's structure alone, in
SDMX-ML (ADR-0001). A record's fields are upstream's
where upstream names them (`lastUpdate`, `shortDescription`, `source`), and `path`, `folder`,
`parent`, `metadata_html`, `code` and `label` name what the package reads out of the tree's
nesting, a leaf's `metadata` link in the `html` format and a codelist's `category`. No enum is generated from these lists, too
large for one, so the package holds no `enums.py`.

Each packaged-list file holds `{"param", "endpoint", "fetched", "records"}` and an
optional `"note"`. The records of `comext_dataflows.json` keep upstream's field names
whole, each dataflow as Eurostat sent it; a leaf of `toc.json` carries the package's
`path`, `metadata_html` and `folder` beside the names the TOC prints, and a folder of
`folders.json` its `parent`; the records of `categories.json` and `categorisations.json`
are the package's own, in the names of `SchemeCategory` and `Categorisation`; and a
codelist's file holds the package's `code` and `label` alone, read out of the answer's `category`. The files are
written by `/refresh-reference-data`'s script, `scripts/refresh_reference.py`, with
`PackagedList.write`, never by hand, and read with `PackagedList.load`; the script
rewrites the table below, a run with `--only` the rows of the lists it names and no
other, but `toc` and `folders` together, which one answer gives, and `categories` and
`categorisations` together, since the second names its categories by the ids of the first.
One row per packaged list: Origin is the endpoint it was fetched from, the path
on the main base and the full URL on the Comext base, as the file's `endpoint` records
it, none being rebuilt from a `docs/upstream/` file; Fetched is the UTC time of that
fetch.

| File | Origin | Fetched |
| --- | --- | --- |
| `toc.json` | `catalogue/toc/xml` | 2026-12-27T17:39:23Z |
| `freq.json` | `sdmx/2.1/codelist/ESTAT/FREQ` | 2026-12-03T11:28:21Z |
| `geo.json` | `sdmx/2.1/codelist/ESTAT/GEO` | 2026-12-03T11:28:24Z |
| `unit.json` | `sdmx/2.1/codelist/ESTAT/UNIT` | 2026-12-27T13:09:13Z |
| `crops.json` | `sdmx/2.1/codelist/ESTAT/CROPS` | 2026-12-03T11:28:29Z |
| `strucpro.json` | `sdmx/2.1/codelist/ESTAT/STRUCPRO` | 2026-12-03T11:28:35Z |
| `milkitem.json` | `sdmx/2.1/codelist/ESTAT/MILKITEM` | 2026-12-03T11:28:38Z |
| `dairyprod.json` | `sdmx/2.1/codelist/ESTAT/DAIRYPROD` | 2026-12-03T11:28:38Z |
| `statinfo.json` | `sdmx/2.1/codelist/ESTAT/STATINFO` | 2026-12-03T11:28:40Z |
| `leg_form.json` | `sdmx/2.1/codelist/ESTAT/LEG_FORM` | 2026-12-03T11:28:42Z |
| `farmtype.json` | `sdmx/2.1/codelist/ESTAT/FARMTYPE` | 2026-12-03T11:28:46Z |
| `so_eur.json` | `sdmx/2.1/codelist/ESTAT/SO_EUR` | 2026-12-03T11:28:47Z |
| `uaarea.json` | `sdmx/2.1/codelist/ESTAT/UAAREA` | 2026-12-03T11:28:48Z |
| `cxt_prodcom2_sold.json` | `https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/codelist/ESTAT/CXT_PRODCOM2_SOLD` | 2026-12-03T11:28:50Z |
| `cxt_prodcom2_total.json` | `https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/codelist/ESTAT/CXT_PRODCOM2_TOTAL` | 2026-12-03T11:28:52Z |
| `cxt_indicators.json` | `https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/codelist/ESTAT/CXT_INDICATORS` | 2026-12-03T11:28:54Z |
| `cxt_nc.json` | `https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/codelist/ESTAT/CXT_NC` | 2026-12-27T13:09:29Z |
| `cxt_free_iso.json` | `https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/codelist/ESTAT/CXT_FREE_ISO` | 2026-12-03T11:28:58Z |
| `cxt_eu_flux.json` | `https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/codelist/ESTAT/CXT_EU_FLUX` | 2026-12-03T11:29:02Z |
| `comext_dataflows.json` | `https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/dataflow/ESTAT/all` | 2026-12-03T11:29:04Z |
| `folders.json` | `catalogue/toc/xml` | 2026-12-27T17:39:23Z |
| `categories.json` | `sdmx/2.1/categoryscheme/ESTAT/all` | 2026-12-27T16:23:06Z |
| `categorisations.json` | `sdmx/2.1/categorisation/ESTAT/all` | 2026-12-27T16:23:38Z |
