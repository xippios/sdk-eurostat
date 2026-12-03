- `xippios.eurostat.errors.AsynchronousResponse`, an `InvalidRequestError`, is raised where
  Eurostat will answer a query asynchronously, which the package does not poll: the Statistics
  API's `ASYNCHRONOUS_RESPONSE` and the SDMX API's envelope that queues a download. An
  `except InvalidRequestError` catches it as before.
  (https://github.com/xippios/sdk-eurostat/issues/45)
