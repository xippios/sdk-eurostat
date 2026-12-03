- `list_datasets` lists the trade and production datasets of the Comext base after the
  table of contents, `list_datasets(search="DS-")` say, from the package's copy of that
  base's list of its dataflows, which the table of contents does not hold. Such a dataset
  has an empty `path`, and its `last_update` and `last_modified` are times with the zone
  that Eurostat prints, so the fields take a `datetime` beside a `date`. `meta.retrieved_at`
  is the older fetch of the two lists, and a note names the second.
  (https://github.com/xippios/sdk-eurostat/issues/36)
