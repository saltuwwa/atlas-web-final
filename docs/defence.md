# T11 rehearsal · Atlas

## Before the slot

Run the PostgreSQL setup in README. Prepare a coordinator, two fictional students in separate profiles and a terminal with the test results. Open the repository, slides, /docs and application. Select All deadlines for historical records. Use a fresh opportunity for deletion.

## 0–2 min · Problem and architecture

Students need to know which documents are missing before a deadline. Coordinators manage scholarships. The browser uses Fetch and a bearer token. FastAPI validates input and checks ownership. SQLAlchemy reads and writes PostgreSQL. Alembic builds the schema.

## 2–7 min · Live demonstration

1. Sign in as coordinator. Create a future scholarship with Transcript and Essay required, Reference optional. Read it back and edit its description.
2. Register a student. Save the program. Open My plan and try Ready before completing the checklist. Show that the checkboxes stay empty.
3. Mark Transcript. Reload. Mark Essay. Ready appears with the optional item unchecked.
4. Have the second student save the same program. Their progress starts empty. In /docs, authorize as that student and try DELETE /api/applications/{aid} using the first student's application ID. Expect 404. Reload the first account to verify its progress.
5. Add another mandatory item as coordinator. Reload the first plan. Explain the return to In progress. Delete only the demo program and verify it disappears.
6. Show the prepared import if time permits. Use the university link to check the original deadline.

## 7–13 min · Each student explains a request

- Aizhamal — Trace a checkbox from static/app.js through PUT, the planner refresh and DOM update. Why is the progress denominator limited to required items? Explain the keyboard alternative to dragging.
- Saltanat — Trace a detail URL through scraper/sources, Award and persist. Explain how the previous source snapshot protects coordinator edits and why an unknown requirement stays unconfirmed.
- Olzhas — Open migrations/versions/initial.py. Explain the unique student/opportunity pair, composite completion key and cascading deletion. Show test_simultaneous_saves and why one request receives 409.
- Sayat — Trace the bearer token through current, personal and toggle. How do role, owner and item membership checks differ? Explain why a second student's request receives 404.

Each person should demonstrate their own change and review another member’s work. A reproducible bug to investigate is moving an incomplete application to Ready. Earlier code inserted completion rows on a stage move. The current handler checks persisted rows and rejects the move.

## 13–15 min · Questions and handoff

Keep time for follow-ups. Before Moodle submission, verify examiner access to GitLab, merge requests, individual contributions and peer reviews. Export a fresh archive from the exact submitted revision after final edits. Include README, ERD, migrations, tests, AI statement and PDF or PowerPoint.
