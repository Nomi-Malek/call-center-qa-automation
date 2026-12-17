# Call Center QA Automation

Automated backend tests for a call-center management system: call creation,
call-completion events processed through a message queue, and asynchronous
status updates.

## Project structure

```
call-center-qa-automation/
├── tests/
│   ├── conftest.py            # Fixtures: base_url, api client, optional HTTP mock
│   ├── api_client.py          # API client and helpers (assertions, polling)
│   ├── test_calls_api.py      # Positive flow and negative tests (Task 2)
│   ├── test_api_client_errors.py  # Timeout and invalid-response handling
│   └── mocks/
│       └── calls_api_mock.py  # In-memory HTTP mock of the API contract
├── answers/                   # Written answers for tasks 1–6
├── pytest.ini
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.9 or later

## Setup

```bash
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

## Running the tests

**Against the HTTP mock** (no server required):

```bash
# Windows (PowerShell)
$env:USE_MOCK="true"
pytest

# Linux / macOS
USE_MOCK=true pytest
```

**Against a real environment:**

```bash
# Windows (PowerShell)
$env:USE_MOCK="false"
$env:BASE_URL="https://your-test-environment"
pytest

# Linux / macOS
BASE_URL=https://your-test-environment pytest
```

**With a JUnit XML report** (for CI):

```bash
pytest --junitxml=reports/results.xml
```

## Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| `BASE_URL` | Base URL of the API under test | `http://localhost:8000` |
| `USE_MOCK` | Serve requests from the in-memory HTTP mock (`true` / `false`) | `false` |

## Test coverage

| Test | Verifies |
|------|----------|
| `test_call_is_completed_after_completion_event` | Create call → `201`; send event → `202`; status becomes `COMPLETED` within 3 seconds |
| `test_duplicate_external_id_returns_409` | Duplicate `externalId` → `409` |
| `test_invalid_duration_returns_400_and_status_is_unchanged` | `durationSec` of `0` and `-5` → `400`; status remains `CREATED` |
| `test_unknown_call_returns_404` | Unknown call ID → `404` |
| `test_duplicate_event_is_idempotent` | Same `eventId` twice → `202`, then `200` with `duplicate: true`; call still reaches `COMPLETED` |

`test_api_client_errors.py` verifies that the API client turns a `500` with an HTML body, a non-JSON body, a request timeout, a connection error and a missed polling deadline into clear test failures. These tests use their own HTTP mock and run the same way with or without `USE_MOCK`.

## Design decisions

- **Configurable target:** all requests use `BASE_URL`, so the same tests run locally, in CI or against any environment.
- **Unique test data:** each test generates its own `externalId` and `eventId`, so tests are isolated, repeatable and can run in parallel.
- **Polling instead of fixed waits:** the status is checked every 0.2 seconds and the test fails after the 3-second contract limit, with the last observed status in the message.
- **Request timeout:** every request has a 5-second timeout; timeouts and connection errors fail the test with a clear message.
- **Readable failures:** assertions include the method, URL, expected and actual status code, and the response body.

## HTTP mock: what is simulated and what requires a real service

The mock exists only to demonstrate test execution. It proves that the test logic is correct, not that the system works.

**Simulated by the mock:**
- All status codes defined in the contract (`200`, `201`, `202`, `400`, `404`, `409`).
- `externalId` uniqueness and duplicate `eventId` detection.
- Asynchronous processing: the status changes to `COMPLETED` 0.5 seconds after a valid event.

**Requires a real service:**
- That an event is actually **stored only once** in the database (see Task 3, query 1, and Task 5).
- Queue behavior: publisher retries, redelivery and consumer idempotency (the defect in Task 4).
- The 3-second processing guarantee under real conditions and under load (Task 6).
- Concurrent requests and race conditions.

## Assumptions

- Request and response formats follow the API contract in the assignment.
- `GET /api/v1/calls/{id}` returns the call `id` and `status`.
- The response body of `202 Accepted` is not specified, so it is not validated.
- The 3-second limit for reaching `COMPLETED` is measured from the moment the event is accepted.
- The API does not require authentication.

## Limitations

- The suite has no database or queue access, so "stored only once" is verified through the API response only. Database and queue-level checks are described in Tasks 3–5.
- The mock runs in memory within a single process and does not simulate concurrency, retries or network failures.

## Written answers

| Task | File |
|------|------|
| 1 – Test planning | [answers/task1_test_plan.md](answers/task1_test_plan.md) |
| 2a – Issues in the existing test | [answers/task2a_issues.md](answers/task2a_issues.md) |
| 2b, 2c – Automation code | [tests/](tests/) |
| 3 – SQL and data validation | [answers/task3_sql.md](answers/task3_sql.md) |
| 4 – Log analysis and bug report | [answers/task4_bug_report.md](answers/task4_bug_report.md) |
| 5 – Critical use of AI | [answers/task5_ai_usage.md](answers/task5_ai_usage.md) |
| 6 – CI/CD and load testing | [answers/task6_cicd.md](answers/task6_cicd.md) |
