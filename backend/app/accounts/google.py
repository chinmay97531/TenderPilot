"""Google OpenID Connect authorization code exchange."""

from base64 import urlsafe_b64encode
from hashlib import sha256
from secrets import compare_digest
from urllib.parse import urlencode

import httpx
import jwt
from pydantic import BaseModel, Field, ValidationError

from app.accounts.schemas import Email, Name
from app.core.config import Settings

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
KEYS = "https://www.googleapis.com/oauth2/v3/certs"
CALLBACK = "/api/workspace/auth/google/callback"


class GoogleIdentity(BaseModel):
    sub: str = Field(min_length=1, max_length=255)
    email: Email
    name: Name | None = None
    email_verified: bool


def challenge(verifier: str) -> str:
    return urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")


def authorization_url(settings: Settings, state: str, nonce: str, verifier: str) -> str:
    return (
        AUTHORIZE
        + "?"
        + urlencode(
            {
                "client_id": settings.google_client_id,
                "redirect_uri": settings.cors_origins[0] + CALLBACK,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "nonce": nonce,
                "code_challenge": challenge(verifier),
                "code_challenge_method": "S256",
            }
        )
    )


async def exchange(settings: Settings, code: str, nonce: str, verifier: str) -> GoogleIdentity:
    secret = settings.google_client_secret
    assert secret is not None
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False, trust_env=False) as client:
            response = await client.post(
                TOKEN,
                data={
                    "client_id": settings.google_client_id or "",
                    "client_secret": secret.get_secret_value(),
                    "redirect_uri": settings.cors_origins[0] + CALLBACK,
                    "code": code,
                    "code_verifier": verifier,
                    "grant_type": "authorization_code",
                },
            )
            response.raise_for_status()
            token = response.json()["id_token"]
            if not isinstance(token, str) or len(token) > 8192:
                raise ValueError
            header = jwt.get_unverified_header(token)
            response = await client.get(KEYS)
            response.raise_for_status()
        key = next(
            item
            for item in response.json()["keys"]
            if item["kid"] == header.get("kid") and item["kty"] == "RSA"
        )
        claims = jwt.decode(
            token,
            jwt.PyJWK.from_dict(key, algorithm="RS256"),
            algorithms=["RS256"],
            audience=settings.google_client_id,
            issuer=["https://accounts.google.com", "accounts.google.com"],
            options={"require": ["exp", "iat", "iss", "aud", "sub", "nonce"], "strict_aud": True},
        )
        if (
            not isinstance(claims["nonce"], str)
            or not compare_digest(claims["nonce"], nonce)
            or claims.get("email_verified") is not True
            or claims.get("azp", settings.google_client_id) != settings.google_client_id
        ):
            raise ValueError
        return GoogleIdentity.model_validate(claims)
    except (
        httpx.HTTPError,
        jwt.PyJWTError,
        KeyError,
        TypeError,
        ValueError,
        StopIteration,
        ValidationError,
    ):
        raise ValueError("Google identity verification failed") from None
