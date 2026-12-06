# Accounts and authentication

The account API uses Argon2id password hashes, HS256 access JWTs, and opaque
rotating refresh tokens. Access JWTs are short-lived and use fixed issuer,
audience, token type, and required expiry and issue-time claims. PostgreSQL
checks the session and user status on every protected request. Refresh
rotation retains SHA-256 digests of spent tokens until session deletion.
An already-used token revokes the session. The frontend serializes refresh
within a tab and across browsers that support Web Locks. A replay can require
a fresh sign-in. [PyJWT API](https://pyjwt.readthedocs.io/en/stable/api.html) ·
[Argon2 PasswordHasher](https://argon2-cffi.readthedocs.io/en/stable/api.html)

Access and refresh use host-only, HTTP-only, SameSite=Lax cookies. Production
sets Secure and requires an HTTPS configured Origin for writes. The local
development setup uses loopback HTTP. A same-origin Next.js route forwards
only the account cookies to an allowlisted FastAPI path and forwards only
the account Set-Cookie response headers back. Private responses use
`Cache-Control: private, no-store`. Both the bridge and the backend check
the Origin for writes. The bridge rejects cross-origin requests and has a
128 KiB body cap. Tokens never enter browser localStorage.

Valkey enforces atomic expiring rate counters for credential, refresh and
recovery routes. Browser-supplied forwarded IP headers are not trusted.
Behind the same-origin bridge the IP ceiling can be shared, alongside
the per-account limit. Login uses a dummy password check for unknown
accounts. Signup and recovery requests have generic acknowledgments.
Account type is user-editable. Authorization role is assigned by the
server, and no role-management endpoint is exposed.

Password reset and verification use expiring single-use token hashes.
In development, setting `AUTH_DEV_OUTBOX=true` writes delivery messages
to ignored `local-data/account-outbox/`. The directory must be mode 0700
and files are mode 0600. An authorized local operator can copy the code into
the verification or reset page and remove the local spool file. The
application does not return the code through HTTP. Production ignores
this option. External email delivery requires a future provider and has
not been claimed or verified.

Password change and password reset revoke all current sessions. A user may
revoke individual sessions and delete their account using their current
password. Account deletion cascades to owned profiles, private assessments,
checklists, saved tender associations and session/token metadata. Tender
catalogue and source evidence are owned separately. Profile deletion removes
only the profile and its private assessment history. Development outbox
messages are local operator files and should be removed after delivery.
Database backups follow the operator's backup retention policy.

## Browser entry flow

Visitors entering `/` go to `/sign-in`. Requests with an account cookie
continue through the backend profile check, including session refresh when
needed. Sign-in and Google OAuth use that same profile check. New accounts
complete onboarding, then return to an allowlisted destination. Signed-out
visitors opening a protected path return to that path after sign-in and any
required onboarding. Cookie presence at the routing layer is a redirect
optimization. The backend continues to authorize account and workspace reads.

The account form routes are `/sign-in`, `/sign-up`, `/forgot-password`,
`/reset-password`, and `/verify-email`. Existing account-form URLs redirect
to their new addresses. The isolated judge demo retains its bidder entrypoint.

## Local configuration

Create a development signing key inside `backend/.env` as
`AUTH_SIGNING_KEY` using a 32-byte random lowercase hex value. Configure the
frontend's exact origin in backend `CORS_ORIGINS`, for example
`["http://127.0.0.1:3000"]`. Use the same loopback hostname in the browser.
Start the normal backend and frontend after migrating to version 0008.
The signing key is server-only. Production should use a managed secret and
HTTPS deployment. Rotating the key invalidates existing access JWTs.
