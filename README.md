
<p align="center">
  <img src="docs/brand-banner.svg" alt="PhoneRoute — private live location infrastructure" width="100%" />
</p>

<h1 align="center">PhoneRoute</h1>
<p align="center"><strong>Private live location. Clear consent. Reliable delivery tracking.</strong></p>

<p align="center">
  <a href="https://github.com/Ranaja-dp/PhoneRoute/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Ranaja-dp/PhoneRoute/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Release" src="https://img.shields.io/badge/release-0.3.0-37d6bd?style=flat-square">
  <img alt="Android" src="https://img.shields.io/badge/Android-8.0%2B-3ddc84?style=flat-square&logo=android&logoColor=white">
  <img alt="Java" src="https://img.shields.io/badge/Java-17-f89820?style=flat-square&logo=openjdk&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12%2B-3776ab?style=flat-square&logo=python&logoColor=white">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-9b8cff?style=flat-square"></a>
</p>

<p align="center">
  <a href="#overview">Overview</a> ·
  <a href="#features">Features</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#android-client">Android</a> ·
  <a href="#security--privacy">Security</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

---

## Overview

PhoneRoute is a self-hostable location-sharing system for coordinating a phone or parcel delivery. A native Android app registers with a PhoneRoute server, the owner approves the device for a delivery, and the phone user chooses when to begin sharing. A live operations dashboard displays the latest position, travelled path, device status and delivery telemetry.

The system is designed around **visible, user-initiated sharing**. Installing the APK does not start location collection. The person carrying the phone must grant Android permissions, review the disclosure, accept the consent checkbox and tap **Start Location Sharing**. A persistent Android notification and an in-app Stop action remain available while tracking is active.

> **Release 0.3.0 · MVP.** The Android client requests GPS updates at a 1,000 ms target interval and attempts to upload each received fix immediately. Android, the GPS provider and device power management may deliver fixes less frequently; a one-second request is not a guarantee of one-second positioning.

## Features

| Area | Capability |
|---|---|
| Android tracker | Native Java client with a visible location foreground service |
| Device onboarding | Automatic first-launch registration; owner-approved assignment from the dashboard |
| Location cadence | 1,000 ms GPS request interval, with no minimum-distance filter |
| Live transport | HTTPS location ingestion and WebSocket fan-out to connected viewers |
| Resilience | Local SQLite queue, immediate upload attempts and 20-second retry sweep |
| Operations dashboard | MapLibre map, current marker, travelled breadcrumb and session telemetry |
| Delivery context | Optional destination, arrival radius and arrival detection |
| Sharing | Session-scoped, read-only share link that can be rotated or ended |
| Deployment | FastAPI, SQLite, Docker Compose and optional Caddy TLS termination |

## Architecture

<p align="center">
  <img src="docs/architecture.svg" alt="PhoneRoute system architecture" width="100%" />
</p>

**Location flow:** Android location provider → local SQLite queue → HTTPS POST /api/ingest → FastAPI + SQLite → WebSocket event → owner dashboard and private viewers.

## Technology

- **Android:** Java 17, Android SDK 35, LocationManager, foreground location service and local SQLite queue.
- **Backend:** Python 3.12+, FastAPI, Pydantic and SQLite.
- **Dashboard:** HTML, CSS, JavaScript, MapLibre GL JS and WebSocket.
- **Operations:** Docker Compose, Caddy and Cloudflare Tunnel (optional for temporary testing).

## Quick start

### 1. Configure the server

Requirements: Docker Engine with Docker Compose, or Python 3.12+ for a local backend run.

~~~powershell
Copy-Item .env.example .env
~~~

Edit .env and replace the placeholders with unique values. Generate a signing secret with:

~~~powershell
python -c "import secrets; print(secrets.token_hex(32))"
~~~

Set PUBLIC_BASE_URL to the HTTPS address that the phone and browser will use. Do not commit .env.

### 2. Run with Docker

~~~powershell
docker compose up --build -d
~~~

The API is bound to 127.0.0.1:8080 by default. Check it locally:

~~~powershell
Invoke-WebRequest http://127.0.0.1:8080/api/health
~~~

For a public deployment, configure a domain and DNS, set DOMAIN and PUBLIC_BASE_URL in .env, then start the Caddy profile:

~~~powershell
docker compose --profile production up --build -d
~~~

Caddy obtains and renews the TLS certificate. Review the deployment notes in [SECURITY.md](SECURITY.md) before exposing the service.

### 3. Or run the backend directly

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt -r backend\dev-requirements.txt
uvicorn backend.app.main:app --host 127.0.0.1 --port 8080
~~~

