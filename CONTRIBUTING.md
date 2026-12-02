
# Contributing to PhoneRoute

Thank you for considering a contribution. PhoneRoute handles sensitive location information, so reliability, transparency and privacy are core review requirements.

## Before opening a pull request

1. Search existing issues and pull requests for related work.
2. For a substantial change, open an issue to discuss the scope first.
3. Keep changes focused and include tests or reproducible manual steps.
4. Never add real device coordinates, personal data, credentials, private share links, databases or signing keys.

## Local checks

Backend:

~~~bash
pip install -r backend/requirements.txt -r backend/dev-requirements.txt
python -m pytest backend/tests -q
~~~

Dashboard:

~~~bash
node --check web/app.js
~~~

Android:

~~~bash
cd android
./gradlew :app:assembleDebug -PphonerouteServerUrl=https://tracker.example.com
~~~

## Pull request expectations

- Explain the user-visible behavior and the reason for the change.
- Describe API or database schema changes.
- Include test coverage and manual device checks where appropriate.
- Note any location, consent, security, battery or data-retention implications.
- Update README, SECURITY, PRIVACY or ROADMAP documentation when behavior changes.
- Keep the project buildable and do not commit generated build folders.

## Design principles

- Location collection must be visible and user initiated.
- Do not add stealth tracking, permission bypasses or anti-uninstall behavior.
- Use HTTPS for remote device traffic.
- Minimize collection and retention of sensitive data.
- Make failures recoverable and statuses understandable.

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]