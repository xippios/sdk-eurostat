- The client's cache keeps answers of up to 16 MiB, where it kept 8, so that the products of
  Comext's trade datasets with French labels are not fetched again for each page. A cube of
  `get_data` between the two sizes is kept for five minutes too, within the cache's 64 MiB.
  (sdk-core ADR-0061, https://github.com/xippios/sdk-eurostat/issues/35)
