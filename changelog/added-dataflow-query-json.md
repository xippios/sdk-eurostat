- `api.sdmx.dataflow_query_json` calls the SDMX 2.1 API's `dataflowQuery` in JSON and returns
  its list of dataflows, `dataflow_query_json("ESTAT", "all", base_url=COMEXT_BASE_URL)` for
  the datasets of the Comext base; a DS- id goes to that base by itself.
  (https://github.com/xippios/sdk-eurostat/issues/36)
