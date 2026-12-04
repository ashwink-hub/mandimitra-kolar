# Gap analysis and trade-offs (hackathon build)

## What already worked (verified by running it)
33/33 original tests pass on Linux/Python 3.12 (the README's "pytest hangs" was a Windows/3.13 runtime issue, not a code bug).
Net-of-cost comparison, percentile forecast ranges, four-language replies, consent-gated bookings, signed webhooks,
erasure/retention, rate limiting and the live-farmer safety gate were all sound.

## Gaps found, and what was built
| Gap | Impact on the demo | Fix |
|---|---|---|
| Docker image sets `MM_ENV=prod`, so `/v1/advice` returned 503 and `/demo` could not give advice | A deployed link showed nothing | `MM_DEMO_MODE` + public `/demo/api/*` routes (`planner.advise(demo=True)`); live API remains gated |
| Contacts endpoint needed an API key typed into the page | Judges saw "Loading…" / 401 | Public `/demo/api/contacts` |
| Synthetic seeding refused in prod; free hosts wipe SQLite on restart | Empty DB after every restart | Auto-seed on startup in demo mode (refused if live mode is on) |
| Plain-text result, no cost breakdown or source badge | The core idea (take-home after costs) was invisible | New `/demo` page: range bar, per-option cost table, source badge, 4 languages, example chips, mic |
| Booking could only be shown via `/docs` | Consent rule not visible on stage | Stateless booking **simulation** that enforces the same rules and contacts nobody |
| No demo-specific limits | A public link could be hammered | Separate per-IP limit (`MM_DEMO_RATE_PER_MIN`) |
| No demo tests | Regressions undetected | `tests/test_demo.py` (12 cases incl. prod-gate, no-persistence, 4 languages) |

## Trade-offs (deliberate)
- **No LLM at runtime.** Parsing is rule-based and the maths is deterministic, so a demo costs zero model tokens, never
  hallucinates a price, and runs offline. Cost: it only understands a fixed grammar (crop, quantity, days, town); free-form speech
  will fail gracefully with a "please tell me..." prompt.
- **Synthetic prices by default.** Judges see a red "Synthetic demo prices" badge. Honest but not impressive; replace with a real
  Agmarknet CSV (`cli ingest`) or the data.gov.in key for a stronger demo.
- **Demo bypasses the live gate, not the safety model.** Demo routes never persist, never call partners and are labelled. The
  attestation gate for real farmers is untouched and tested.
- **SQLite, single instance, in-memory rate limiter.** Fine for a demo; migrate to PostgreSQL/Redis before multi-instance.
- **Browser speech recognition** works in Chrome/Edge only and needs internet; typing is the fallback. Tamil/Kannada accuracy is vendor-dependent.
- **Directory contacts** come from public listings and are shown with source links and "verify first" text; they are not partners.

## Still outside the code (cannot be faked)
Verified price data, field-calibrated costs, native-speaker language review, partner agreements, Twilio account/numbers, legal/privacy review, pilot.
