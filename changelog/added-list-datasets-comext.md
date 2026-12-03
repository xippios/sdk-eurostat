- `list_datasets` lists the trade and production datasets of the Comext base after the
  table of contents, `list_datasets(search="DS-")` say, from the package's copy of that
  base's list of its dataflows, which the table of contents does not hold. Each is a
  `ComextDataflow` under its dataflow's own names: `id`, `label`,
  `dissemination_object_type`, `update_data` and `update_structure` with the zone that
  Eurostat prints, and `esms_html`. `meta.retrieved_at` is the older fetch of the two lists,
  and a note names the second.
  (https://github.com/xippios/sdk-eurostat/issues/36,
  https://github.com/xippios/sdk-eurostat/issues/125)
