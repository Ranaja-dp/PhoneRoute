
# Security policy

PhoneRoute processes sensitive location data. Deploy it only for legitimate, disclosed and consent-based tracking. Treat the server, owner credentials, device credentials, share links and stored location history as sensitive assets.

## Supported release

The current project release is **0.3.0 (MVP)**. It is suitable for controlled evaluation and device testing, not a claim of production security certification or a replacement for a formal security review.

## Deployment checklist

- Use HTTPS with a valid certificate for all phone and browser traffic.
- Replace the example owner password and JWT signing secret before exposing the service.
- Never commit .env, SQLite database files, Android signing keys, device tokens, enrollment secrets or private share links.
- Keep the server and dependencies updated; review Dependabot alerts and CI results.
- Restrict network ingress to the reverse-proxy and administration ports you actually need.
- Back up the data volume with access controls and encryption appropriate to location-history sensitivity.
- Restrict access to owner credentials and session share links. A share link is a bearer capability.
- Define a retention and deletion process for location history; the MVP does not automatically purge it.
- Use a tile provider whose terms and capacity fit your deployment.

## Reporting a vulnerability

Do not publish real device tokens, enrollment secrets, share links, precise location records or unredacted logs in a public issue. Use GitHub's private vulnerability reporting feature for this repository where available. Include the affected version, impact and a minimal reproduction with personal and secret data removed.

## Current security limitations

- Single-owner administration; no multi-user roles, MFA integration or account recovery.
- Rate limits are in-memory and reset when the process restarts.
- SQLite and the WebSocket connection manager are designed for a single backend instance.
- No external audit log, device revocation console, retention scheduler or encrypted database-at-rest layer.
- Share links provide read-only bearer access and are visible to anyone who obtains the link.
- Android installation secrets are used for device enrollment, but this MVP does not yet provide hardware-backed attestation or a dedicated credential-management UI.

## Responsible use

PhoneRoute intentionally does not implement hidden tracking, permission bypasses, anti-uninstall behavior or concealed location collection. The person carrying the phone must know that sharing is active and retain control to stop it.

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]