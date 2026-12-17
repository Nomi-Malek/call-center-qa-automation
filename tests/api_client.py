"""Thin HTTP client for the Calls API, with helpers for clear test failures."""

import time
import uuid

import requests

REQUEST_TIMEOUT_SEC = 5
STATUS_TIMEOUT_SEC = 3
POLL_INTERVAL_SEC = 0.2


def unique_id(prefix):
    """Return a unique ID so every test run creates its own data."""
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def assert_status(response, expected_status):
    """Fail with the method, URL, status and body if the status code is unexpected."""
    assert response.status_code == expected_status, (
        f"{response.request.method} {response.url}: "
        f"expected {expected_status}, got {response.status_code}. Body: {response.text[:500]}"
    )


def parse_json(response):
    """Return the JSON body, or fail with the raw body if it is not valid JSON."""
    try:
        return response.json()
    except ValueError:
        raise AssertionError(
            f"{response.request.method} {response.url}: response is not valid JSON. "
            f"Body: {response.text[:500]}"
        ) from None


class CallsApiClient:
    def __init__(self, base_url, timeout=REQUEST_TIMEOUT_SEC):
        self.base_url = base_url
        self.timeout = timeout
        self.session = requests.Session()

    def _request(self, method, path, **kwargs):
        url = f"{self.base_url}{path}"
        try:
            return self.session.request(method, url, timeout=self.timeout, **kwargs)
        except requests.Timeout:
            raise AssertionError(f"{method} {url}: no response within {self.timeout}s") from None
        except requests.ConnectionError as error:
            raise AssertionError(f"{method} {url}: connection failed ({error})") from None

    def create_call(self, external_id, customer_id):
        return self._request(
            "POST",
            "/api/v1/calls",
            json={"externalId": external_id, "customerId": customer_id},
        )

    def get_call(self, call_id):
        return self._request("GET", f"/api/v1/calls/{call_id}")

    def send_event(self, call_id, event_id, duration_sec, event_type="CALL_COMPLETED"):
        return self._request(
            "POST",
            f"/api/v1/calls/{call_id}/events",
            json={"eventId": event_id, "type": event_type, "durationSec": duration_sec},
        )

    def wait_for_status(
        self,
        call_id,
        expected_status,
        timeout=STATUS_TIMEOUT_SEC,
        interval=POLL_INTERVAL_SEC,
    ):
        """Poll the call until it reaches expected_status, or fail after `timeout` seconds."""
        deadline = time.monotonic() + timeout
        last_status = None
        while True:
            response = self.get_call(call_id)
            assert_status(response, 200)
            call = parse_json(response)
            last_status = call.get("status")
            if last_status == expected_status:
                return call
            if time.monotonic() >= deadline:
                raise AssertionError(
                    f"Call {call_id} did not reach status {expected_status} within {timeout}s. "
                    f"Last status: {last_status}"
                )
            time.sleep(interval)
