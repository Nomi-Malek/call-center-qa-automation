"""HTTP mock of the Calls API, used only to demonstrate test execution.

It reproduces the documented API contract in memory. It does NOT reproduce the real
message queue, consumer, database, retries or concurrency.
"""

import json
import re
import time
import uuid

import responses

PROCESSING_DELAY_SEC = 0.5


def _json_response(status, body):
    return status, {"Content-Type": "application/json"}, json.dumps(body)


def _is_non_empty_string(value):
    return isinstance(value, str) and value.strip() != ""


def _is_positive_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


class CallsApiMock:
    def __init__(self, base_url, processing_delay=PROCESSING_DELAY_SEC):
        self.base_url = base_url
        self.processing_delay = processing_delay
        self.calls = {}          # call id -> call record
        self.external_ids = set()
        self.events = {}         # event id -> call id

    def register(self, mock):
        base = re.escape(self.base_url)
        mock.add_callback(
            responses.POST,
            f"{self.base_url}/api/v1/calls",
            callback=self._create_call,
        )
        mock.add_callback(
            responses.GET,
            re.compile(rf"{base}/api/v1/calls/([^/]+)$"),
            callback=self._get_call,
        )
        mock.add_callback(
            responses.POST,
            re.compile(rf"{base}/api/v1/calls/([^/]+)/events$"),
            callback=self._post_event,
        )

    @staticmethod
    def _body(request):
        try:
            return json.loads(request.body or "{}")
        except ValueError:
            return None

    @staticmethod
    def _call_id_from(request, pattern):
        return re.search(pattern, request.url).group(1)

    def _create_call(self, request):
        body = self._body(request)
        if body is None or not all(
            _is_non_empty_string(body.get(field)) for field in ("externalId", "customerId")
        ):
            return _json_response(400, {"error": "externalId and customerId are required"})
        if body["externalId"] in self.external_ids:
            return _json_response(409, {"error": "externalId already exists"})

        call_id = f"call-{uuid.uuid4().hex[:8]}"
        self.external_ids.add(body["externalId"])
        self.calls[call_id] = {"id": call_id, "status": "CREATED", "completed_at": None}
        return _json_response(201, {"id": call_id, "status": "CREATED"})

    def _get_call(self, request):
        call = self.calls.get(self._call_id_from(request, r"/calls/([^/]+)$"))
        if call is None:
            return _json_response(404, {"error": "call not found"})
        # Simulates asynchronous processing: the status changes only after the delay.
        if call["completed_at"] is not None and time.monotonic() >= call["completed_at"]:
            call["status"] = "COMPLETED"
        return _json_response(200, {"id": call["id"], "status": call["status"]})

    def _post_event(self, request):
        call = self.calls.get(self._call_id_from(request, r"/calls/([^/]+)/events$"))
        if call is None:
            return _json_response(404, {"error": "call not found"})

        body = self._body(request)
        if (
            body is None
            or not _is_non_empty_string(body.get("eventId"))
            or body.get("type") != "CALL_COMPLETED"
            or not _is_positive_number(body.get("durationSec"))
        ):
            return _json_response(400, {"error": "invalid event"})
        if body["eventId"] in self.events:
            return _json_response(200, {"duplicate": True})

        self.events[body["eventId"]] = call["id"]
        call["completed_at"] = time.monotonic() + self.processing_delay
        return _json_response(202, {"eventId": body["eventId"]})
