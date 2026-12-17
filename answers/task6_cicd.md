# Task 6 – CI/CD and Performance Testing

## CI integration (Jenkins)

### Running tests on every pull request

The repository is configured as a Jenkins **Multibranch Pipeline** connected to the Git server through a webhook. Jenkins discovers every pull request automatically and runs the pipeline defined in the `Jenkinsfile`. The pull request can be merged only if the pipeline passes.

The pipeline has two test stages:

| Stage | Runs | Purpose |
|-------|------|---------|
| Mock tests | Every PR | Fast feedback (seconds); validates the test code itself, independent of any environment |
| Test-environment tests | Every PR, after mock tests pass | Runs the same tests against a real test environment through `BASE_URL` |

If the mock stage fails, the environment stage is skipped (fail fast).

A separate scheduled job runs the full regression nightly, together with the data-integrity SQL checks (Task 3) and the queue-level duplicate tests (Tasks 4 and 5). Load tests run before releases, not on every PR, because they need a dedicated environment and take longer.

### Test environment configuration

- `BASE_URL` and `USE_MOCK` are passed as environment variables, so the same tests run in any environment without code changes. The test environment URL is defined in the Jenkins configuration (`QA_BASE_URL`), not in the repository.
- Credentials (for example, database access) are stored in the Jenkins credentials store and injected at runtime, never committed to the repository.
- Test data is unique per run (UUIDs), so several pull requests can run against the same environment in parallel without conflicts.

### Test reports

pytest writes results in JUnit XML format. Jenkins displays them per build (passed, failed, failure messages and trends over time) and archives the files as build artifacts.

### Example `Jenkinsfile`

```groovy
pipeline {
    agent any

    options {
        timeout(time: 30, unit: 'MINUTES')
    }

    stages {
        stage('Install') {
            steps {
                sh 'python3 -m venv .venv'
                sh '.venv/bin/pip install -r requirements.txt'
            }
        }

        stage('Mock tests') {
            steps {
                sh 'USE_MOCK=true .venv/bin/pytest --junitxml=reports/mock-results.xml'
            }
        }

        stage('Test-environment tests') {
            environment {
                BASE_URL = "${env.QA_BASE_URL}"              // configured in Jenkins, not in the repository
                DB_PASSWORD = credentials('qa-db-password')  // from the Jenkins credentials store
            }
            steps {
                sh '.venv/bin/pytest --junitxml=reports/env-results.xml'
            }
        }
    }

    post {
        always {
            junit 'reports/*.xml'
            archiveArtifacts artifacts: 'reports/*.xml', allowEmptyArchive: true
        }
    }
}
```

## Load test: 100 concurrent users

**Tool:** Locust (Python), so scenarios can reuse the existing API client logic. JMeter or k6 are equivalent alternatives.

**Scenario:** each virtual user runs the full flow – create a call, send a completion event, poll until `COMPLETED` – with unique data per user.

**Execution:**
1. Run a short baseline with a few users for comparison.
2. Ramp up gradually (for example, 10 users per second) to 100 users, to identify the point where performance degrades.
3. Hold 100 users for 10–15 minutes (steady state) to expose issues that build up over time, such as a growing queue or memory leaks.
4. Run in a dedicated, production-like environment.

**Metrics:**

| Metric | Why it matters |
|--------|----------------|
| Response time per endpoint (p50, p95, p99) | Averages hide slow requests; p95/p99 show what most users experience |
| Throughput (requests per second) | Whether the system keeps up with the load |
| Error rate (5xx, timeouts) | Rising errors indicate the breaking point |
| Asynchronous processing time (event sent → `COMPLETED`) | The contract requires 3 seconds; this is the key metric under load |
| Queue depth and consumer lag | A growing queue means the consumer cannot keep up |
| Duplicate events after the run (Task 3, query 1) | Load increases timeouts and retries, which is the cause of the Task 4 defect |
| CPU, memory and database connections | Explains why the system slows down, not only that it does |

**Example pass criteria:** p95 response time within the agreed limit, error rate below 1%, at least 95% of events reaching `COMPLETED` within 3 seconds, and zero duplicate events.
