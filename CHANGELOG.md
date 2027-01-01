# Changelog

## [Unreleased]

## [6.3.4] - 2026-12-31

### Fixed
- A temperature set from Home Assistant is now kept after the room returns from Away or is
  turned off and on. Before, only the room changed and not the preset it is on, so the old
  temperature came back. As in the Quilt app, it is now saved in that preset.
- A room no longer stays on its Away mode and setpoints after it returns from Away.
- A device whose clock is fast no longer freezes its own readings, and it goes offline on
  time when it stops reporting.
- An indoor unit or Dial that is removed or added during a poll no longer briefly comes
  back or disappears.

### Changed
- Requires `quilt-hp-python>=0.7.7,<0.8`, which has the other three fixes.

## [6.3.3] - 2026-12-18

### Fixed
- Changing one setpoint of a room that is on no longer sends back a leftover 8 °C or
  40 °C placeholder as the other one.
- A setpoint that can't be sent to Quilt now shows a clear error.

### Changed
- Requires `quilt-hp-python>=0.7.6,<0.8`, which has the placeholder fix, no longer installs
  boto3, and uses less memory.

## [6.3.2] - 2026-12-17

### Fixed
- Changing a room's mode from Home Assistant now changes the preset the room is on as
  well, as the Quilt app does. Before, switching between modes (e.g. Heat to Cool) left
  the app and the Dial showing the old mode. The new mode is saved in that preset, so
  it comes back when the preset is applied again (#35).

### Changed
- Requires `quilt-hp-python>=0.7.4,<0.8`, whose room writes that change the mode keep
  the room on a preset with that mode.

## [6.3.1] - 2026-12-17

### Fixed
- Entities no longer briefly go unavailable every few minutes while the system is
  idle. An idle system reports only every 5 minutes, which was also the cutoff for
  treating a device as offline. Indoor units and Dials now count as offline after 11
  minutes without a report.
- A poll or a late update no longer replaces a device's latest readings with older ones.
- A setpoint or mode no longer jumps back to its old value when a poll overlaps the change.
- Turning a room on from Off no longer targets 8 °C or 40 °C. It takes the setpoints of
  the room's Active preset.
- Changing the fan speed or louver no longer resets the light's on/off setting.
- A mode or state that Quilt adds later no longer stops the integration from updating.
  A room in such a mode shows its mode as unknown.
- A request that Quilt never answers now fails after 30 seconds instead of hanging.
- Changes to comfort presets and to the schedule switch now show up immediately, instead
  of at the next poll.
- A network fault while signing in shows "Unable to connect" instead of an unexpected error.
- After a failed update, the integration retries 10 seconds later instead of leaving
  every entity unavailable until the next update. If it keeps failing, the wait
  doubles each time, up to the normal update interval. Thanks to @c00w for finding
  this and for the first fix (#29).

### Changed
- Requires `quilt-hp-python>=0.7.3,<0.8`, which has these fixes.

## [6.3.0] - 2026-12-14

### Fixed
- Use attribute assignments for device information to eliminate Home Assistant
  deprecation warnings and support the DeviceInfo dataclass API required in
  Home Assistant 2027.12.
- When the live connection to Quilt dies, restarts now back off from 30
  seconds up to 10 minutes instead of retrying every 30 seconds forever. If the
  cause is a revoked or expired login, the integration asks you to
  re-authenticate rather than retrying a login that cannot succeed.
- A temporary sign-in failure (Quilt's login service throttling requests or
  briefly unavailable) no longer asks you to re-authenticate; the integration
  retries later instead.
- Two Quilt accounts refreshing their logins at the same time no longer erase
  each other's saved login, which forced an emailed code on the next sign-in.
- Saved logins are now deleted when no config entry uses them: after
  abandoning setup partway through, or after reconfiguring an entry to a
  different email address.
- The email address is no longer written to the log when a saved login is
  unreadable.

### Changed
- **Requires Home Assistant 2026.12.0 or newer.**
- Requires `quilt-hp-python>=0.6.1,<0.7`. The 0.6.1 fixes are in the
  library's CLI, TUI and Bluetooth client, which the integration doesn't use;
  the cloud API it talks to is unchanged.
- The README is now a short overview: what the integration does, installation,
  setup and where to get help. The entity reference, configuration details,
  automation examples and troubleshooting moved to `docs/`, and the two
  overlapping troubleshooting sections were merged into one. The development
  setup moved to `CONTRIBUTING.md`.
- Installation docs now cover the **Home Assistant Marketplace** (Settings →
  Marketplace), which replaces HACS on Home Assistant 2026.11, including a
  Marketplace badge and a one-click setup link.
- The manifest declares the `climate.heat_pumps_air_conditioning` category,
  which the Marketplace catalog shows.

## [6.2.0] - 2026-11-07

### Changed
- **Requires Home Assistant 2026.11 or newer.** The climate entity now reports
  temperatures through Home Assistant's new `native_*` climate API, which
  removes the deprecation warnings logged at startup on 2026.11 (the old names
  stop working in 2027.11).

## [6.1.0] - 2026-10-08

### Added
- **Dial telemetry** (new in `quilt-hp-python` 0.6.0, which now decodes data the
  server always sent): **Presence** (the Dial's own radar, separate from the
  indoor unit's), **Humidity** (only on Dials with the sensor) and
  **Illuminance** (in whole lux), enabled by default; **Display** (screen
  awake), **Power**, **Screen brightness**, **Main board temperature** and
  **Power board temperature** diagnostics, disabled by default.
- **Use Dial temperature** switch (configuration) per Dial: the Quilt app's
  "Temperature sensor" setting — control the room to the Dial's reading, or to
  another sensor (normally the indoor unit's own). It stays available while the
  Dial is offline, when switching away from it matters most.
- **Indoor-unit self-test:** **Start self-test** / **Cancel self-test** buttons
  (new `button` platform; disabled by default, since the test takes up to 30
  minutes and the room can't be heated or cooled meanwhile) and a **Self-test**
  diagnostic binary sensor, on while the unit runs a self-test, health check or
  commissioning, or waits in standby while another unit on its outdoor unit is
  tested. **Start** is unavailable while a test runs and **Cancel** while none
  does. Starting a test is verified live by the library; cancelling one is not
  yet.
- **Dew point** sensor per indoor unit (the unit's own inlet dew point) and an
  **Outdoor unit share** diagnostic (the outdoor unit's share attributed to the
  indoor unit, for apportioning energy per room; disabled by default).
- Diagnostics downloads include each indoor unit's test mode and active
  conditions, each Dial's temperature-sensor setting and display state, and when
  the system's configuration last changed.

### Changed
- Requires `quilt-hp-python>=0.6.0,<0.7`.
- The indoor-unit device's serial number is now the unit's own (`QN1-…`); it
  showed the built-in Smart Module's (`QS1-…`). A Quilt default name containing
  either serial is still replaced by the room name.
- The Dial's **PCB temperature A** / **PCB temperature B** diagnostics are
  renamed **Encoder temperature** / **SoC temperature**, which is what the
  library now identifies them as. Unique IDs are unchanged, so history carries
  over.
- **Minimum Home Assistant version is now 2026.8.** Parent/child device links
  (outdoor unit → indoor unit, Dial → indoor unit, remote sensors → their
  indoor unit or Dial) now use `DeviceInfo.via_device_id` instead of the
  `via_device` identifier tuple, which Home Assistant 2026.9 dropped from
  `DeviceInfo` (it keeps working at runtime until 2027.8, but no longer type
  checks). `via_device_id` is the parent's device registry id, so the
  `*_device_info` builders in `entity.py` now take a resolved id, looked up
  through the new `async_via_device_id` helper. The lookup is scoped to our
  config entry — device identifiers are only unique within one — and a parent
  that is not registered yet simply yields no link, matching what the registry
  did with an unresolvable identifier tuple. Device grouping in the UI is
  unchanged.

### Fixed
- **Offline Dials are now reported offline.** The library always considered a
  Dial online, so its entities never went unavailable and the Dial **Online**
  sensor was always on. A Dial that hasn't reported in 5 minutes is now offline,
  as in the Quilt app.
- An offline Dial no longer reports 0 °C (and 0 lux, presence off) for up to 5
  minutes: an update with an empty state now marks it offline at once.
- Objects deleted from the Quilt account (e.g. a removed Dial or remote sensor)
  are now dropped as soon as the stream reports the deletion, and their
  entities go unavailable. A refresh then confirms it and removes the device, or
  the entities of a deleted room. Previously the deletion arrived as an ordinary
  update and re-added the object, and the device stayed until a reload. A
  device left behind can now be deleted from its device page.
- Dials, indoor units and sensors added while Home Assistant is running are now
  streamed; they were only updated by polls until a restart.

## [6.0.2] - 2026-08-28

### Added
- hDPI brand assets: `icon@2x.png` (512x512), `logo@2x.png` and
  `dark_logo@2x.png` (1240x440, rendered from the source SVGs). Home
  Assistant's brand loader pairs each `@2x` asset with its base image for
  crisp rendering on hi-DPI dashboards.

### Changed
- `custom_components/quilt_hp/brand/icon.png` resized to 256x256, the size Home
  Assistant's brand loader expects for the base icon; the original 512x512
  asset is now shipped as `icon@2x.png`.

## [6.0.1] - 2026-07-20

### Changed
- Bumped `quilt-hp-python` dependency to `>=0.5.7` and updated the realtime **Presence** binary sensor to use `IndoorUnit.presence_detected`.
- **Analog sensor audit**
  ([#14](https://github.com/eman/homeassistant-quilt-hp/issues/14)):
  - **Coefficient of performance** and **HVAC capacity** now report *unknown*
    instead of `0` when the unit is not actively heating or cooling — the wire's
    0 means "not computing", and treating it as data polluted long-term
    statistics with zeros.
  - The IDU **Temperature** sensor is renamed **Onboard temperature** (unique ID
    unchanged): it is the raw onboard sensor and reads 1–3 °C above the true
    room temperature due to self-heating and ceiling placement. The
    authoritative room reading is **Space temperature** (the Dial-corrected
    value Quilt's control loop uses — verified identical on the wire), which the
    climate entity already reports. A README "Temperatures" section explains all
    three readings.
  - README documents that **Illuminance** (like the radar signal diagnostics)
    comes from a QSM telemetry block the cloud API never populates, that
    **Presence level** has only ever been observed as 0.0 with unknown
    semantics, and what **HVAC power** / **Module power** actually measure
    (~2.3 W electronics baseline in standby; module power excludes the LED).
- **Occupancy sensor naming reworked** so realtime and derived signals are
  distinguishable ([#12](https://github.com/eman/homeassistant-quilt-hp/issues/12)):
  - **Presence** is now the realtime room-presence sensor: it turns on if *either*
    radar channel detects someone (the same OR the Quilt app uses), instead of
    reflecting channel 1 only. Device class changed `presence` → `occupancy`
    (states read "Detected"/"Clear" instead of "Home"/"Away"). Unique ID is
    unchanged, so history and automations carry over; the value is identical in
    practice — the two channels move in lockstep.
  - **Occupied** is renamed **Occupancy (auto-away)** — it is Quilt's debounced
    away/return decision (~3 min of sustained presence to set, ~20 min of absence
    to clear), not an instant sensor.
  - **Motion** is renamed **Radar channel 0** and demoted to a diagnostic entity
    (disabled by default for new installs; existing installs keep it as-is, same
    unique ID). The `motion` device class is dropped: there is no evidence the
    channel is motion-specific — "motion = phase radar, presence = target radar"
    was speculation. A matching **Radar channel 1** diagnostic is added.
  - The analog QSM diagnostics **Motion signal (radar)** / **Presence signal
    (radar)** are renamed **Radar phase signal** / **Radar target signal**
    (matching the actual wire field names). Note these come from a telemetry
    block the cloud API does not populate, so they may never report a value.
  - README gains a "Presence vs occupancy" section documenting the three-tier
    model and its latencies.

## [6.0.0] - 2026-07-09

### Changed
- Upgraded `quilt-hp-python` dependency to `>=0.5.6`
  - 0.5.6 resolves `IndoorUnit` hardware exposure
    ([quilt-hp-python#19](https://github.com/eman/quilt-hp-python/issues/19)): indoor
    units now carry `serial_number`, `firmware_version`, and `model_sku` (resolved from
    `indoor_unit_hardware`, previously discarded)
  - Routine hourly token refresh on unary RPCs is now logged at `INFO` instead of
    `WARNING` ([quilt-hp-python#13](https://github.com/eman/quilt-hp-python/issues/13))
  - Includes all 0.5.4 fixes: proto3 absence detection (sparse stream diffs no longer
    zero room state, IDU controls, sensor readings, or controller temperatures when
    merged into the snapshot), the transport `UNAUTHENTICATED` retry that never
    executed (clients broke permanently about an hour after token expiry), and stream
    reconnect backoff/budget reset after a healthy connection (routine server-side
    stream recycling no longer escalates to permanent 60-second delays or kills the
    stream; non-gRPC failures reconnect instead of dying silently)
- Stream health is now tracked via the library's new `on_connected` callback instead of
  being inferred from incoming entity events
- Sensor, binary sensor, and louver angle names now use translation keys
  with HA sentence-case naming (e.g. "Wi-Fi signal"); the comms-health
  sensor is a proper `ENUM` sensor with translated states
- Louver angle select options are now lowercase translated keys (`horizontal`,
  `slightly_down`, `down`, `mostly_down`, `straight_down`) instead of raw enum names
- Entity service actions now raise `HomeAssistantError` when a Quilt API call fails
  (previously a silent warning)
- The `stream_degraded` repair issue is created as soon as the stream dies for good,
  shows the actual configured polling interval, and is removed on unload
- Schedule switch writes always trigger an immediate poll (location state is not
  carried on the real-time stream)
- Energy "today" window and `last_reset` now use local midnight instead of UTC midnight
- `manifest.json` now declares `integration_type: hub` and `loggers`
- `quality_scale.yaml` rewritten in the standard machine-readable rules format
- Rebuilt developer typing setup: mypy resolves the integration as
  `custom_components.quilt_hp` (no longer shadowing the `quilt_hp` library, which had
  silently degraded all library types to `Any`), and the `attr-defined`/`unused-ignore`
  error codes are re-enabled

### Added
- Indoor unit device cards now show the **serial number** and **firmware version**
  (from `quilt-hp-python` 0.5.6), matching the outdoor unit and controller.
- Climate **Away preset** (`PRESET_AWAY`). Reflects Quilt's occupancy away state — set
  automatically when a room is unoccupied or from the Quilt app — and can now be toggled
  from the HA thermostat. Selecting *Away* activates the room's Away comfort setting;
  clearing it restores the room's Active (normal occupied) setting (Quilt may re-enter
  away automatically while the room stays unoccupied).
- Per-space **Active comfort setting** diagnostic sensor (`ENUM`: active/sleep/away/
  standby/custom) reporting which comfort profile Quilt's scheduler is currently applying
  to a room; the profile's configured name is exposed as the `comfort_setting_name`
  attribute. This replaces the removed climate preset control with a read-only,
  non-misleading view of the same state.
- Indoor unit fan speed is now a **`select`** entity (Auto / Quiet / Low / Medium / High /
  Blast). Quilt's fan is always in one of these modes — there is no "off" — so a select
  models it correctly, unlike a fan entity's on/off toggle.
- Exception translations: entity action failures and re-authentication errors now use
  translatable messages (`exceptions` section in `strings.json`)
- README: use cases and automation examples (presence-based setback, schedule
  pausing, energy budgets, LED notifications) validated against a live system
- Dynamic device support: indoor units, spaces, controllers, remote sensors, and
  locations added to the Quilt account after setup now appear without a reload, and
  devices removed from the account are cleaned from the HA registry at setup
- Climate entities support `climate.turn_on` / `climate.turn_off`
  (`ClimateEntityFeature.TURN_ON | TURN_OFF`)
- Config flow: `data_description` help text for all input fields; reconfigure now
  validates that the entry's home exists on the new account and keeps the entry's
  unique ID consistent when the email changes
- Cached authentication tokens are deleted from HA storage when the last config entry
  for an account is removed
- Removal instructions in the README

### Removed
- The `fan` platform / fan entity. The indoor unit fan cannot be turned off, so an HA fan
  entity (which forces on/off semantics and previously faked "off" = Auto) was misleading.
  Fan speed is now a `select` entity (see Added).
- The **Fan speed (RPM)** and **Fan speed setpoint (RPM)** diagnostic sensors. Raw fan RPM
  is a low-level reading; the meaningful fan speed (the `FanSpeed` enum) is surfaced by the
  new fan speed select.
- The multi-entry climate preset list. Quilt's comfort settings (Active/Sleep/Away/
  Standby/Custom) are mostly internal schedule states applied automatically by Quilt's
  scheduler, not user-selectable presets, so exposing them all as HA presets was
  misleading. Only **Away** — a genuine user-facing state — is now exposed, as
  `PRESET_AWAY` (see Added). Setpoint display still falls back to the active comfort
  setting's values when the API returns placeholder setpoints.

### Fixed
- `HATokenStore.delete()` no longer risks raising on a corrupted (non-dict) token
  cache file; it now defensively clears the store instead, matching `load()`'s
  existing handling of malformed data.
- The thermostat card no longer shows a low/high temperature range in single-setpoint
  Heat or Cool mode. `target_temperature_low`/`target_temperature_high` are now reported
  only in Heat/Cool (auto) mode, so Heat and Cool modes show a single target setpoint
  instead of a spurious range alongside it.
- Indoor unit and Dial devices are now named after the room they serve (e.g. "Family
  Room Indoor Unit", "Family Room Dial") instead of Quilt's serial-based default name
  ("Indoor Unit {serial}"). A genuine user-set name in the Quilt app is still respected;
  only the serial-duplicating default is replaced (the serial is on the device card).
- Control writes (LED on/off, fan speed, louver, climate setpoints/mode) now update the
  entity state immediately from the write's return value instead of waiting for the next
  stream push. A controls-only change is not always echoed on the notifier stream, so
  toggling the LED light (and other controls) could appear to do nothing while streaming.
- Turning the indoor unit LED on when its stored color was black (color code 0) now
  defaults to white, so the light actually illuminates instead of staying dark.
- Fallback polling never refreshed the coordinator's entity lookup indexes, so all
  entities froze at their last streamed state whenever the stream was down and only
  recovered on the next push
- Authentication-failure detection was dead code: the coordinator matched an error
  string ("jwt is expired") that quilt-hp-python never produces, so an expired refresh
  token caused endless `UpdateFailed` errors instead of triggering HA's re-auth flow;
  `QuiltAuthError` is now mapped to `ConfigEntryAuthFailed` in the polling, write, and
  setup paths
- `async_setup_entry` converted auth failures into `ConfigEntryNotReady`, retrying setup
  forever instead of starting re-authentication
- Re-authentication ended in an `already_configured` abort without updating or reloading
  the entry (and could create a duplicate entry when listing systems failed); it now
  ends with `reauth_successful` and reloads the entry
- Coordinator shutdown skipped `super().async_shutdown()`, leaving the poll timer and
  debouncer running against a closed gRPC channel after unload
- A permanently dead stream (e.g. after a failed token refresh) was invisible:
  `is_streaming` stayed `True` forever, post-write refreshes were skipped, and the
  repair issue could never trigger; the coordinator now restarts a dead stream with
  backoff, detects cleanly-ended streams from the poll path, and reports `is_streaming`
  truthfully
- The reconnect gap-fill refresh used the debounced request path, so the first push
  after a reconnect cancelled it and state changed while disconnected could be lost
  until the next poll; the refresh is now un-debounced
- Frequent stream pushes rescheduled HA's poll timer indefinitely, so locations and
  comfort settings (which are not streamed) went permanently stale in busy homes; a
  stale-snapshot check now forces a full refresh at the polling cadence
- A setup timeout (`asyncio.timeout` cancellation) bypassed the client cleanup in
  `async_setup`, leaking a gRPC channel on every `ConfigEntryNotReady` retry
- Config flow: adding a duplicate home leaked the paused login task and its gRPC
  channel; abandoning the OTP dialog leaked them permanently (`async_remove` now cleans
  up); an auth error at the email step was reported as "cannot connect" instead of an
  authentication error
- `light.turn_on` with no arguments was a no-op when the device reported the LED off
  with a retained non-zero brightness; the restore guard now keys on the LED state
- Duplicate `"entity"` JSON key in `strings.json`/`translations/en.json` silently
  discarded the louver-mode state translations
- Energy fetches could run concurrently from a burst of stream pushes and were retried
  on every push while the energy endpoint was failing; fetches are now single-flight
  and rate-limited on attempt time
- NaN values from the API are now normalized to "unknown" for all numeric sensors
  (humidity, power, COP, RPM, signal, presence level, light brightness), not just
  temperatures, preventing `ValueError` state writes
- Entities for devices removed from the Quilt account now become unavailable instead of
  raising `KeyError` on every state update
- `hass.async_create_task`-based reauth from stream-triggered energy fetches is guarded
  when the config entry is missing

## [0.5.3] - 2026-07-02

### Fixed
- Stream-triggered energy fetches with an expired JWT could raise `AttributeError` on
  `config_entry.async_start_reauth` when `config_entry` was `None`, and could re-login
  more times than necessary on a single retry; the coordinator now guards the reauth call
  and only re-authenticates once per failed energy fetch (thanks
  [@c00w](https://github.com/c00w),
  [#9](https://github.com/eman/homeassistant-quilt-hp/pull/9))

## [0.5.2] - 2026-06-30

### Fixed
- Upgraded `quilt-hp-python` dependency to `>=0.5.3`
  - Fixes a hang in `_make_cognito_client()` where botocore's EC2 instance metadata
    credential discovery (IMDS at 169.254.169.254) blocked the calling thread
    indefinitely on non-EC2 hosts (e.g. Home Assistant Yellow), exceeding the 20-second
    `async_setup` budget and causing `setup_retry` on every HA restart when the
    Cognito token was expired

## [0.5.1] - 2026-06-30

### Changed
- Upgraded `quilt-hp-python` dependency to `>=0.5.1`
  - `QuiltClient.close()` now clears the cached token, preventing stale token access after close
  - `invalidate_snapshot()` log level lowered from `WARNING` to `DEBUG`, reducing log noise
  - `invoke_refresh_callback` deduplicated into a single shared implementation; eliminates repeated `inspect.signature()` calls on every token-refresh event
  - `FanSpeed.to_wire()` / `LouverAngle.to_wire()` no longer re-allocate mapping dicts on every call

### Fixed
- `diagnostics.py` accessed `hass.data[DOMAIN][entry.entry_id]` (old pattern) instead of
  `entry.runtime_data`; every call to the HA diagnostics page raised `KeyError`
- Config flow reconfigure + OTP: when the user changed email and OTP was required, the
  success path called `_create_entry` and created a duplicate entry instead of updating the
  existing one; added `_reconfigure_entry` tracking so the OTP success path routes to
  `async_update_reload_and_abort` in reconfigure context
- Config flow `async_step_otp`: `FlowError` (e.g. `AbortFlow`) was caught by the generic
  `except Exception` handler and converted to an "unknown" error, silently preventing reauth
  from completing when OTP was required; `FlowError` is now re-raised
- Energy refresh tasks are now created via `config_entry.async_create_background_task` so
  they are cancelled on entry unload rather than outliving it
- Stream-triggered energy fetch did not call `async_set_updated_data` after updating
  `energy_by_space_id`, so energy sensor entities would not re-render until the next
  unrelated stream push; a new `_update_energy_and_notify()` wrapper calls
  `async_set_updated_data` only when a fetch actually occurred (not on rate-limited early return)
- Schedule switch called `coordinator.async_request_refresh()` directly after writes instead
  of `_async_refresh_if_not_streaming()`, causing unnecessary polls while the gRPC stream
  is active
- Removed redundant targeted dict mutations in stream handlers that were immediately
  overwritten by `async_set_updated_data`
- Energy sensors stopped updating while the gRPC stream was active because
  `async_set_updated_data` cancels pending coordinator polls; the coordinator now
  explicitly checks whether an energy refresh is due on each stream push and fetches
  if so, ensuring reliable 30-minute energy updates regardless of stream activity
  (thanks [@c00w](https://github.com/c00w), [#3](https://github.com/eman/homeassistant-quilt-hp/pull/3))

## [0.5.0] - 2026-06-05

### Added
- Support for **Dry Mode** (dehumidification): New `HVACMode.DRY` with automatic humidity control
  - Dry mode states: `HVACState.DRY`, `DRY_DEFERRED`, `DRY_PREPARING`
  - Dry mode maps to `HVACAction.DRYING` in Home Assistant
  - Temperature setpoint display disabled in Dry mode (server-side controlled)
- **Local Comms Health sensors** for QSM (QuiltSmartModule) and Controller (Dial):
  - Diagnostic sensors showing local Wi-Fi communication status
  - Status values: `UNSPECIFIED`, `HEALTHY`, `DEGRADED`, `OFFLINE`, `STARTING_UP`
  - Useful for troubleshooting local control connectivity

### Changed
- Upgraded `quilt-hp-python` dependency to `>=0.5.0`
  - Brings in new DRY mode support and local comms health monitoring
  - `LocalCommsStatus` proto message structure for QSM and Controller
  - `LocalCommsHealthStatus` enum for health state

## [0.4.0] - 2026-05-16

## [0.3.0] - 2026-05-16

### Fixed
- `CancelledError` (a `BaseException` in Python 3.11+) now correctly suppressed when cancelling the in-flight login task and when stopping the gRPC stream; previously it propagated and caused unhandled exceptions
- `coordinator.async_setup()` now closes the API client if stream setup fails, preventing a resource leak
- Energy window start date now derived from the UTC clock (`now.date()`) instead of `date.today()` (local time), preventing off-by-one errors on servers not running in UTC
- Config flow home selection now disambiguates duplicate home names with numeric suffixes (e.g. "Home (2)") so users can distinguish between homes with identical names
- `HATokenStore.load()` now handles malformed persisted data (wrong type, missing keys) gracefully instead of crashing with `TypeError` or `AttributeError`
- `normalize_temperature()` now handles non-float numeric inputs (e.g. `int`) without raising `TypeError`

### Added
- Test coverage raised from 82% to 97% (252 tests)
- **Entity category assignments (Gold tier)**: Diagnostic sensors now properly categorized
  - Battery, signal strength, online status → DIAGNOSTIC
  - Performance metrics (COP, RPM, pressures, etc.) → DIAGNOSTIC
  - Radar/ALS sensors → DIAGNOSTIC
  - WiFi/PCB diagnostics → DIAGNOSTIC
  - Primary sensors (temperature, humidity, power) remain uncategorized for dashboard prominence
- **Silver tier compliance**: Integration now meets Home Assistant Silver tier requirements
  - Smart connection state logging (log once on loss, once on restore)
  - PARALLEL_UPDATES constants to prevent overwhelming devices
  - Comprehensive documentation with troubleshooting guide
  - Enhanced configuration and installation instructions
- **Reconfigure step** in config flow to allow changing email or re-authenticating without removing integration
- **Entity translations**: All entity names now use translation_key for better internationalization support
- **Error handling improvements**: Added ConfigEntryAuthFailed exception for automatic reauth flow
- **Quality scale documentation**: Added quality_scale.yaml documenting Bronze tier compliance
- **Comprehensive error tests**: Added test_error_handling.py with tests for auth failures, stream errors, and network issues
- More specific error messages in config flow (network_error, invalid_email, otp_expired, api_error)
- README banner image (`images/banner.svg`) and top-of-page banner block
- README link to `quilt-hp-python` docs for protocol, streaming, and feature details

### Changed
- **Device naming improved** to follow Home Assistant best practices. Indoor unit devices now use their configured name (e.g., "Living Room IDU") instead of just the room name, eliminating confusion between device names and area names. Outdoor units now include serial numbers when available for better identification.
- Removed duplicate `_attr_name` settings in favor of `_attr_translation_key` for consistent i18n
- Stream error logging changed from WARNING on every error to single WARNING on loss + single INFO on restore
- Polling fallback now logs connection state transitions instead of every failure

## [0.2.0] - 2026-05-13

### Added
- Energy consumption sensors (power, accumulated energy) for indoor and outdoor units
- Schedule switch entity to enable/disable Quilt scheduling per space
- Comprehensive sensor coverage: space, IDU, ODU, QSM (radar/ALS), and Controller entities
- Controller (Quilt Dial) device with temperature sensor
- Multi-home selection step in config flow
- Brand assets (`icon.png`, `logo.png`, `icon.svg`, `logo.svg`) for HA brands API
- Docker Compose setup for local HA development and testing
- HACS validation GitHub Actions workflow (`hacs/action` + `hassfest`)

### Changed
- Integration display name renamed from "Quilt Heat Pump" to "Quilt"
- Spaces mapped to HA Areas (`suggested_area`) instead of devices; IDU is the primary device per room
- Outdoor unit linked to its indoor unit via `via_device` for correct HA device hierarchy
- ODU sensors created per IDU connection to support multi-IDU scenarios
- Upgraded minimum requirement to `quilt-hp-python>=0.3.0`
- Minimum Home Assistant version set to 2026.3.0

### Fixed
- OTP login flow: keep login task alive across config flow steps to prevent OTP rejection
- Louver angle availability check uses `louver_mode` instead of `louver_fixed_position`
- Louver angle select always returns a valid option
- Outdoor unit linking uses `space_id` relationship
- IDU device model uses `hardware_id` instead of `settings.name`
- `NotifierStream` uses `on_error` callback (replaces non-existent `on_disconnected`)
- All strict mypy and basedpyright type errors resolved

## [0.1.0] - 2025-01-01

### Added
- Initial implementation of the Quilt Heat Pump Home Assistant integration
- OTP-based config flow (email → one-time passcode)
- Climate entity for each Space (HVAC mode, setpoints, current temperature)
- Fan entity for each IndoorUnit (fan speed, oscillation)
- Light entity for each IndoorUnit LED indicator
- Select entity for louver position control
- Binary sensor entities for IndoorUnit state
- Real-time updates via `NotifierStream` gRPC bidirectional stream
- Polling fallback every 5 minutes via `DataUpdateCoordinator`
- JWT token persistence via `HATokenStore` (HA `Storage` API)
- Automatic token refresh with transparent re-login on expiry

[Unreleased]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.3.4...HEAD
[6.3.4]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.3.3...v6.3.4
[6.3.3]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.3.2...v6.3.3
[6.3.2]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.3.1...v6.3.2
[6.3.1]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.3.0...v6.3.1
[6.3.0]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.2.0...v6.3.0
[6.2.0]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.1.0...v6.2.0
[6.1.0]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.0.2...v6.1.0
[6.0.2]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.0.1...v6.0.2
[6.0.1]: https://github.com/eman/homeassistant-quilt-hp/compare/v6.0.0...v6.0.1
[6.0.0]: https://github.com/eman/homeassistant-quilt-hp/compare/v0.5.3...v6.0.0
[0.5.3]: https://github.com/eman/homeassistant-quilt-hp/compare/v0.5.2...v0.5.3
[0.5.2]: https://github.com/eman/homeassistant-quilt-hp/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/eman/homeassistant-quilt-hp/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/eman/homeassistant-quilt-hp/compare/v0.4.0...v0.5.0
[0.2.0]: https://github.com/eman/homeassistant-quilt-hp/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/eman/homeassistant-quilt-hp/releases/tag/v0.1.0
