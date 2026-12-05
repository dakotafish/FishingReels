"""Log hygiene helpers."""

import logging
import re

# Matches sensitive query-param values:
# - ``secret``: the MediaMTX auth callback (MTX_AUTHHTTPADDRESS) can't send
#   custom headers, so it carries the webhook secret in the URL.
# - ``code`` / ``state``: the Google OAuth callback carries the authorization
#   code and CSRF state in the URL.
# Without this filter they'd land in every access-log line for those endpoints.
# The lookbehind keeps e.g. ``postcode=`` / ``mystate=`` untouched.
_SECRET_QUERY_RE = re.compile(r"((?<![A-Za-z0-9_])(?:secret|code|state)=)[^&\s\"']+")


class RedactSecretQueryFilter(logging.Filter):
    """Scrubs ``secret=`` / ``code=`` / ``state=`` values from access-log lines."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.args:
            record.args = tuple(
                _SECRET_QUERY_RE.sub(r"\1[redacted]", arg)
                if isinstance(arg, str)
                else arg
                for arg in record.args
            )
        return True


def install_log_redaction() -> None:
    logging.getLogger("uvicorn.access").addFilter(RedactSecretQueryFilter())
