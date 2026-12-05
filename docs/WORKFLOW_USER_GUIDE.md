# Workflow User Guide (v1.2.1)

The 20-stage audit workflow engine is fully wired to the UI. Every button executes a real backend API call.

## Actions

| Button | Who | Rules |
|---|---|---|
| Start Stage | assignee / audit staff | previous stage must be approved |
| Submit for Review | stage assignee | stage gates must pass (e.g. independence check) |
| Approve | reviewer rank for the stage | all review notes resolved; separation of duties enforced |
| Reject | reviewer | reason required |
| Return for Correction | reviewer | reason required |
| Reassign | manager+ | new assignee recorded |
| Reopen | manager or partner | reason of at least 10 characters; only approved/rejected stages; later approved stages must be reopened first; locked engagements cannot be reopened |
| Escalate | any audit staff | reason required; notifies assignee, reviewer, manager and partner |
| Mark Completed | partner or administrator | completion checklist fully satisfied; external audits need every stage approved |
| Cancel | manager or partner | documented reason (10+ characters); completed/locked engagements cannot be cancelled |

## Mandatory controls

Mandatory stages cannot be skipped. An incomplete stage cannot be approved. Permissions are enforced server-side - changing the API request does not bypass them. Reopening requires a reason. Every change is written to the audit log with actor, action, stage and reason. Preparer and reviewer are always different people (separation of duties).

## Workflow dashboard

Per engagement: current stage, completed / pending / overdue stages, responsible user, assigned reviewer, due date, approval status, review comments, and the full activity history.

## Tests

`tests/test_practice.py` (v1.2.0, still passing) covers sequential gates, separation of duties and history. `tests/test_workflow_actions.py` (v1.2.1) covers reject, reopen (permission, reason length, gating), escalation notifications, completion gating, and cancellation rules.
