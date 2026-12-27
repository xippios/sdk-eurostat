- `list_datasets` answers two more fields of a leaf: `short_description`, the English text that says what a
  pre-defined table shows, and `folder`, the code of the folder the leaf stands in.
  The text comes as Eurostat prints it, with HTML in some, and is `None` on every dataset.
  The package's copy of the table of contents is fetched anew with them, so datasets that Eurostat added since 0.5.0 are
  found too and those it removed are gone.
  (https://github.com/xippios/sdk-eurostat/issues/155)
