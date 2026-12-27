- The packaged codelists UNIT and CXT_NC hold what Eurostat served on 2026-12-27, at versions 86.0 and 12.0.
  UNIT gains `C_RCH_M` and `C_RCH_A`, the contributions to the monthly and to the annual rate of change, which
  `get_data` now takes in a `unit` filter. CXT_NC, the products of the Comext trade datasets, gains 33 codes, and
  154 of its codes have a new label.
  (https://github.com/xippios/sdk-eurostat/issues/152)
