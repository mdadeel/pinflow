import logging
import time

import httpx

log = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
# For non-idempotent requests (e.g. creating a pin) only retry when the server
# cannot have acted on the request: it was rate-limited (429), or the
# connection was never established. A 5xx, a read timeout or a dropped
# connection may come after the server already created the resource, so a
# retry could create a duplicate.
NON_IDEMPOTENT_RETRYABLE_STATUS = {429}
NON_IDEMPOTENT_RETRYABLE_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout)
# Upper bound for a server-supplied Retry-After, so one response cannot stall
# the publishing thread for hours.
MAX_RETRY_AFTER_SECONDS = 60.0


class HTTPTooManyRetries(RuntimeError):
    pass


def request_with_retry(method: str, url: str, *, tries: int = 3,
                       timeout: float = 120.0, idempotent: bool = True,
                       **kw) -> httpx.Response:
    retry_status = RETRYABLE_STATUS if idempotent else NON_IDEMPOTENT_RETRYABLE_STATUS
    retry_errors = httpx.HTTPError if idempotent else NON_IDEMPOTENT_RETRYABLE_ERRORS
    delay = 2.0
    last: Exception | str | None = None
    for attempt in range(1, tries + 1):
        try:
            r = httpx.request(method, url, timeout=timeout, **kw)
            if r.status_code not in retry_status:
                r.raise_for_status()
                return r
            last = f"HTTP {r.status_code}"
            if attempt < tries:
                # Retry-After may be seconds ("30") or an HTTP-date; bad/negative -> backoff delay
                try:
                    wait = float(r.headers.get("retry-after"))
                except (TypeError, ValueError):
                    wait = delay
                else:
                    if wait < 0:
                        wait = delay
                wait = min(wait, MAX_RETRY_AFTER_SECONDS)
                log.warning("%s %s -> %s, retry %d/%d in %.0fs",
                            method, url, r.status_code, attempt, tries, wait)
                time.sleep(wait)
        except httpx.HTTPStatusError:
            raise                      # non-retryable HTTP error -> caller sees it
        except retry_errors as e:
            last = e
            if attempt < tries:
                log.warning("network error %r on %s %s, retry %d/%d in %.0fs",
                            e, method, url, attempt, tries, delay)
                time.sleep(delay)
        delay *= 2
    raise HTTPTooManyRetries(f"{method} {url} failed after {tries} attempts ({last})")
