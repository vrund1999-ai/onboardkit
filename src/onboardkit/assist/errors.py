"""Why no answer came back from the AI service, one error for each reason (E18-S2).

The messages are written here and never repeat what the service or the SDK said, so no
credential and no request content can turn up in them.
"""

from __future__ import annotations


class ServiceError(Exception):
    """No answer to use. The message says why in plain words."""

    # Of a response that was received and not used, for the record of the exchange.
    request_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


class NoCredentialsError(ServiceError):
    pass


class NoConnectionError(ServiceError):
    pass


class RateLimitedError(ServiceError):
    pass


class RefusedError(ServiceError):
    pass


class CutOffError(ServiceError):
    pass


class BadAnswerError(ServiceError):
    pass


class ServiceFailedError(ServiceError):
    pass


HOW_TO_SIGN_IN = (
    "no working credential for the Claude API. Run `ant auth login` (a Claude Console account, "
    "separate from claude.ai, which is billed for the use), or set ANTHROPIC_API_KEY. The ant "
    "command line: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart"
)
