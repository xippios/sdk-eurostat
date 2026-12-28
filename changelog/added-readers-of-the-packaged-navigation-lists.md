- `folders()`, `categories()` and `categorisations()` of `xippios.eurostat.params` return the packaged records that
  `list_folders`, `list_categories` and `list_categorisations` search, each a `Folder`, a `SchemeCategory` or a
  `Categorisation`, new models of `xippios.eurostat.models`.
  The constants `FOLDERS`, `CATEGORIES` and `CATEGORISATIONS` name the lists, as in `packaged(FOLDERS)`.
  `ListInfo` gains `prepared`, the time that Eurostat prepared the answer behind the categories or the
  categorisations, which is `None` for every other list.
  (https://github.com/xippios/sdk-eurostat/issues/182)
