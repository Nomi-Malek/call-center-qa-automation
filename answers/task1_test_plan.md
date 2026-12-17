# Task 1 – Test Planning

## Test scenarios

| # | Scenario | What is tested | Expected result | Priority |
|---|----------|----------------|-----------------|----------|
| 1 | **Call completion – happy path (E2E)** | Create a call, send a valid `CALL_COMPLETED` event, poll the call status | `POST /calls` → `201` with `id` and `status: CREATED`; `POST /calls/{id}/events` → `202`; `GET /calls/{id}` returns `status: COMPLETED` within 3 seconds | High |
| 2 | **Duplicate event – idempotency** | Send the same `eventId` twice for the same call | First request → `202`; second request → `200` with `{"duplicate": true}`; the event is stored exactly once and the call status is not affected | High |
| 3 | **Duplicate call creation** | Create two calls with the same `externalId` | First request → `201`; second request → `409`; no second call is created | High |
| 4 | **Invalid event duration** | Send `CALL_COMPLETED` with `durationSec` = `0` and with a negative value | `400` for each request; the call status remains `CREATED` | Medium |
| 5 | **Non-existent call** | `GET /calls/{id}` with an ID that does not exist | `404` | Low |

## First 3 tests for CI

Scenarios **1, 2 and 3** run first on every pull request:

- **Scenario 1** covers the core business flow end to end, including the asynchronous status update. If it fails, the system does not do its main job.
- **Scenarios 2 and 3** protect data integrity. Duplicate calls or events corrupt reporting and billing and are hard to fix after the fact. In a queue-based system, retries make duplicates a realistic risk rather than an edge case.
- All three are fast, deterministic and independent of each other, which makes them reliable PR gates.

Scenarios 4 and 5 validate input handling and error responses. They are important, but a failure there is less likely to corrupt data, so they run in the full regression suite.
