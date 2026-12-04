# Release readiness

## Safety model

MandiMitra has no verified live-market data, field calibration, partner agreement, speech vendor test, or
legal approval in this source package. Consequently `MM_LIVE_FARMER_MODE=false` is the default and the
production advice endpoint returns `503` until all three release attestations are explicitly set.

Do not set an attestation merely to make the endpoint available. Store the cited evidence and approver in
your release record.

## Required release record

1. **Data owner:** Replace the sample `mandis.csv` and `storage.csv`. Record source URL or contract, owner,
   retrieval date, coverage, freshness SLA, and a reviewer. Load price history with `python -m mandimitra.cli ingest FILE.csv`.
2. **Field-study owner:** Measure actual transport, mandi fees, storage, and crop losses. Update `config.py`
   and `spoilage.py`, record the study and approver, then set `MM_MODEL_CALIBRATED=true`.
3. **Language owner:** Have native speakers review each displayed and spoken English, Hindi, Kannada, and Tamil
   sentence, including the IVR menu. Record the reviewers, call samples, and fixes; then set `MM_TRANSLATIONS_REVIEWED=true`.
4. **Integration owner:** Complete the signed webhook acceptance tests described in `PARTNER_WEBHOOK_CONTRACT.md`.
   Configure a real STT service and perform Tamil and English transcription tests. Complete Twilio callback,
   signature, IVR, WhatsApp, and failure-path tests from real handsets.
5. **Privacy owner:** Obtain legal approval for policy, consent copy, retention duration, data processor terms,
   escalation procedure, and local regulatory obligations; see `PRIVACY_REVIEW.md`.
6. **Operations owner:** Keep one API instance with SQLite. Test a backup restore, configure HTTPS/reverse proxy
   and its exact `MM_FORWARDED_ALLOW_IPS`, alert on health failures, and monitor `/v1/metrics` throughout a pilot.
   Migrate to PostgreSQL before running multiple API instances.

Only after steps 1–3 are evidence-backed should the release owner set:

```env
MM_DATA_STATUS=verified
MM_MODEL_CALIBRATED=true
MM_TRANSLATIONS_REVIEWED=true
MM_LIVE_FARMER_MODE=true
```

## Deployment prerequisites

- Set high-entropy `MM_API_KEY`, `MM_SALT`, and `MM_PARTNER_SECRET` through a secret manager, never source control.
- Use a public HTTPS `MM_PUBLIC_URL`; Twilio webhook URLs must resolve to it.
- Configure a restrictive `MM_FORWARDED_ALLOW_IPS` list for the actual reverse proxy only.
- Give the persistent `/data` volume backup and restore ownership. A Docker volume is not itself a backup plan.
- Run `pytest -q` and a vulnerability scan in CI for every release.

## Enforcement note

The live-mode gate is enforced inside the advice planner and the booking function, so the API, WhatsApp
and phone (IVR) channels are all blocked in `MM_ENV=prod` until the attestations are set. Take a
backup with `python -m mandimitra.cli backup FILE` and test a restore before pilot.
