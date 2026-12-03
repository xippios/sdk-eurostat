- `parse_sdmx_csv` reads a file without `TIME_PERIOD` and `OBS_VALUE`, as
  `detail="serieskeysonly"` or `"nodata"` writes it: `SdmxCsvRow.time_period` and
  `obs_value` are `None` there, and stay text for every file the earlier calls wrote.
  (https://github.com/xippios/sdk-eurostat/issues/39)
