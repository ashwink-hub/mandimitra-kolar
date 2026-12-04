# MandiMitra backend

Voice-first advice for small farmers: take-home price per mandi after costs, a sell / hold / move
suggestion with a range and plain-words confidence, and bookings (shared truck, storage, buyer
call-back, loan lead) that happen only after an explicit yes.

## Run
    pip install -r requirements.txt
    python -m mandimitra.cli ingest agmarknet.csv     # real data (Arrival_Date, Market, Commodity, Modal_Price)
    python -m mandimitra.cli seed-demo                # SYNTHETIC data, demos only
    python -m mandimitra.cli serve
    pytest
Docker: `docker build -t mandimitra . && docker run -p 8000:8000 -v mm:/data --env-file .env mandimitra`
Copy `.env.example` to `.env`. In `MM_ENV=prod` the server refuses to start without `MM_API_KEY` and `MM_SALT`.
Production deployments start with live farmer advice disabled. It can only be enabled after the explicit
operator attestations in `docs/READINESS.md` have been completed.

## Endpoints
- `POST /v1/advice`, `/v1/bookings`, `/v1/outcomes`, `GET /v1/metrics` (header `X-API-Key`)
- `POST /missed-call?phone=` rings the farmer back (Twilio)
- Twilio webhooks (signature checked): `/ivr/incoming`, `/ivr/language`, `/ivr/handle`, `/ivr/confirm`, `/whatsapp/webhook`

## Added in v1.2
Tamil, Kannada, Hindi, and English replies and IVR menus; Tamil-script parsing and `ta-IN` speech settings;
signed partner webhooks (`MM_PARTNER_URL_*`, retried by `retry-partners`);
generic speech-to-text adapter (`MM_STT_URL`); `/dashboard` for FPO staff (password = API key);
rate limiting; input validation; idempotent bookings; erasure (`DELETE /v1/farmers`) and
`purge` for retention; WAL SQLite with indexes; non-root Docker image with healthcheck,
docker-compose and GitHub Actions CI. Synthetic price seeding is refused in production; imports reject
unsupported crops and invalid prices. `MM_FORWARDED_ALLOW_IPS` controls which proxies may supply client IPs.

## README completion matrix

| README requirement | Technical delivery | What must still be done outside this repository |
|---|---|---|
| Verified mandi/storage data and real prices | Strict CSV importer; production seed guard; release flag defaults to `unverified` | Replace sample files, validate ownership/freshness, ingest a verified Agmarknet/data.gov.in export, then set `MM_DATA_STATUS=verified`. |
| Calibrated costs and spoilage | Every tuning value remains centrally defined and release-gated | Conduct weighed transport/storage field study; update values with evidence; set `MM_MODEL_CALIBRATED=true`. |
| Language review | Tamil support added end-to-end; all four language paths tested structurally | Native reviewers must approve English, Hindi, Kannada, and Tamil text/voice prompts; then set `MM_TRANSLATIONS_REVIEWED=true`. |
| Partner webhooks | Signed, retryable, phone-free adapter and contract supplied | Each FPO/transporter/warehouse/lender must confirm endpoint, signature verification, schema, retries, and a human contact process. |
| Speech-to-text | Configured generic secure adapter, including `ta-IN` | Contract a speech provider, configure `MM_STT_URL`/`MM_STT_KEY`, and test recorded Tamil/English calls. |
| Twilio | Callback, signed IVR/WhatsApp webhooks, Tamil menu and voice settings | Provide Twilio credentials/number and publicly reachable HTTPS URL; validate live calls, signatures, Tamil recognition and consent. |
| Multi-server database | SQLite/WAL retained for a single-server pilot | Migrate to PostgreSQL and run concurrency/backup-restore testing before more than one API instance. |
| Proxy rate limiting | Docker now passes an allow-list to Uvicorn | Set `MM_FORWARDED_ALLOW_IPS` to the real proxy addresses; never trust arbitrary client forwarding headers. |
| Privacy, consent, pilot | Erasure/retention/consent implementation and review checklist supplied | Obtain jurisdiction-specific legal review, approve wording, conduct a monitored pilot, and evaluate `/v1/metrics`. |

See `docs/READINESS.md` for the release procedure, `docs/PARTNER_WEBHOOK_CONTRACT.md` for integration
requirements, and `docs/PRIVACY_REVIEW.md` for the legal-review handoff. This is a production candidate,
not a claim of production readiness, until those external validations are complete.

## Validation results

- Passed: `python -m compileall -q mandimitra` and a direct Tamil parse/detection check for crop, quantity,
  readiness, and Kolar location.
- Passed: production configuration rejects an attempt to enable live farmer mode without the three required
  release attestations.
- Not completed locally: the full `pytest -q` suite starts but hangs in FastAPI `TestClient` on the supplied
  Windows/Python 3.13 runtime; a one-route FastAPI `TestClient` reproduces the same hang. The repository CI
  already targets Python 3.12, and the suite must be run there (or in the Docker image) before release.

## v1.2 fixes
- The live-mode gate now blocks advice and bookings on every channel (API, WhatsApp, phone) in `MM_ENV=prod`.
- "no thanks" can no longer book a truck: yes/no detection is whole-word, and Tamil yes (ஆம்) works on WhatsApp.
- Town names match whole words only ("Malurpet" is not Malur). Native-script names exist for Kolar only; add others in `nlu.LOCATIONS`.
- Dependencies upgraded to versions with no known vulnerabilities (pip-audit clean on release day); CI now runs pip-audit.
- `python -m mandimitra.cli backup FILE` writes a consistent database copy. Store it encrypted and test a restore.

## Hackathon demo: Kolar pilot (v1.3: public demo mode, see `docs/ANALYSIS.md`)

This package adds a free, judge-facing demo for **Kolar, Karnataka**. It is deliberately separate from the
live-farmer release gate: it helps demonstrate the product without falsely claiming that directory records,
price data, or partner operations are verified.

### Five-minute demo

1. Install dependencies, run `python -m mandimitra.cli seed-demo`, then run `python -m mandimitra.cli serve`.
2. Open `http://127.0.0.1:8000/demo`.
3. Choose Tamil or English, then type or speak a crop request. Example: `tomato 30 quintals 3 days Kolar`.
4. Show the explanation, price-source badge, conservative forecast range, and the explicit no-booking warning.
5. Scroll to the Kolar market, storage, and buyer-directory cards. Every card links to a public source and says
   that it must be verified by phone before it is relied upon.

### Free official-price refresh

The official data.gov.in catalogue identifies its daily mandi-price resource but requires API access for
automated use. Register for free access, set `MM_DATA_GOV_API_KEY`, and first test the protected endpoint:

```text
POST /v1/prices/refresh?crop=tomato
```

Only when that returns usable Kolar data should you set `MM_LIVE_PRICE_REFRESH=true`. Each advice request will
then attempt to refresh that crop before calculating. A failed refresh leaves previously stored rows unchanged
and the response includes a warning; it never fabricates a current price. See `docs/HACKATHON_DEMO.md` for the
full recording script and limitations.
