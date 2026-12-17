import pytest

from api_client import assert_status, parse_json, unique_id

CUSTOMER_ID = "customer-10"
VALID_DURATION_SEC = 65


@pytest.fixture
def created_call(api):
    """Create a new call with a unique externalId and return the response body."""
    response = api.create_call(unique_id("ext"), CUSTOMER_ID)
    assert_status(response, 201)
    return parse_json(response)


# ---------- Positive flow ----------

def test_call_is_completed_after_completion_event(api):
    # 1. Create a call and validate the response
    response = api.create_call(unique_id("ext"), CUSTOMER_ID)
    assert_status(response, 201)
    call = parse_json(response)
    call_id = call.get("id")
    assert call_id, f"Create response has no id: {call}"
    assert call.get("status") == "CREATED", f"Unexpected initial status: {call}"

    # 2. Send a completion event for the ID returned by the server
    response = api.send_event(call_id, unique_id("event"), VALID_DURATION_SEC)
    assert_status(response, 202)

    # 3. Wait for the asynchronous status update (contract: within 3 seconds)
    completed_call = api.wait_for_status(call_id, "COMPLETED")
    assert completed_call.get("id") == call_id


# ---------- Negative tests ----------

def test_duplicate_external_id_returns_409(api):
    external_id = unique_id("ext")
    assert_status(api.create_call(external_id, CUSTOMER_ID), 201)

    response = api.create_call(external_id, CUSTOMER_ID)

    assert_status(response, 409)


@pytest.mark.parametrize("duration_sec", [0, -5], ids=["zero", "negative"])
def test_invalid_duration_returns_400_and_status_is_unchanged(api, created_call, duration_sec):
    call_id = created_call["id"]

    response = api.send_event(call_id, unique_id("event"), duration_sec)

    assert_status(response, 400)
    response = api.get_call(call_id)
    assert_status(response, 200)
    assert parse_json(response).get("status") == "CREATED"


def test_unknown_call_returns_404(api):
    response = api.get_call(unique_id("call-missing"))

    assert_status(response, 404)


def test_duplicate_event_is_idempotent(api, created_call):
    call_id = created_call["id"]
    event_id = unique_id("event")

    first = api.send_event(call_id, event_id, VALID_DURATION_SEC)
    assert_status(first, 202)

    second = api.send_event(call_id, event_id, VALID_DURATION_SEC)
    assert_status(second, 200)
    assert parse_json(second).get("duplicate") is True

    # The duplicate must not break processing of the original event.
    api.wait_for_status(call_id, "COMPLETED")
    # Note: "stored exactly once" cannot be verified through this API.
    # It requires a database check (see Task 3, query 1) against a real service.
