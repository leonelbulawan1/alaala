"""Typed exception hierarchy for MMK – Maalaala Mo Kaya.

Every exception carries two messages:

* ``public_message`` – safe to show to an end user. It never contains entry
  content, entry metadata, stack traces or internal identifiers.
* ``str(exc)`` / ``detail`` – internal diagnostics for logs only.
"""

from __future__ import annotations


class AlaalaError(Exception):
    """Base class for all domain errors."""

    public_message = "The request could not be completed."
    status_code = 400
    code = "alaala_error"

    def __init__(self, detail: str = "", *, public_message: str | None = None):
        super().__init__(detail or self.public_message)
        self.detail = detail or self.public_message
        if public_message is not None:
            self.public_message = public_message


# ---------------------------------------------------------------- access
class AccessDenied(AlaalaError):
    """Raised when Prolog does not prove a permission (deny-by-default)."""

    public_message = "There is no record I can share about that."
    status_code = 403
    code = "access_denied"


class AuthorizationUnavailable(AccessDenied):
    """Raised when the Prolog engine cannot be reached. Always fails closed."""

    public_message = (
        "The authorization service is unavailable, so access is denied. "
        "Please try again later."
    )
    status_code = 503
    code = "authorization_unavailable"


class PolicyFrozen(AccessDenied):
    """Raised when someone tries to change a policy after the death trigger."""

    public_message = "This policy is frozen and can no longer be modified."
    status_code = 409
    code = "policy_frozen"


class AmbiguousName(AlaalaError):
    """Raised when a name matches more than one person. We never guess."""

    public_message = "That name matches more than one person. Please be more specific."
    status_code = 409
    code = "ambiguous_name"

    def __init__(self, name: str, candidates: list[str] | tuple[str, ...] = ()):
        super().__init__(f"Name {name!r} is ambiguous: {list(candidates)}")
        self.name = name
        self.candidates = tuple(candidates)


# ---------------------------------------------------------------- integrity
class TamperDetected(AlaalaError):
    """Raised when hash-chain verification fails."""

    public_message = "Vault integrity verification failed. Affected records are withheld."
    status_code = 409
    code = "tamper_detected"

    def __init__(self, detail: str, *, report: object | None = None):
        super().__init__(detail)
        self.report = report


class AppendOnlyViolation(AlaalaError):
    """Raised when code attempts to update or delete a historical entry."""

    public_message = "Diary entries are append-only and cannot be overwritten."
    status_code = 409
    code = "append_only_violation"


# ---------------------------------------------------------------- policy language
class PolicyError(AlaalaError):
    """Base class for policy-language errors."""

    status_code = 422
    code = "policy_error"

    def __init__(self, message: str, line: int | None = None, column: int | None = None):
        location = f" (line {line}, column {column})" if line is not None else ""
        super().__init__(f"{message}{location}", public_message=f"{message}{location}")
        self.message = message
        self.line = line
        self.column = column

    def to_dict(self) -> dict:
        return {"message": self.message, "line": self.line, "column": self.column,
                "kind": self.code}


class PolicySyntaxError(PolicyError):
    """Raised by the lexer or parser. A syntax error never activates a policy."""

    code = "policy_syntax_error"


class PolicySemanticError(PolicySyntaxError):
    """Raised by the interpreter when a well-formed program is meaningless
    (unknown beneficiary, impossible date, unknown writing mode...).

    It subclasses :class:`PolicySyntaxError` so callers that only handle the
    handout's required exception still reject the policy as a whole.
    """

    code = "policy_semantic_error"


# ---------------------------------------------------------------- AI
class AIProviderError(AlaalaError):
    public_message = "The assistant is temporarily unavailable. No information was shared."
    status_code = 502
    code = "ai_provider_error"


class CitationValidationError(AlaalaError):
    public_message = "The answer could not be verified against the diary, so it is not shown as grounded."
    status_code = 200
    code = "citation_validation_failed"


# ---------------------------------------------------------------- auth / misc
class AuthenticationFailed(AlaalaError):
    public_message = "Invalid email or password."
    status_code = 401
    code = "authentication_failed"


class NotFound(AlaalaError):
    public_message = "Not found."
    status_code = 404
    code = "not_found"


class ValidationFailed(AlaalaError):
    status_code = 422
    code = "validation_failed"


class RateLimited(AlaalaError):
    public_message = "Too many requests. Please wait a moment and try again."
    status_code = 429
    code = "rate_limited"
