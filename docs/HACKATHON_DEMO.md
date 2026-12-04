# Kolar hackathon demo

## What the project demonstrates

- A farmer can ask in English or Tamil by typing or using supported browser speech recognition.
- The service parses crop, quantity, readiness date, and Kolar location, then compares selling choices after
  transport, market fee, storage, shrinkage, and waiting costs.
- The response shows a forecast range and confidence rather than a guaranteed price.
- Kolar market, storage, and buyer-directory cards have a source URL and an explicit verification warning.
- A booking request requires consent and is never a confirmed transport, storage, buyer, or loan outcome.

## Recording script

1. Start with `python -m mandimitra.cli seed-demo` and `python -m mandimitra.cli serve`.
2. Visit `/demo`. Show the yellow demo warning before entering data.
3. Choose Tamil and speak or paste: `என்னிடம் ௩௦ குவிண்டால் தக்காளி இருக்கு. ௩ நாளில் அறுவடை செய்யப் போறேன். நான் கோலாரில் இருக்கேன்.`
4. Explain the response: it is an estimate; the range accounts for uncertainty and all displayed demo prices are
   marked `synthetic_demo` until official prices have been loaded.
5. Show the contact cards. Read the "Directory listing only" status aloud; do not claim that a storage space or
   buyer is available.
6. In `/docs`, show `/v1/prices/refresh` and explain that it uses a free government API key only after access is
   approved. If the key is unavailable, show `price-status` and use the synthetic-data disclosure.
7. In `/docs`, show a booking request without `confirmed: true` returning a refusal. State that MandiMitra does
   not create bookings without an explicit yes and a real partner integration.

## Facts that must remain on the slide deck

- Pilot geography: Kolar, Karnataka only.
- Current directory contacts are public listings, not endorsements or verified partners.
- Default cost and spoilage values are approximate educational assumptions, not a field study.
- The government-price connector must be configured with the team’s own free key and tested before it is called
  "live". Download/import an official CSV if API access has not been granted.
- Twilio and WhatsApp demonstrations are limited to trial/verified test numbers until an account is upgraded.
- No personal farmer, loan, or confirmed booking data should be used in a hackathon video.

## Before sharing a public link

Keep `MM_LIVE_FARMER_MODE=false`, use a non-secret demo API key only if the site is public, and remove any
recorded phone numbers or real farmer information from the database. A free host with SQLite may erase local
data on restart, so it is acceptable only for a demonstration—not a pilot.

## Fastest ways to run (added in v1.3)
- Local (Windows/macOS/Linux, dev mode needs no flags): `pip install -r requirements.txt`, then `python -m mandimitra.cli serve` and open `http://127.0.0.1:8000/demo`. Synthetic prices seed automatically.
- Docker: `docker compose -f docker-compose.demo.yml up --build` (edit `.env.demo` keys first).
- Free host: deploy with `render.yaml`; set `MM_DEMO_MODE=true`. The demo re-seeds on every restart.
- Demo routes: `/demo`, `/demo/api/advice`, `/demo/api/contacts`, `/demo/api/simulate-booking` (public, rate-limited, stateless).
- See `docs/ANALYSIS.md` for gaps and trade-offs to mention to judges.
