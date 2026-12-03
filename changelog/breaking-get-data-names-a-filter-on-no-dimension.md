- `get_data` names a filter that is no dimension of a `DS-` dataset, with the dataset's
  dimensions, where Eurostat refuses the query as too large or queues it without naming the
  filter, after one more request for the dataset's dataflow. It raises `InvalidRequestError`
  where the refusal as too large raised core's `QueryTooLarge`, so an `except QueryTooLarge`
  no longer catches it, while `except InvalidRequestError` does and the route's HTTP 422 is
  unchanged. Where every filter names a dimension, or the dataflow cannot be read,
  Eurostat's refusal stands.
  (https://github.com/xippios/sdk-core/issues/658,
  https://github.com/xippios/sdk-eurostat/issues/44)
