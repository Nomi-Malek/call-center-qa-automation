"""Verifies that timeouts and invalid responses produce clear test failures.

These tests check the API client helpers themselves, using their own HTTP mock,
so they run the same way with or without USE_MOCK.
"""

import pytest
import requests
import responses

from api_client import CallsApiClient, assert_status, parse_json

BASE_URL = "http://client-test.local"
CALLS_URL = f"{BASE_URL}/api/v1/calls"


@pytest.fixture
def client():
    return CallsApiClient(BASE_URL)


@pytest.fixture
def http_mock():
    with responses.RequestsMock() as mock:
        yield mock


def test_unexpected_status_reports_status_and_body(client, http_mock):
    http_mock.add(
        responses.POST, CALLS_URL, status=500, body="<html>Internal Server Error</html>"
    )
    response = client.create_call("ext-1", "customer-10")

    with pytest.raises(AssertionError) as error:
        assert_status(response, 201)

    message = str(error.value)
    assert "expected 201, got 500" in message
    assert "Internal Server Error" in message


def test_non_json_body_reports_raw_body(client, http_mock):
    http_mock.add(responses.GET, f"{CALLS_URL}/call-1", status=200, body="not json")
    response = client.get_call("call-1")

    with pytest.raises(AssertionError, match="not valid JSON. Body: not json"):
        parse_json(response)


def test_request_timeout_reports_clear_failure(client, http_mock):
    http_mock.add(responses.GET, f"{CALLS_URL}/call-1", body=requests.ReadTimeout())

    with pytest.raises(AssertionError, match="no response within 5s"):
        client.get_call("call-1")


def test_connection_error_reports_clear_failure(client, http_mock):
    http_mock.add(
        responses.GET, f"{CALLS_URL}/call-1", body=requests.ConnectionError("refused")
    )

    with pytest.raises(AssertionError, match="connection failed"):
        client.get_call("call-1")


def test_polling_deadline_reports_last_status(client, http_mock):
    http_mock.add(
        responses.GET, f"{CALLS_URL}/call-1", json={"id": "call-1", "status": "CREATED"}
    )

    with pytest.raises(
        AssertionError, match="did not reach status COMPLETED within 0.3s. Last status: CREATED"
    ):
        client.wait_for_status("call-1", "COMPLETED", timeout=0.3, interval=0.1)
