- `download_dataset` leaves `format` and `compressed` out by default, for Eurostat's own
  default, a plain SDMX-ML 2.1 Generic file, where it asked for gzip-compressed SDMX-CSV, and
  `format="SDMX-CSV", compressed=True` asks for the file it wrote before. `format` takes each
  of the guide's four forms, and a file in one that no parser reads gives `meta.vintage` and
  `meta.published_at` as `None`, with a note.
  (https://github.com/xippios/sdk-core/issues/657,
  https://github.com/xippios/sdk-eurostat/issues/122)
