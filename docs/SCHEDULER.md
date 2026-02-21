# Scheduler (scheduled collection runs)

The backend runs a **scheduler** that triggers collection runs at their scheduled times. Runs created by the scheduler have **source = "scheduled"** in the runs table.

## Configuration

- **PERFETO_SCHEDULER_INTERVAL_SEC** (default: `60`)  
  How often the scheduler wakes up to check for due schedules (in seconds). The scheduler runs in a background thread inside the API process.

## Behavior

1. **Check interval**  
  The scheduler checks all workspaces for due schedules at least every `PERFETO_SCHEDULER_INTERVAL_SEC` seconds (e.g. every 60s).

2. **Idempotency**  
  Duplicate triggers are prevented with a **schedule_triggers** table: one row per `(user_email, workspace_id, schedule_id, scheduled_at_utc)`. When a run is due, the scheduler tries to insert a row for that time window (minute granularity). If the insert fails (unique constraint), the run is skipped so the same schedule is not triggered twice for the same slot.

3. **Run creation**  
  Each successful trigger creates a run record with **source = "scheduled"** (vs **"manual"** for UI/API runs). Throttling (per-hour and daily quotas) does **not** apply to scheduled runs.

4. **After a run**  
  The schedule’s **next_run_at** is updated: for cron, the next occurrence is computed from the current time; for one-time (**schedule_at**), **next_run_at** is cleared and the schedule status is set to **completed**. **last_run_at**, **last_status**, **last_report_id**, and **last_error** are updated from the run result.

## Missed runs

**Behavior: skip (no catch-up).**

- If the process was down or the scheduler missed a tick, a schedule whose **next_run_at** was in the past is still considered “due” the next time the scheduler runs.
- The scheduler triggers **at most once per (schedule, minute)** thanks to the idempotency key. So if **next_run_at** was `2025-02-19T10:00:00Z` and the scheduler runs at `10:05`, it will trigger for that schedule, register the trigger for `2025-02-19T10:00:00Z`, run once, then set **next_run_at** to the next cron occurrence (e.g. `10:05` or the next day, depending on cron).
- **No backfill:** we do **not** trigger multiple times to “catch up” for every missed minute. One fire per due schedule per scheduler tick, then **next_run_at** is advanced. So if a schedule was supposed to run at 10:00, 10:05, 10:10 and the process was down until 10:15, only one run will be triggered (for the 10:00 slot), then **next_run_at** moves to the next occurrence after “now” (e.g. 10:20 for “every 5 minutes”). The 10:05 and 10:10 runs are skipped.

This keeps behavior predictable and avoids a burst of runs after an outage.
