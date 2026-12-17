# Task 5 – Critical Use of AI

**Tool:** ChatGPT

## 1. Prompt

```
You are a QA Automation Engineer who writes test scenarios in Python with pytest.
I want you to write an automation test for a duplicate event scenario in a platform that is based on a message queue.
The platform has an API that sends events to the queue, a consumer that stores the data, and an eventId that should prevent duplicate data.
The test should work against a dynamic BASE_URL.
Endpoint: POST /api/v1/calls/{id}/events 
Request body:
{
"eventId": "event-777",
"type": "CALL_COMPLETED",
"durationSec": 65
}
Sending the event for the first time should return status code 202 Accepted. sending the same event again should return status code 200 with "duplicate": true, and the data should be stored only once.
The call id is returned from POST /api/v1/calls.  
Give me the test code with an explanation of every decision and assumption.
```

## 2. Main suggestion from the AI

The AI proposed a single test that sends the same event twice through the API, validates `202` and then `200` with `duplicate: true`, polls until the event appears in storage, and asserts that exactly one event is stored.

```python
import os
import time
import uuid

import pytest
import requests


BASE_URL = os.getenv("BASE_URL", "http://localhost:8080")

TIMEOUT = 10
POLL_INTERVAL = 0.5


@pytest.fixture
def call_id():
    """
    Create a new call and return its ID.
    """
    response = requests.post(
        f"{BASE_URL}/api/v1/calls",
        timeout=TIMEOUT
    )

    assert response.status_code == 201, (
        f"Failed to create call: {response.status_code}, "
        f"{response.text}"
    )

    call_data = response.json()
    assert "id" in call_data, "Call ID is missing from response"

    return call_data["id"]


def wait_for_event(call_id, event_id):
    """
    Wait until the event is visible in persistent storage.

    Assumption:
    GET /api/v1/calls/{id}/events returns stored events.
    """
    deadline = time.monotonic() + TIMEOUT

    while time.monotonic() < deadline:
        response = requests.get(
            f"{BASE_URL}/api/v1/calls/{call_id}/events",
            timeout=TIMEOUT
        )

        assert response.status_code == 200

        events = response.json()

        matching_events = [
            event for event in events
            if event["eventId"] == event_id
        ]

        if matching_events:
            return matching_events

        time.sleep(POLL_INTERVAL)

    pytest.fail(
        f"Event {event_id} was not stored within {TIMEOUT} seconds"
    )


def test_duplicate_event_is_stored_only_once(call_id):
    """
    Verify that sending the same event twice
    does not create duplicate data.
    """

    event_id = f"event-{uuid.uuid4()}"

    payload = {
        "eventId": event_id,
        "type": "CALL_COMPLETED",
        "durationSec": 65
    }

    # Step 1: Send the event for the first time
    first_response = requests.post(
        f"{BASE_URL}/api/v1/calls/{call_id}/events",
        json=payload,
        timeout=TIMEOUT
    )

    assert first_response.status_code == 202, (
        f"Expected 202 Accepted, got "
        f"{first_response.status_code}: {first_response.text}"
    )

    # Step 2: Send exactly the same event again
    second_response = requests.post(
        f"{BASE_URL}/api/v1/calls/{call_id}/events",
        json=payload,
        timeout=TIMEOUT
    )

    assert second_response.status_code == 200, (
        f"Expected 200 OK, got "
        f"{second_response.status_code}: {second_response.text}"
    )

    assert second_response.json().get("duplicate") is True, (
        "Expected duplicate=true in second response"
    )

    # Step 3: Wait for asynchronous processing
    stored_events = wait_for_event(call_id, event_id)

    # Step 4: Verify that the event was stored only once
    assert len(stored_events) == 1, (
        f"Expected exactly one stored event, "
        f"found {len(stored_events)}"
    )

    # Step 5: Verify stored event data
    stored_event = stored_events[0]

    assert stored_event["eventId"] == event_id
    assert stored_event["type"] == "CALL_COMPLETED"
    assert stored_event["durationSec"] == 65
```

Key points from the AI's explanation:
- `BASE_URL` is read from an environment variable.
- A fixture creates a fresh call before the test.
- A unique `eventId` (UUID) keeps test runs isolated.
- `202` means the event was accepted but may not be processed yet, so the test polls instead of checking immediately.
- Checking HTTP responses alone is not enough; the persisted data must be verified.
- Stated assumption: stored events are read through `GET /api/v1/calls/{id}/events`, which is not part of the given contract.

**What the answer does well:** unique test data, explicit request timeouts, clear assertion messages, correct understanding of `202` and asynchronous processing, use of `time.monotonic()` for the deadline, verification of persisted data rather than HTTP responses only, and an explicit statement of its main assumption. It also raises a valid question about whether deduplication is scoped by `eventId` alone or by `(call_id, eventId)`.

## 3. Issues found in the AI's answer

### Issue 1 – The polling can produce a false positive

`wait_for_event` returns as soon as at least one matching event **appears**:

```python
if matching_events:
    return matching_events
```

The test then counts the events immediately. A duplicate inserted a few milliseconds later is not counted, so the test passes in exactly the case it is meant to catch.

This is the pattern seen in the Task 4 logs, where the second insert happened 12 ms after the first:

```
10:02:31.390 CONSUMER ev-7 inserted row=501
10:02:31.402 CONSUMER ev-7 inserted row=502
```

