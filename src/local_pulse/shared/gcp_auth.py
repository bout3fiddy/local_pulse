"""HTTP authorization header helpers."""

AUTHORIZATION_HEADER = "Authorization"


def build_authorization_header(token: str, *, scheme: str = "Bearer") -> dict[str, str]:
    """
    Build a standard Authorization header for outbound HTTP calls.

    Empty/whitespace-only tokens return an empty dict to allow optional-auth flows.
    """
    normalized_token = token.strip()
    if not normalized_token:
        return {}
    return {AUTHORIZATION_HEADER: f"{scheme} {normalized_token}"}


def build_auth_headers(token: str, quota_project: str | None = None) -> dict[str, str]:
    """Build auth headers, optionally setting a quota project."""
    headers = build_authorization_header(token)
    headers["Content-Type"] = "application/json"
    if quota_project:
        headers["X-Goog-User-Project"] = quota_project
    return headers
