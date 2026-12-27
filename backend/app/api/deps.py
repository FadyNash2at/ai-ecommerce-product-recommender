import uuid
from fastapi import Header, HTTPException, Query, status


def normalize_session_id(value: str) -> str:
    """Validate that the given string is a valid UUID and return its canonical lowercase string.

    Raises:
        HTTPException: 422 Unprocessable Entity if value is not a valid UUID.
    """
    try:
        parsed = uuid.UUID(value)
        return str(parsed).lower()
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=422,
            detail="Invalid session_id: must be a UUID",
        )


def get_session_id(
    session_id: str | None = Query(None),
    x_session_id: str | None = Header(None, alias="X-Session-ID"),
) -> str:
    """FastAPI dependency to extract and validate required session_id.

    Prefers the X-Session-ID header, falls back to the session_id query parameter.
    Raises 400 if both are missing.
    Raises 422 if the session ID is not a valid UUID.
    """
    raw_id = x_session_id or session_id
    if not raw_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Session ID is required",
        )
    return normalize_session_id(raw_id)


def get_optional_session_id(
    session_id: str | None = Query(None),
    x_session_id: str | None = Header(None, alias="X-Session-ID"),
) -> str | None:
    """FastAPI dependency to extract and validate optional session_id.

    Returns None if missing. Raises 422 if present but not a valid UUID.
    """
    raw_id = x_session_id or session_id
    if not raw_id:
        return None
    return normalize_session_id(raw_id)


def normalize_client_id(value: str) -> str:
    """Validate that the given string is a valid UUID and return its canonical lowercase string.

    Raises:
        HTTPException: 422 Unprocessable Entity if value is not a valid UUID.
    """
    try:
        parsed = uuid.UUID(value)
        return str(parsed).lower()
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=422,
            detail="Invalid client_id: must be a UUID",
        )


def get_optional_client_id(
    x_client_id: str | None = Header(None, alias="X-Client-ID"),
) -> str | None:
    """FastAPI dependency to extract and validate optional client_id from X-Client-ID header."""
    if not x_client_id:
        return None
    return normalize_client_id(x_client_id)


def get_client_id(
    x_client_id: str | None = Header(None, alias="X-Client-ID"),
) -> str:
    """FastAPI dependency to extract and validate required client_id from X-Client-ID header.

    Raises 400 if missing.
    Raises 422 if not a valid UUID.
    """
    if not x_client_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Client ID is required",
        )
    return normalize_client_id(x_client_id)
