- `list_codes` lists any of Eurostat's codelists by its id, `list_codes("na_item")` say, where
  it listed the eighteen that the package carries. Another one is asked of Eurostat, with two
  requests at most, and cached for five minutes, and the eighteen come from the package in
  English, as before. Its `meta.endpoint` is `codeListQuery`, and a page after the first over
  MCP sends no request, on either base.
  (https://github.com/xippios/sdk-eurostat/issues/35,
  https://github.com/xippios/sdk-eurostat/issues/59,
  https://github.com/xippios/sdk-eurostat/issues/128,
  https://github.com/xippios/sdk-eurostat/issues/129)
