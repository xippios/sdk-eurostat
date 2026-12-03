- `list_dataset_codes(dataset_code)` lists the codes a dataset holds, one row each with its
  dimension and label, narrowed by `dimension` and `search`: the values its filters take,
  fewer than its codelists hold. A `DS-` dataset's codes come from its content constraint and
  their labels from the codelists that `list_codes` reads.
  (ADR-0001, https://github.com/xippios/sdk-eurostat/issues/41)
