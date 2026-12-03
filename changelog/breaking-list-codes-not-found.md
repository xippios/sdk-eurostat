- `list_codes` raises `NotFoundError` for a codelist that Eurostat does not hold, after both
  of its bases were asked, and names the closest packaged codelists. A codelist that the
  package does not carry raised `UnknownCode` without a request, so an `except UnknownCode` or
  `except InvalidRequestError` no longer catches an unknown one, and the route answers HTTP
  404 where it answered 422. `""`, `"."`, `".."` and `"all"`, refused without a request as
  before, raise `InvalidRequestError` itself and no longer its subclass `UnknownCode`, the
  route's HTTP 422 unchanged.
  (https://github.com/xippios/sdk-core/issues/658,
  https://github.com/xippios/sdk-eurostat/issues/35)
