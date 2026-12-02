
# Privacy and location-sharing notice

PhoneRoute is designed for transparent location sharing. Use it only when the person carrying the Android phone understands the purpose of tracking and agrees to share their location.

## What the system collects

When a phone user starts a delivery session and grants Android location permission, the app sends GPS or network-provider coordinates and the location timestamp. Depending on the provider and device, a point may also include accuracy, speed, bearing and battery percentage.

The server stores the location points, recorded and received timestamps, delivery/session association, device metadata and relevant session state in SQLite.

## When collection is active

Installing or opening the app registers the installation with the configured PhoneRoute server. This enrollment step does not request location or start tracking.

Location sharing starts only after:
1. the phone is approved and assigned to a delivery by the dashboard owner;
2. the phone user reviews the disclosure and checks the consent box;
3. the user grants Android location and notification permissions; and
4. the user taps **Start Location Sharing**.

While sharing is active, Android displays an ongoing foreground-service notification with a Stop action. The user can stop from the app or notification.

## Who can view the data

The owner account can view the delivery and its location history. A person with the session's private share link can view that active session in read-only mode. Anyone who obtains a share link may be able to view the corresponding session until the link is rotated or the session ends.

## Retention and deletion

Ending a session prevents further uploads for that session and disables its public share link. This MVP does not automatically delete historical points or provide a retention scheduler. The server operator is responsible for defining and carrying out retention, export and deletion procedures.

## Third-party network requests

The dashboard loads MapLibre JavaScript and map tiles from configured external providers (OpenStreetMap standard raster tiles by default). Dashboard styles may also load web fonts from a third-party font provider. Those services may receive ordinary connection metadata such as IP address and requested tile/font URLs. Self-host these assets or choose appropriate providers if your deployment requires fewer third-party requests.

## Important limitations

PhoneRoute does not guarantee continuous GPS fixes, network delivery, background execution or device availability. Android power management, GPS reception, device settings and connectivity can interrupt or delay updates. The one-second GPS request interval is a target request, not a guarantee of one-second positioning.

PhoneRoute does not provide identity verification of the phone carrier, hidden tracking, or a mechanism to prevent the person holding the phone from stopping or uninstalling the app.

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]