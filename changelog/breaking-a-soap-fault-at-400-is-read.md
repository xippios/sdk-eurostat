- A refusal of the SDMX API at HTTP 400 written as a SOAP fault, as `download_dataset` gets
  for a code that the dataset's structure does not allow in its `key`, raises
  `InvalidRequestError` with Eurostat's fault, and its fault 100, no results, `NotFoundError`.
  It was core's `UpstreamError`, so an `except UpstreamError` no longer catches it, and the
  route answers HTTP 422 or 404 where it answered 502.
  (https://github.com/xippios/sdk-core/issues/658,
  https://github.com/xippios/sdk-eurostat/issues/110)
