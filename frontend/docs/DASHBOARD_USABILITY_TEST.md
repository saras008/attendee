# Dashboard usability test

## Goal

Verify that every role can answer, within 30 seconds:

1. Apa yang terjadi?
2. Apa yang harus saya lakukan?
3. Di mana saya menyelesaikannya?

Use synthetic names and records only. Do not invite real employees to expose
production biometric, location, or attendance data.

## Participants

Conduct one moderated session for each persona:

| Persona | Scenario |
|---|---|
| HR Admin | Temukan persetujuan dan pengecualian kehadiran yang menunggu. |
| Admin Lokasi | Temukan keterlambatan dan personel yang belum keluar. |
| Supervisor/Korlap | Temukan SOS terbuka dan temuan patroli. |
| Auditor | Temukan catatan pending review dan verifikasi bahwa audit berada dalam cakupan. |
| Super Admin | Temukan tenant/lokasi bermasalah dan status dependency yang belum terverifikasi. |
| Client Viewer | Temukan status layanan tanpa melihat identitas personel internal. |

Target: 5–8 participants total, with at least one representative for every
decision-heavy persona before rollout.

## Tasks and measures

For each task, record:

- completion: completed, completed with help, or failed;
- elapsed seconds;
- number of clicks/taps;
- whether the participant used the correct role-specific route;
- whether the participant misinterpreted snapshot, period, backlog, or inventory;
- qualitative confidence from 1 (very low) to 5 (very high).

Core tasks:

1. Find the most critical open issue.
2. Open its detail without changing the intended date/scope.
3. Explain whether the visible attendance value is a daily snapshot or a range.
4. Identify a KPI target and explain whether it is improving.
5. Change analytics from today to period or location.
6. Return to the dashboard while retaining the selected scope.
7. Locate a term whose meaning is unfamiliar.
8. Distinguish stale/failed data from valid current data.
9. Complete one keyboard-only navigation task.
10. Read the tenant setup checklist and identify the next configuration step.

## Passing criteria

- At least 90% of critical tasks completed without facilitator intervention.
- Median critical-task time is 30 seconds or less.
- No participant confuses a daily snapshot with a period aggregate.
- No participant interprets unknown health as operational.
- All 360–430 px participants avoid horizontal scrolling for the primary flow.
- Keyboard-only users can reach and activate every primary action.
- Overall confidence is at least 4/5 median.

## Report template

Record no sensitive participant data:

```text
Persona:
Viewport:
Task:
Completion:
Seconds:
Clicks:
Interpretation:
Confidence:
Observed issue:
Suggested change:
```

Regression screenshots and automated tests supplement, but do not replace,
moderated usability sessions.
