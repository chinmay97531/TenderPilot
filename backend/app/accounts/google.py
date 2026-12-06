"""Google OpenID Connect authorization code exchange."""

import re
from base64 import urlsafe_b64encode
from hashlib import sha256
from secrets import compare_digest
from urllib.parse import urlencode

import anyio
import httpx
import jwt
from pydantic import BaseModel, Field, SecretStr, ValidationError

from app.accounts.avatar_images import AvatarError, google_image_url
from app.accounts.schemas import Email, Name
from app.core.config import Settings

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
KEYS = "https://www.googleapis.com/oauth2/v3/certs"
USERINFO = "https://openidconnect.googleapis.com/v1/userinfo"
CALLBACK = "/api/workspace/auth/google/callback"


class GoogleIdentity(BaseModel):
    sub: str = Field(min_length=1, max_length=255)
    email: Email
    name: Name | None = None
    email_verified: bool
    picture: str | None = None
    profile_token: SecretStr | None = Field(default=None, exclude=True, repr=False)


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
            payload = response.json()
            token = payload["id_token"]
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
        picture = claims.get("picture")
        if not isinstance(picture, str) or len(picture) > 2048:
            claims.pop("picture", None)
        # Build this field only from the token exchange, never from ID token claims.
        claims.pop("profile_token", None)
        identity = GoogleIdentity.model_validate(claims)
        access = payload.get("access_token")
        if isinstance(access, str) and len(access) <= 8192 and re.fullmatch(r"[!-~]+", access):
            identity.profile_token = SecretStr(access)
        return identity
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


async def picture_url(identity: GoogleIdentity) -> str | None:
    picture = identity.picture
    if picture and google_image_url(picture):
        return picture
    if identity.profile_token is None:
        return picture
    try:
        with anyio.fail_after(3):
            async with httpx.AsyncClient(
                timeout=2, follow_redirects=False, trust_env=False
            ) as client:
                response = await client.get(
                    USERINFO,
                    headers={
                        "Authorization": "Bearer " + identity.profile_token.get_secret_value()
                    },
                )
                response.raise_for_status()
                info = response.json()
        if not isinstance(info, dict) or info.get("sub") != identity.sub:
            raise AvatarError(422)
        fallback = info.get("picture")
        return fallback if isinstance(fallback, str) and fallback else picture
    except (httpx.HTTPError, ValueError, TimeoutError):
        raise AvatarError(503) from None
