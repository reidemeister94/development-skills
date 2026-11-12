import time


def retry_with_backoff(call, attempts=3, base_delay=0.5, retry_on=(Exception,)):
    """Retry call with exponential backoff. Already used by the ERP adapter."""
    for attempt in range(attempts):
        try:
            return call()
        except retry_on:
            if attempt == attempts - 1:
                raise
            time.sleep(base_delay * 2**attempt)
