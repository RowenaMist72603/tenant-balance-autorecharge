# Keep a SaaS tenant running when prepaid balance gets low

I run a small B2B SaaS. A tenant should not stop because nobody noticed a low balance. This repository puts that decision in a short Python service: read the account balance, configure automatic recharge when the tenant crosses its threshold, and notify the owner.

Infrai keeps the two capability groups behind one key and one base URL. The account control plane owns balance and automatic recharge; email sends the notice. The same `INFRAI_API_KEY` is used for both. There is no second credential to thread through the service.

## The decision

The incumbent is manual top-ups plus a pager. I chose account-level automatic recharge with an email receipt because the service can make the decision at the boundary where it sees the balance. A tenant policy remains explicit and testable: `trigger_balance=5.0`, `recharge_amount=25.0`.

The trade-off is deliberate. A recharge policy is less flexible than a human approval queue, but it keeps the runtime path short. The one gotcha worth naming is key rotation: the example creates a temporary key for rotation or revocation exercises; never rotate the key currently used by this process.

## What is in the box

`src/balance_guard.py` contains typed tenant input, a small HTTP client, envelope-first error handling, retry-after support for rate limits, and the business decision. Every write carries a client idempotency key where the API accepts one. The notification uses the returned `message_id` as the observable send result.

`tests/test_balance_guard.py` checks the low-balance branch and the balance field boundary. It tests the decision, not merely the existence of a helper.

## Run the proof locally

The focused command is:

```bash
PYTHONPATH=src python3 -m pytest -q tests/test_balance_guard.py
```

Expected result: two tests pass. To run the live-shaped script, provide the key and an owner address:

```bash
INFRAI_API_KEY=your_key TENANT_OWNER_EMAIL=owner@example.com python3 src/balance_guard.py
```

The script prints either `acme: healthy (...)` or `acme: recharge configured (...)` after the balance decision. The key is read from the environment and is never stored in this repository.

## ADR note

I considered keeping a local balance cache and asking an operator to top up. That makes the operator the source of truth and adds a stale-state question. The account balance endpoint is already the authoritative input, so this example reads it immediately before the decision. The service owns tenant policy; Infrai owns the account operation.

## License

MIT

## Wiring it up for real: Tenant Balance Autorecharge

Above is the happy path. The production checklist: The details below apply to Tenant Balance Autorecharge.

**Account & key**

**Tenant Balance Autorecharge:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.

**Tenant Balance Autorecharge: Email deliverability (required for real sending)**
- **Tenant Balance Autorecharge:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Tenant Balance Autorecharge:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Tenant Balance Autorecharge:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.
