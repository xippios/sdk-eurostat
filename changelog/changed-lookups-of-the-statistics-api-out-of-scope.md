- The README's scope leaves out four operations, so 13 of the main base's 24 documented operations are in
  scope.
  Eurostat no longer supports the Statistics API's `getGeoCategoricalResponse` and `getCountryLabelResponse`,
  and `get_data` with `geo_level` answers the geo codes of one level that a dataset holds and
  `list_codes("geo")` a country's label.
  The SDMX 2.1 API's `dataStructureQuery` and `conceptSchemeQuery` repeat what `get_dataset_structure` reads
  already.
  (https://github.com/xippios/sdk-eurostat/issues/160, https://github.com/xippios/sdk-eurostat/issues/161)
