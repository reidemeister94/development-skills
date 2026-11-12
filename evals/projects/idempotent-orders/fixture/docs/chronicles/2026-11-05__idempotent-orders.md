---
type: decision
description: Why POST /orders uses a client Idempotency-Key with a 24 hour lifetime.
status: active
archived: false
work_status: in-progress
plan: docs/plans/2026-11-05__idempotent-orders
---

# Idempotent order creation

## The request

The sales team reported duplicate furniture orders: "il cliente ha ordinato una volta e in produzione sono arrivati due ordini".

## Why this work matters

The logs of October 2026 show 37 duplicate orders. Each one followed a request that timed out on the phone after 10 seconds while the server had already saved the order, so the app sent it again.
A duplicate order of oak chairs reaches production planning and has to be cancelled by hand.

## Decisions

The client generates the key, because only the client knows that two requests are the same order. A server token would need an extra call before each order.

A unique constraint on customer, product, and minute was rejected: a customer can order the same chair twice in one minute on purpose.

The body hash catches a key reused for a different order. That is a client bug, so the API answers 409 and saves nothing.

Keys live 24 hours. The app retries for at most 2 minutes, and a short life keeps the table small.

A process lock serializes order requests. FastAPI runs each request in its own thread, and all threads share one SQLite connection, which holds one transaction at a time. Without the lock two requests that arrive together can both miss the lookup. The lock holds only inside one process, which is enough because the service runs one worker; more workers would need one connection per request on a database file.
