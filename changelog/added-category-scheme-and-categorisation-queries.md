- `api.sdmx.category_scheme_query` and `api.sdmx.categorisation_query` call the SDMX 2.1 API's `categorySchemeQuery`
  and `categorisationQuery`, `category_scheme_query("ESTAT", "all")` for every category scheme, and return core's
  `Answer` around an `SdmxStructure`.
  That model gains `category_schemes`, `categorisations` and `prepared`, the time that Eurostat prepared the answer,
  and holds the new models `SdmxCategoryScheme`, `SdmxCategory`, `SdmxCategorisation` and `SdmxCategoryRef`.
  `category_scheme_path` and `categorisation_path` give the operations' paths, and `CATEGORY_SCHEME_ENDPOINT` and
  `CATEGORISATION_ENDPOINT` their names.
  (https://github.com/xippios/sdk-eurostat/issues/182)
