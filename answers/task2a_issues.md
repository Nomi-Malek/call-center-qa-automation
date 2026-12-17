# Task 2a – Issues in the Existing Test

## The test under review

```python
def test_call_completed():
    requests.post(
        "http://localhost:8000/api/v1/calls",
        json={"externalId": "ext-1001", "customerId": "customer-10"}
    )
    time.sleep(3)
    response = requests.get("http://localhost:8000/api/v1/calls/call-123")
    assert response.status_code == 200
    assert response.json()["status"] == "COMPLETED"
```

The test is meant to verify that a call reaches `COMPLETED` status. Issues are listed by severity: the first two make the test invalid, the rest make it unreliable or hard to debug.

## Issues

### 1. The call-completion event is never sent

According to the API contract, the status changes to `COMPLETED` only after a `CALL_COMPLETED` event is posted to `/api/v1/calls/{id}/events`. The test skips this step entirely.

**Impact:** Against a correctly working system, the test always fails. If it passes, it does so for the wrong reason (for example, by reading a call that was completed earlier). This is a false positive: the test gives confidence without verifying the behavior.

**Fix:** Send a valid `CALL_COMPLETED` event for the created call and assert `202 Accepted`.

### 2. Hardcoded call ID (`call-123`)

The test reads `call-123` instead of the ID returned by the create request. `call-123` is only an example value in the contract.

**Impact:** The test may check a different call, or receive `404` if that ID does not exist.

**Fix:** Read `id` from the create response and use it in all subsequent requests.

### 3. The create response is not validated

The result of `requests.post(...)` is discarded, so neither the status code nor the response body is checked.

**Impact:** If creation fails (`400`, `409`, `500`), the test continues and fails later with a misleading message about the status. The failure points to the wrong step.

**Fix:** Assert `201 Created`, a non-empty `id`, and `status == "CREATED"` immediately after the request.

### 4. Hardcoded `externalId` (`ext-1001`)

The contract requires `externalId` to be unique.

**Impact:** The test passes only once, or only on a clean database. Every subsequent run receives `409 Conflict`. Tests are not isolated or repeatable.

**Fix:** Generate a unique `externalId` per test run (for example, with a UUID).

### 5. Fixed `time.sleep(3)` instead of polling

The status update is asynchronous and is guaranteed within 3 seconds.

**Impact:**
- **Slow:** the test always waits the full 3 seconds, even when the update completes in milliseconds.
- **Flaky:** an update that takes close to 3 seconds can fail the test because of minor timing variations.
- **Wrong reference point:** the 3-second window starts when the event is sent, not when the call is created.

**Fix:** Poll the status at short intervals, stop as soon as it becomes `COMPLETED`, and fail with a clear message if the 3-second deadline passes.

### 6. Hardcoded base URL (`http://localhost:8000`)

**Impact:** The test cannot run against other environments (CI, staging) without code changes, which contradicts the requirement to work against a configurable `BASE_URL`.

**Fix:** Read the base URL from configuration (a `BASE_URL` environment variable exposed through a pytest fixture).

### 7. No request timeout

`requests` does not apply a timeout by default.

**Impact:** If the server does not respond, the request hangs indefinitely and can block the entire CI pipeline without any error.

**Fix:** Pass an explicit `timeout` to every request.

### 8. No handling of unexpected responses

`response.json()["status"]` assumes the body is valid JSON and contains a `status` field.

**Impact:** An error page (for example, `500` with an HTML body) raises `JSONDecodeError`, and a missing field raises `KeyError`. Both hide the real cause of the failure.

**Fix:** Validate the status code before parsing the body, and include the status code and response body in assertion messages.

## Summary

| # | Issue | Category |
|---|-------|----------|
| 1 | Completion event is never sent | Incorrect test logic |
| 2 | Hardcoded call ID | Incorrect test logic |
| 3 | Create response not validated | Diagnosability |
| 4 | Hardcoded `externalId` | Repeatability |
| 5 | Fixed sleep instead of polling | Stability and speed |
| 6 | Hardcoded base URL | Portability |
| 7 | No request timeout | Stability |
| 8 | No handling of unexpected responses | Diagnosability |
