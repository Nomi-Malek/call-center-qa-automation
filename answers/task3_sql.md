# Task 3 – SQL and Data Validation

## Tables

```
calls(id, status, created_at)
call_events(id, call_id, event_id, event_type, created_at)
```

`call_events.id` is the row ID; `call_events.event_id` is the business event ID sent through the API.

## Query 1 – Duplicate events by `call_id` + `event_id`

```sql
SELECT call_id, event_id, COUNT(*) AS occurrences
FROM call_events
GROUP BY call_id, event_id
HAVING COUNT(*) > 1;
```

Groups events by the combination of call and event ID and keeps only groups with more than one row. `HAVING` is used because the filter applies to aggregated groups, not to individual rows.

**Result on the sample data:**

| call_id | event_id | occurrences |
|---------|----------|-------------|
| 101 | ev-7 | 2 |

Event `ev-7` was stored twice for call `101` (rows `501` and `502`).

### Possible causes

1. **Queue redelivery with a non-idempotent consumer.** Message queues typically guarantee at-least-once delivery. A publish retry after a timeout, or a redelivery, can deliver the same message twice. If the consumer inserts without checking `event_id`, a duplicate row is created. The logs in Task 4 show this pattern for `ev-7`.
2. **No unique constraint in the database.** A `UNIQUE (call_id, event_id)` constraint would reject the second insert at the database level.
3. **Race condition between consumers.** Two consumers process the same message concurrently; both check for an existing event, find none, and both insert. The check and the insert are not atomic.
4. **Consumer failure before acknowledgment.** The consumer inserts the event but fails before acknowledging the message, so the queue redelivers it.

## Query 2 – `COMPLETED` calls without a `CALL_COMPLETED` event

```sql
SELECT c.id, c.status, c.created_at
FROM calls c
WHERE c.status = 'COMPLETED'
  AND NOT EXISTS (
      SELECT 1
      FROM call_events e
      WHERE e.call_id = c.id
        AND e.event_type = 'CALL_COMPLETED'
  );
```

Returns completed calls for which no completion event exists.

**Result on the sample data:**

| id | status |
|----|--------|
| 102 | COMPLETED |

Call `101` is excluded because it has a `CALL_COMPLETED` event; call `103` is excluded because its status is `CREATED`.

**Why `NOT EXISTS`:** it is not affected by `NULL` values or by duplicate event rows. The `NOT IN (SELECT call_id ...)` alternative returns an empty result if the subquery returns any `NULL`, which would hide real inconsistencies. A `LEFT JOIN ... IS NULL` works but is less readable.

### Possible causes

1. **Non-transactional update.** The status update and the event insert are separate operations. If the status update succeeds and the event insert fails, the data is left inconsistent.
2. **Status changed outside the event flow.** Another service, a maintenance script or a manual update set the status without a corresponding event.
3. **Event stored with incorrect data.** The event exists but with a wrong `call_id` or a different `event_type` value, so it is not matched.
4. **Events deleted.** A cleanup or archiving process removed events but kept the calls.
5. **Temporary inconsistency.** If the status and the event are written by different components, there can be a short window where the status is updated before the event is persisted. The query should be re-run after a short delay before reporting a defect.

## Recommendations

- Add a `UNIQUE (call_id, event_id)` constraint to `call_events`.
- Make the consumer idempotent: insert only if the `event_id` does not already exist, in the same operation.
- Write the event and update the call status in a single transaction.
- Run both queries as scheduled data-integrity checks after regression runs.
