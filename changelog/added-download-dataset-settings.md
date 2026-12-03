- `download_dataset` takes every setting of the data query: `provider_ref`,
  `first_n_observations`, `detail`, `return_data`, `lang`, `label`, `format` and `compressed`,
  each left out by default, for Eurostat's own. `detail`, `return_data`, `label` and `format`
  take the new value sets `Detail`, `ReturnData`, `Label` and `DataFormat` of
  `xippios.eurostat.models` or their values as text, `lang` takes `Lang`, and a value outside
  its set is refused before the request.
  (https://github.com/xippios/sdk-eurostat/issues/39,
  https://github.com/xippios/sdk-eurostat/issues/122)
