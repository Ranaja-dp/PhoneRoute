
# Engineering roadmap

PhoneRoute is an actively evolving MVP. Items below distinguish implemented behavior from work that still needs engineering and validation.

## 0.1.0 — MVP foundation
- [x] Single-owner authentication and session management
- [x] Android foreground location service and persistent Stop notification
- [x] Local offline point queue and retry
- [x] Live WebSocket location events
- [x] MapLibre dashboard and read-only share view
- [x] Location history and arrival-radius detection
- [x] Docker Compose and Caddy TLS profile
- [x] API lifecycle test

## 0.2.0 — owner-approved device enrollment
- [x] Automatic first-launch app registration
- [x] Pending-device discovery in the owner dashboard
- [x] Owner approval and assignment to a delivery
- [x] Reuse of previously approved devices for later deliveries
- [x] Build-time HTTPS server URL configuration

## 0.3.0 — high-frequency location updates
- [x] Request GPS updates at a 1,000 ms target interval
- [x] Attempt upload immediately after each GPS callback
- [x] Retain local SQLite offline queue and retry sweep
- [x] Broadcast accepted positions through WebSocket
- [ ] Measure real fix cadence and battery impact across Android versions and device vendors
- [ ] Add live signal-age and GPS freshness indicators

## 0.4.0 — device reliability and operations
- [ ] Visible diagnostics and test-connection flow
- [ ] Android restart/Doze behavior validation and recovery guidance
- [ ] Device revocation and owner notification controls
- [ ] Structured server-side audit events and persistent rate limiting
- [ ] Location-history export, retention and deletion controls
- [ ] Optional owner alerts for arrival and signal loss

## 1.0.0 — production hardening
- [ ] Multi-user roles and multiple devices per account
- [ ] PostgreSQL option and versioned database migrations
- [ ] Distributed WebSocket pub/sub for multiple backend instances
- [ ] Automated integration tests on physical Android devices
- [ ] Independent security review and reproducible signed builds
- [ ] Configurable tile provider and usage safeguards
- [ ] Operational backups, restore tests and monitoring

## Engineering notes

A requested one-second location interval is not a guarantee that Android delivers one fix per second. Results vary with GPS reception, OS scheduling, battery policy and hardware. Any production cadence target must be measured on supported devices under screen-on, screen-off, indoor, outdoor and low-connectivity conditions.

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]