Open the dashboard at http://127.0.0.1:8080 for local administration. The Android client requires HTTPS; use a proper HTTPS domain or trusted tunnel for device testing.

## Android client

### Build requirements

- Android Studio or Android SDK Platform 35
- JDK 17
- Android Gradle Plugin 8.7.3 and the included Gradle 8.10.2 wrapper
- Android 8.0 / API 26 or newer

### Build a server-configured APK

The server URL is a **build-time setting**, not a value stored in this public repository. From the project root:

~~~powershell
cd android
.\gradlew.bat :app:assembleDebug -PphonerouteServerUrl=https://your-domain.example
~~~

On macOS or Linux:

~~~bash
cd android
./gradlew :app:assembleDebug -PphonerouteServerUrl=https://your-domain.example
~~~

The APK is written to android/app/build/outputs/apk/debug/app-debug.apk. Use a stable HTTPS hostname for a distributed build. A temporary tunnel hostname can change and will require a new APK build.

### Connect a phone

1. Install and open the configured APK. The app registers this installation with the configured PhoneRoute server.
2. Sign in to the owner dashboard. The device appears in **Available Phones**.
3. Create a delivery, select the discovered phone and approve/assign it. Previously approved phones can be assigned to a later delivery.
4. On the Android phone, review the location-sharing notice, check the consent box, grant location and notification permissions, and tap **Start Location Sharing**.
5. Monitor the live position and location history in the dashboard. The user can stop sharing from the app or persistent notification.

### Update and delivery behavior

- The GPS provider is asked for a location at a 1,000 ms interval. Actual fix timing depends on Android, GPS reception, the device vendor and power settings.
- Each received fix is added to the local queue, then an upload is attempted immediately.
- If the upload fails, the point remains in SQLite and is retried on a later GPS callback or by the 20-second retry sweep.
- The server broadcasts each accepted point to connected dashboard/share viewers over WebSocket.
- GPS can work without mobile data, but live dashboard updates require an internet path to the server. Queued points synchronize after connectivity returns.

## API surface

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Service health and version |
| POST | /api/auth/login | Owner sign-in |
| POST | /api/device/enroll | Register an app installation |
| POST | /api/device/enroll/status | Poll owner approval and receive device credentials |
| GET | /api/device-enrollments/pending | List pending phones (owner) |
| GET | /api/devices/available | List reusable, unassigned phones (owner) |
| POST | /api/sessions | Create a delivery (owner) |
| POST | /api/sessions/{id}/assign-device | Approve and assign a new phone (owner) |
| POST | /api/sessions/{id}/assign-existing-device | Assign a saved phone (owner) |
| POST | /api/ingest | Submit a location fix (device bearer token) |
| GET | /api/sessions/{id}/history | Read delivery history (owner) |
| GET | /api/public/{share_token} | Read-only shared delivery view |
| WS | /ws/{session_id} | Live location and status events |

Interactive API documentation is available at /api/docs when the server is running.

## Security & privacy

PhoneRoute handles sensitive location information. Its defaults intentionally require a visible, consent-based sharing flow.

- No hidden tracking, stealth mode, permission bypass or anti-uninstall behavior.
- The phone must be approved by the dashboard owner and the person carrying it must start sharing.
- An ongoing Android notification remains visible during location sharing, with a Stop action.
- Use HTTPS for all non-local device traffic; replace every example secret before deployment.
- Device and share credentials are bearer capabilities. Keep them private and rotate/revoke access when necessary.
- The MVP does not automatically delete historical location records. Operators must define and enforce their own retention policy.
- A one-second GPS request does not imply guaranteed one-second updates or accuracy.

Read [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md) before deployment. To report a vulnerability, follow the private reporting guidance in [SECURITY.md](SECURITY.md), not a public issue containing real coordinates or credentials.

## Development & tests

Run the backend lifecycle test:

~~~powershell
pip install -r backend\requirements.txt -r backend\dev-requirements.txt
python -m pytest backend\tests -q
~~~

Check the dashboard JavaScript:

~~~powershell
node --check web\app.js
~~~

Build the Android client:

~~~powershell
cd android
.\gradlew.bat :app:assembleDebug -PphonerouteServerUrl=https://tracker.example.com
~~~

The repository includes a GitHub Actions workflow for backend tests, frontend syntax validation and Android compilation.

## Roadmap

See [ROADMAP.md](ROADMAP.md) for the planned work, including multi-user roles, token revocation, retention/export controls, Android reliability validation, PostgreSQL support and production security hardening.

## License

PhoneRoute is released under the [MIT License](LICENSE).

---

<p align="center">
  <strong>PhoneRoute</strong><br/>
  <sub>Built for transparent, dependable location sharing.</sub>
</p>

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]