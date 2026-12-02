
# PhoneRoute Android client

Native Java Android app for visibly sharing a phone's location with a PhoneRoute server.

## Build prerequisites

- Android Studio or Android SDK Platform 35
- JDK 17
- Included Gradle 8.10.2 wrapper
- Android 8.0 / API 26 or later

## Configure the server URL and build

The server URL is supplied as a Gradle property. This keeps deployment-specific hostnames out of source control.

Windows PowerShell:

~~~powershell
.\gradlew.bat :app:assembleDebug -PphonerouteServerUrl=https://your-domain.example
~~~

macOS / Linux:

~~~bash
./gradlew :app:assembleDebug -PphonerouteServerUrl=https://your-domain.example
~~~

The URL must use HTTPS. The default build property is the reserved example hostname https://tracker.example.com; supply your own server URL for a working installation.

The APK is generated at:

~~~text
app/build/outputs/apk/debug/app-debug.apk
~~~

## Enrollment and sharing

1. Install and open the APK. The app automatically registers the installation with the configured server.
2. The owner signs in to the dashboard, creates a delivery, and approves/assigns the phone from **Available Phones**.
3. The phone user reviews the disclosure, checks the consent box, grants Android location and notification permissions, then taps **Start Location Sharing**.
4. A persistent foreground-service notification remains visible while sharing is active. The user can stop from the app or notification.

Installing or opening the app does not begin location collection.

## Location and network behavior

- GPS provider request interval: 1,000 ms; no minimum-distance filter.
- Android hardware, OS scheduling, GPS reception and vendor power management can throttle or delay fixes.
- Each callback is persisted to the local SQLite queue and an upload is attempted immediately.
- Failed uploads remain queued and are retried on later GPS callbacks and a 20-second retry timer.
- Accepted points are broadcast by the server to connected viewers over WebSocket.
- The client does not request ACCESS_BACKGROUND_LOCATION. It uses a user-started location foreground service and an ongoing notification.

## Device test checklist

1. Use a reachable server with a valid HTTPS certificate.
2. Install the APK, open it and wait for the owner to approve the phone.
3. Grant location and notification permissions, then start sharing with the person's consent.
4. Check location update timestamps outdoors and indoors; do not assume every fix arrives exactly one second apart.
5. Lock the screen and test on the target Android version and vendor power manager.
6. Disable connectivity briefly, then restore it and confirm queued points synchronize in timestamp order.
7. Stop sharing from the notification and confirm the session stops accepting points.

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]