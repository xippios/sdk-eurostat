- The README's scope leaves out the Statistics API's `getGeoCategoricalResponse` and
  `getCountryLabelResponse`, which Eurostat no longer supports, so 15 of the main base's 24
  documented operations are in scope. `get_data` with `geo_level` answers the geo codes of one
  level that a dataset holds, and `list_codes("geo")` a country's label.
  (https://github.com/xippios/sdk-eurostat/issues/160)
