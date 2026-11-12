Python 3.12 service. Outbound HTTP goes through src/http_client.py. The nightly job in src/jobs/nightly.py POSTs order confirmations to a partner API that is not idempotent.
