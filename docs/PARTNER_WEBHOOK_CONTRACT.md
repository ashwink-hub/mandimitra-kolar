# Partner webhook contract

MandiMitra sends a JSON `POST` to the configured `MM_PARTNER_URL_<KIND>` after a request is eligible for
dispatch. Eligible truck requests are pooled and sent only once the configured minimum load is confirmed.
`kind` is one of `truck`, `storage`, `buyer_callback`, or `loan_lead`.

## Request

Headers:

```text
Content-Type: application/json
X-MM-Signature: <lowercase hex HMAC-SHA256 of the exact raw request body>
```

The HMAC key is `MM_PARTNER_SECRET`. Receivers must compare it in constant time and reject invalid or missing
signatures. The JSON payload has `booking_id`, `kind`, `crop`, `quintals`, `mandi`, `target_date`, and
`farmer_ref`. It intentionally never carries a phone number or a loan decision.

## Response, retries, and handoff

Reply with any `2xx` only after durable acceptance. Network errors and non-`2xx` responses are marked failed
and retried by `retry-partners`. The current worker retries all failed requests on its schedule; partners must
deduplicate by `booking_id`. A `2xx` response confirms only receipt by the partner—not transport, storage,
credit, or buyer booking. Partners must return final availability to the human/Kisan Mitra workflow using an
agreed secure channel.

Before enablement, agree the endpoint allow-list, shared-secret rotation, payload/schema version, retry window,
support contact, data-processing terms, and test credentials. Perform a sandbox acceptance test for every kind.