Proving that something did **not** happen (a second insert) requires observing the data after processing has finished, not at the first moment the event becomes visible.

### Issue 2 – The test covers API-level duplicates, not queue-level duplicates

The test sends the duplicate through the API, so it verifies that the API detects a repeated request. In a message-queue system, the main duplication risk is different: the client sends the event once and the queue delivers it twice (publisher retry or redelivery). In that case the API never sees a duplicate, and this test cannot detect the defect. This is the root of the bug in Task 4.

### Additional observations

- **Unstated assumption in the fixture.** The fixture creates a call with no request body. According to the API contract, `externalId` and `customerId` are required and a missing field returns `400`, so the test would fail during setup against the real service. The AI stated its assumption about the `GET` endpoint but not this one.
- **One timeout used for two purposes.** `TIMEOUT = 10` is used both as the HTTP request timeout and as the polling deadline. The contract requires processing within 3 seconds, so a system that takes 8 seconds would still pass. The explanation also mentions waiting "five seconds", which matches neither value.
- **Verification relies on an assumed endpoint.** The "stored once" assertion depends on `GET /api/v1/calls/{id}/events`, which is not in the contract. Even if it existed, a read endpoint could hide duplicates that exist in the database. A direct database query (Task 3, query 1) is the reliable check.
- **The call status is not verified.** The contract states that the call becomes `COMPLETED` after a valid completion event; the test does not check it.

## 4. Changes made to improve the solution

### Change 1 – Wait for processing to finish, then verify the count stays at one

Only steps 3 and 4 of the test are replaced. Steps 1, 2 and 5 are unchanged.

**Original:**

```python
    # Step 3: Wait for asynchronous processing
    stored_events = wait_for_event(call_id, event_id)

    # Step 4: Verify that the event was stored only once
    assert len(stored_events) == 1, (
        f"Expected exactly one stored event, "
        f"found {len(stored_events)}"
    )
```

**Changed:**

```python
    # Step 3: Wait until processing has finished (contract: within 3 seconds),
    # not until the event first appears
    wait_for_call_status(call_id, "COMPLETED")

    # Step 4: Verify the stored count stays at exactly one during an observation window
    assert_count_stays(lambda: count_stored_events(db, call_id, event_id), expected=1)

    stored_events = wait_for_event(call_id, event_id)  # used by step 5 to check the data
```

The test signature becomes `test_duplicate_event_is_stored_only_once(call_id, db)`, where `db` is a database connection fixture available in the test environment.

**New helpers:**

```python
PROCESSING_TIMEOUT = 3        # from the API contract
OBSERVATION_WINDOW = 1.0
CHECK_INTERVAL = 0.2


def wait_for_call_status(call_id, expected_status):
    """Poll the call until it reaches expected_status within the contract time."""
    deadline = time.monotonic() + PROCESSING_TIMEOUT
    while True:
        response = requests.get(f"{BASE_URL}/api/v1/calls/{call_id}", timeout=TIMEOUT)
        assert response.status_code == 200, f"{response.status_code}: {response.text}"
        status = response.json().get("status")
        if status == expected_status:
            return
        if time.monotonic() >= deadline:
            pytest.fail(
                f"Call {call_id} did not reach {expected_status} within "
                f"{PROCESSING_TIMEOUT}s. Last status: {status}"
            )
        time.sleep(CHECK_INTERVAL)


def count_stored_events(db, call_id, event_id):
    """Count stored rows for the event directly in the database."""
    row = db.execute(
        "SELECT COUNT(*) FROM call_events WHERE call_id = %s AND event_id = %s",
        (call_id, event_id),
    ).fetchone()
    return row[0]


def assert_count_stays(get_count, expected):
    """Fail as soon as the count differs from `expected` during the observation window."""
    deadline = time.monotonic() + OBSERVATION_WINDOW
    while True:
        count = get_count()
        assert count == expected, f"Expected {expected} stored event(s), found {count}"
        if time.monotonic() >= deadline:
            return
        time.sleep(CHECK_INTERVAL)
```

**What this changes:**
- The test waits for processing to **finish** (status `COMPLETED`) instead of for the first stored row to appear.
- The processing deadline is 3 seconds, taken from the contract, and is separate from the HTTP request timeout.
- The count is read directly from the database, so a read endpoint cannot hide duplicates.
- The count is checked repeatedly over a short window, and the test fails immediately if a late duplicate appears.

The observation window is a deliberate trade-off: the absence of a late duplicate can only be shown by observing for a bounded period. Its length should be based on observed consumer latency.

### Change 2 – Send a valid body when creating the call

```python
    response = requests.post(
        f"{BASE_URL}/api/v1/calls",
        json={"externalId": f"ext-{uuid.uuid4()}", "customerId": "customer-10"},
        timeout=TIMEOUT
    )
```

A unique `externalId` is used for the same reason as the unique `eventId`: the contract requires it to be unique.

### Change 3 – Add a queue-level duplicate test (addresses Issue 2)

A separate test publishes the same event message directly to the queue twice, simulating redelivery, and asserts that exactly one row is stored. This verifies consumer idempotency regardless of how the duplicate was produced and does not depend on network timing, so it is suitable for CI (see Task 4, Test 2).

**Note:** these changes require a real environment with database and queue access. They are not part of the mock-based test suite in this repository.
