- `list_datasets` takes `path`, a folder's English title, `"Milk and milk products"` say, or
  several in a row joined with `" > "`, and keeps the leaves below it, in the folders under
  it too. Each title is compared whole and ignoring case, and a path with an empty folder is
  refused with `InvalidRequestError`.
  (https://github.com/xippios/sdk-eurostat/issues/58)
