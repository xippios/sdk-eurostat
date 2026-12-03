- `get_dataset_structure(dataset_code)` describes a dataset: its title, last updates, number of
  values, first and last period, and its dimensions in key order, each with its label, its
  codelist and how many codes the dataset holds. It reads Eurostat's structure in SDMX-ML, one
  request, two for a `DS-` dataset, and an unknown dataset raises `NotFoundError`.
  (ADR-0001, https://github.com/xippios/sdk-eurostat/issues/41)
