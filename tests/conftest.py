import os

import pytest
import responses

from api_client import CallsApiClient
from mocks.calls_api_mock import CallsApiMock


def _mock_enabled():
    return os.getenv("USE_MOCK", "false").lower() in ("1", "true", "yes")


@pytest.fixture(scope="session")
def base_url():
    """Base URL of the API under test. Override with the BASE_URL environment variable."""
    return os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")


@pytest.fixture(autouse=True)
def api_mock(base_url):
    """When USE_MOCK=true, serve all requests to BASE_URL from an in-memory HTTP mock."""
    if not _mock_enabled():
        yield None
        return
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        CallsApiMock(base_url).register(mock)
        yield mock


@pytest.fixture
def api(base_url):
    return CallsApiClient(base_url)
