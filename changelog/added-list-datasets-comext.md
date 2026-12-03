- `list_dataflows` lists the trade and production datasets of the Comext base,
  `list_dataflows(search="DS-")` say, from the package's copy of that base's list of its
  dataflows, which the table of contents that `list_datasets` reads does not hold. Each is a
  `ComextDataflow` under its dataflow's own names: `id`, `label`,
  `dissemination_object_type`, `update_data` and `update_structure` with the zone that
  Eurostat prints, and `esms_html`. Over MCP it is the tool `eurostat_list_dataflows`, and
  `meta.vintage` is the list's `updated` as Eurostat prints it.
  (https://github.com/xippios/sdk-eurostat/issues/36,
  https://github.com/xippios/sdk-eurostat/issues/125)
