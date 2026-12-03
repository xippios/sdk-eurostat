- `download_dataset(..., format="JSON")` writes the dataset as JSON-stat, which the new
  `xippios.eurostat.parse.parse_json_stat` reads whole into a list of one `Cube`, telling a
  gzip file from a plain one by its first bytes. Its `meta.vintage` and
  `meta.published_at` come from the dataset's `updated`, with Eurostat's zone.
  (https://github.com/xippios/sdk-eurostat/issues/39)
