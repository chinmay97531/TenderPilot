# Phase 12 synthetic judge demo

This is a dedicated HTTPS walkthrough for a fictional pump-kit tender, not a way to publish the development catalog. A TLS gateway checks judge credentials; the existing account sign-in independently protects the bidder's eligibility, preparation, searches, and report. Do not enter real tender, business, or personal data. All provider work is local and deterministic.

## Start a local walkthrough

From the repository root, keep the same shell and credentials for the life of this stack. The gateway defaults to loopback port `8443`. Only the gateway publishes a port. Use the separate Compose file by itself.

```sh
export DEMO_HOST=localhost:8443
export DEMO_GATEWAY_TOKEN="$(openssl rand -hex 32)"
export DEMO_API_TOKEN="$(openssl rand -hex 32)"
export DEMO_AUTH_SIGNING_KEY="$(openssl rand -hex 32)"
export DEMO_POSTGRES_PASSWORD="$(openssl rand -hex 24)"
export DEMO_BIDDER_PASSWORD="$(openssl rand -hex 16)"
export DEMO_SECOND_PASSWORD="$(openssl rand -hex 16)"

mkdir -p local-data/judge-demo-gateway
chmod 0755 local-data/judge-demo-gateway
(
  umask 077
  openssl req -x509 -newkey rsa:2048 -nodes -days 7 \
    -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost' \
    -keyout local-data/judge-demo-gateway/tls.key \
    -out local-data/judge-demo-gateway/tls.crt
)
htpasswd -cB local-data/judge-demo-gateway/htpasswd judge
chmod 0644 local-data/judge-demo-gateway/htpasswd

demo() { docker compose -f docker-compose.demo.yml "$@"; }
demo build demo-backend demo-web
demo up -d --wait demo-postgres demo-valkey
demo run --rm --no-deps demo-backend alembic upgrade head
demo run --rm --no-deps -e DEMO_BIDDER_PASSWORD -e DEMO_SECOND_PASSWORD \
  demo-backend python -m app.demo.seed seed
demo up -d demo-backend demo-web demo-gateway
# Optional while the demo is online: continuous alerts using one worker and one Beat.
demo --profile jobs up -d demo-worker demo-scheduler
```

The `htpasswd` prompt sets the gateway password for `judge`; it is not the bidder password. Open `https://localhost:8443/development`. Trust the local test certificate in the browser you are using, or verify with `curl --cacert local-data/judge-demo-gateway/tls.crt -u judge https://localhost:8443/development`. The curl command prompts for the gateway password. The synthetic bidder accounts are `bidder@synthetic.example` (`DEMO_BIDDER_PASSWORD`) and `bidder-two@synthetic.example` (`DEMO_SECOND_PASSWORD`). Use separate browser sessions for the isolation check. Credentials are runtime-only; never put them in a public frontend variable or a recording.

The seed command is repeatable and does not rotate passwords or overwrite prior judge progress. Use a fresh project name (`docker compose -p <new-project> -f docker-compose.demo.yml …`) and a free port for a clean run; keep port, `DEMO_HOST`, and certificate aligned. `demo stop` pauses the stack without deleting state.

## Walk through the scenario

1. Browse the synthetic tender and open **Search synthetic evidence**. Try a hybrid search for `earnest money deposit`. Follow a page citation and open the original two-page fixture PDF. Its embeddings were built by the normal index pipeline using the deterministic mock provider.
2. Sign in as the bidder and open **Personal eligibility**. Run the current assessment. The GST criterion is satisfied and the EMD finding is exempted by the separately cited Udyam provision. The profile does not have enough budget to satisfy the deposit by itself. Open the **Tender assistant**, ask where the deposit is stated, and follow its citation. The answer is labeled offline demonstration output.
3. Open **Bid preparation**. Inspect the preloaded checklist and waived deposit, record synthetic progress, and open the printable or downloadable preparation report. The saved tender and saved-search match are visible in the account workspace and notifications.
4. An operator runs the following once to add the reviewed synthetic corrigendum. There is no browser endpoint for this command. Repeat runs do not add another corrigendum or repeatedly move the deadline.

   ```sh
   demo run --rm --no-deps demo-backend python -m app.demo.seed advance
   ```

5. Reload **Bid preparation**. The unchanged owner workspace should be stale; view the new deadline and corrigendum. Run eligibility again, then reconcile the checklist. The new signed reusable-packaging declaration requires manual verification; it is not automatically satisfied. Inspect reconciliation history and download the new report. The in-app notifications can show the deadline and corrigendum changes.
6. Sign in with the second bidder in a fresh browser session. Its dashboard should not show the first account's saves, search, or notifications; it must not be able to read the first account's conversation or report. Create a fictional profile in **Business profile**, including `Water pump kits` or `Delhi` in tender preferences. Return to the dashboard to see its own recommendation.

## Boundaries

- The gateway authenticates the judge over HTTPS and overwrites the forwarded host/protocol and identity headers. It strips browser `Authorization` before forwarding. The frontend accepts only the configured authority and the gateway's separate private identity token. Its server-to-server demo bearer is not sent by or exposed to the browser.
- The backend uses production `Secure`, `HttpOnly`, `SameSite=Lax` account cookies. It mounts an explicit allowlist at `/api/v1/demo` and rejects foreign tender IDs or a mixed database. Owner-specific workflows reuse the ordinary session and ownership checks. The review identity is disabled for web sign-in.
- No live sources, external models, operator metrics, ingestion, review mutations, public API, account provisioning, recovery, or self-service settings are exposed by the gateway. The existing loopback `/development` mode in the ordinary stack is unchanged.
- The application and database services run on internal networks, without published ports or provider egress. The separate public-facing gateway does not share the database or backend network. Keep the synthetic stack and credentials separate from every other environment.
- For an authorized hosted rehearsal, supply a certificate chain valid for the exact hostname, set `DEMO_HOST` to the canonical HTTPS authority without a default port, and explicitly configure the gateway bind address and port. Do not expose the HTTP upstream or reuse a real account database.

## Verification note

Phase 13 verified the official `nginx:1.28.3-alpine` gateway from a clean
source snapshot. The rehearsal covered trusted loopback HTTPS, Basic Auth,
both synthetic bidder sign-ins, saved-tender isolation, seed/advance, and
worker and Beat startup. Use the official Compose file above. The earlier
Python gateway stand-in was Phase 12 verification scaffolding in ignored
local storage. [Release verification](competition/release-verification.md)

