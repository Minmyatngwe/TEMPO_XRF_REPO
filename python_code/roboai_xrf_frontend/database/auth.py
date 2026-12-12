
import os
import secrets

import jwt
from dotenv import load_dotenv
from fastapi import HTTPException, Request, Response

load_dotenv()

JWT_API_KEY = os.getenv("JWT_API_KEY")
AUDIENCE = os.getenv("AUDIENCE")
SESSION_LIFETIME = int(os.environ["SESSION_LIFETIME"])
FRONTEND_URL = os.getenv("FRONTEND_URL")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"


def verify_api_key(received_key: str | None, expected_key: str | None) -> None:
    if not expected_key:
        raise HTTPException(503, detail="API service is not configured")

    if not received_key:
        raise HTTPException(401, detail="API key is missing")

    if not secrets.compare_digest(received_key, expected_key):
        raise HTTPException(403, detail="Invalid API key")


def check_authorization(
    authorization: str | None,
    requested_uuid: str | None = None,
) -> str:
    """Verify the existing internal service JWT (no audience claim)."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, detail="Missing or invalid authorization")

    if not JWT_API_KEY:
        raise HTTPException(503, detail="JWT service is not configured")

    token = authorization.split(" ", 1)[1]

    try:
        payload = jwt.decode(
            token,
            key=JWT_API_KEY,
            algorithms=["HS256"],
            options={"require": ["user_uuid", "exp"]},
        )
    except jwt.InvalidTokenError as e:
        raise HTTPException(401, detail="Invalid or expired token") from e

    user_uuid = payload["user_uuid"]

    if not isinstance(user_uuid, str) or not user_uuid:
        raise HTTPException(401, detail="Invalid user UUID")

    if requested_uuid is not None and user_uuid != requested_uuid:
        raise HTTPException(403, detail="You do not own this simulation")

    return user_uuid


def verify_session_jwt(authorization: str | None) -> str:
    """Legacy audience-bound JWT verifier. Not used for browser cookies."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, detail="Invalid authorization header")

    if not JWT_API_KEY:
        raise HTTPException(503, detail="JWT service is not configured")

    try:
        payload = jwt.decode(
            authorization.split(" ", 1)[1],
            key=JWT_API_KEY,
            algorithms=["HS256"],
            audience=AUDIENCE,
            options={"require": ["user_uuid", "exp"]},
        )
    except jwt.ExpiredSignatureError as e:
        raise HTTPException(401, detail="Token expired") from e
    except jwt.InvalidTokenError as e:
        raise HTTPException(401, detail="Invalid JWT") from e

    user_uuid = payload["user_uuid"]

    if not isinstance(user_uuid, str) or not user_uuid:
        raise HTTPException(401, detail="Invalid user UUID")

    return user_uuid


def check_browser_origin(request: Request) -> None:
    if not FRONTEND_URL or request.headers.get("origin") != FRONTEND_URL:
        raise HTTPException(403, detail="Invalid request origin")


def create_cookies(response: Response, session_token: str) -> None:
    response.set_cookie(
        key="roboai_xrf_session",
        value=session_token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        max_age=SESSION_LIFETIME,
        path="/",
    )
