- A request whose URL is too long for Eurostat's network, such as a `get_data` filter of
  thousands of codes, raises `InvalidRequestError` with the length of the URL sent and how to
  send fewer codes. The page that Eurostat's network answers in place of its API was core's
  `UpstreamError`, so an `except UpstreamError` no longer catches it, and the route answers
  HTTP 422 where it answered 502.
  (https://github.com/xippios/sdk-core/issues/658,
  https://github.com/xippios/sdk-eurostat/issues/48)
