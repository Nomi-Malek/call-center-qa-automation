# Task 4 – Log Analysis and Bug Report

## Logs

```
10:02:31.010 API POST eventId=ev-7 status=202
10:02:31.020 QUEUE publish ev-7 attempt=1 timeout
10:02:31.320 QUEUE publish ev-7 attempt=2 success
10:02:31.390 CONSUMER ev-7 inserted row=501
10:02:31.402 CONSUMER ev-7 inserted row=502
10:02:32.040 API GET call=101 status=COMPLETED
```

## Identified issue

Event `ev-7` was persisted twice (rows `501` and `502`) although the client sent it once. This violates the contract requirement that an event is stored exactly once.

The defect is not visible through the API: `GET /api/v1/calls/101` returns `COMPLETED`. It is detectable only through logs or the database (Task 3, query 1).

## Facts vs. hypotheses

**Facts (proven by the logs):**
- The API received one request for `ev-7` and returned `202`.
- The first publish attempt to the queue timed out; the second attempt succeeded.
- The consumer inserted `ev-7` twice, 12 ms apart.
- The call status is `COMPLETED`.

**Not proven by the logs (requires verification):**
- Whether publish attempt 1 actually reached the broker despite the timeout.
- How many `ev-7` messages exist in the queue.
- Whether both inserts were performed by the same consumer instance.
- Whether `call_events` has a unique constraint on `(call_id, event_id)`.

## Possible causes

### 1. Timeout after a successful publish, combined with a non-idempotent consumer

Publish attempt 1 reached the broker, but the acknowledgment did not return before the publisher's timeout. The publisher retried, so the queue held two `ev-7` messages. The consumer processed both and inserted both, because it does not check whether the `event_id` already exists.

- **Supported by:** the timeout → retry → two inserts sequence.
- **Verification:** check broker metrics or logs for the number of `ev-7` messages published.

### 2. Concurrent processing without a database constraint

The two deliveries were processed concurrently by different consumer instances. Both checked for an existing event, found none, and inserted (a race condition). Without a `UNIQUE (call_id, event_id)` constraint, the database accepted the second insert.

- **Supported by:** the 12 ms gap between inserts, consistent with parallel processing.
- **Verification:** check consumer instance IDs in the logs and the table schema.

The two causes are not mutually exclusive. In both cases the required fix is the same: an idempotent consumer and a unique constraint at the database level.

## Reproduction and automated verification

The defect depends on a network timeout, so it is reproduced reliably with fault injection rather than by waiting for it to occur.

### Test 1 – End to end with injected latency

1. Run the API, broker, consumer and database in a test environment (for example, with Docker Compose).
2. Inject latency between the API and the broker (for example, with Toxiproxy) so that the first publish acknowledgment arrives after the publisher's timeout.
3. Create a call and send one valid `CALL_COMPLETED` event.
4. Wait for `COMPLETED` using the existing polling helper.
5. Run the duplicate-events query (Task 3, query 1) for this call repeatedly during a short observation window and assert that the count stays at exactly one (see Task 5).

This reproduces the exact scenario from the logs.

### Test 2 – Consumer idempotency (recommended for CI)

1. Publish the same event message directly to the queue twice.
2. Wait for the consumer to process both messages.
3. Assert that the number of rows in `call_events` for the `(call_id, event_id)` pair stays at exactly one during a short observation window (see Task 5).

This test does not depend on timing, so it is deterministic and suitable for every pull request. It verifies that the consumer tolerates duplicates regardless of their source.

## Bug report

**Title:** Duplicate call event persisted when queue publish is retried after timeout

**Severity:** High – silent data corruption that can affect reporting and billing and is not visible through the API.

**Component:** Event consumer / message queue

**Environment:** Regression test environment (API, message queue, consumer and database)

**Steps to Reproduce:**
1. Create a call (observed: call `101`).
2. Send `POST /api/v1/calls/101/events` with `{"eventId": "ev-7", "type": "CALL_COMPLETED", "durationSec": 65}`.
3. Cause the first queue publish attempt to time out so the publisher retries (observed during regression; reproducible by injecting latency between the API and the broker).
4. Query `call_events` for `call_id = 101` and `event_id = 'ev-7'`.

**Expected Result:** The event is stored exactly once (one row), as required by the API contract.

**Actual Result:** The event is stored twice (rows `501` and `502`). `GET /api/v1/calls/101` returns `COMPLETED`, so the defect is not visible through the API.

**Evidence:**
- Logs:
  ```
  10:02:31.020 QUEUE publish ev-7 attempt=1 timeout
  10:02:31.320 QUEUE publish ev-7 attempt=2 success
  10:02:31.390 CONSUMER ev-7 inserted row=501
  10:02:31.402 CONSUMER ev-7 inserted row=502
  ```
- SQL: the duplicate-events query returns `(call_id=101, event_id=ev-7, occurrences=2)`.

**Notes:** Facts – one API request, a publish retry after timeout, two inserts. To be verified – whether attempt 1 reached the broker, whether the inserts came from one or two consumer instances, and whether `call_events` has a unique constraint on `(call_id, event_id)`.
