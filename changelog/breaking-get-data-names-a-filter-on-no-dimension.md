- `get_data` names a filter that is no dimension of a `DS-` dataset, with the dataset's
  dimensions, where Eurostat refuses the query as too large or queues it without naming the
  filter: it asks for the dataset's dataflow, one more request, and raises
  `InvalidRequestError`. The refusal as too large was core's `QueryTooLarge`, so an
  `except QueryTooLarge` no longer catches it; `except InvalidRequestError` does, and the
  route's HTTP 422 is unchanged. Where every filter names a dimension, or the dataflow cannot
  be read, Eurostat's refusal stands.
  (https://github.com/xippios/sdk-core/issues/658,
  https://github.com/xippios/sdk-eurostat/issues/44)
