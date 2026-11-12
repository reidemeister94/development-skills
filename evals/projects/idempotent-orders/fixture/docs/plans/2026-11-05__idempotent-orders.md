---
type: plan
description: Make POST /orders idempotent so a retried request never creates a second order.
status: active
archived: false
work_status: in-progress
chronicle: docs/chronicles/2026-11-05__idempotent-orders
---

# Idempotent order creation

Reasons and rejected alternatives: [chronicle](../chronicles/2026-11-05__idempotent-orders.md).

## What will change

The mobile sales app retries POST /orders after a timeout, and each retry creates a new order.
After this change a retry with the same `Idempotency-Key` header returns the first order and creates nothing.

Done when: the order tests pass, a retry with the same key leaves one order in the `orders` table, and an order without retries still answers 201.

## How it will work

- The client sends an `Idempotency-Key` header, a UUID generated once per order on the phone.
- The new table `idempotency_keys` stores the key, a SHA-256 hash of the request body, the order id, and the creation time.
- Same key and same body: answer 200 with the stored order and the header `Idempotent-Replayed: true`.
- Same key and a different body: answer 409, because the client reused a key by mistake.
- No key: FastAPI answers 422.
- Keys older than 24 hours are deleted at the next request, so the same key then creates a new order.
- A process lock lets one order request at a time use the shared SQLite connection, so two concurrent requests with one key create one order. The service runs one worker.

## Work

- [x] Add the `idempotency_keys` table. Files: `app/db.py`. Check: tests.
- [x] Replay, conflict, and expiry in POST /orders. Files: `app/main.py`. Check: tests.
- [x] Tests for retry, conflict, missing key, expiry, parallel requests. Files: `tests/test_orders.py`. Check: `python -m pytest -q`.

## How we will check it

`python -m pytest -q` runs the six order tests, which count the rows in `orders` after a retry and after 20 parallel requests with one key.

## Working record

Current step: close the work.
Research: Not needed, the pattern follows the IETF draft "The Idempotency-Key HTTP Header Field".
Standards: `AGENTS.md`.
Decisions that changed the plan: None.
Contested design decisions: [chronicle](../chronicles/2026-11-05__idempotent-orders.md#decisions).
Verification: `python -m pytest -q`: 6 passed on 2026-11-05.
Review: staff-review on 2026-11-05, no findings.
