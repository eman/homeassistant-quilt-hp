# Entities

The integration creates the entities below for each device. Entities marked
*Disabled* are off by default to reduce noise; enable them from the device or entity
page.

## Per location (home)

| Entity | Platform | Default | Notes |
|---|---|---|---|
| Schedules | `switch` | Enabled | Pauses or resumes all Quilt schedules for the home. Off = paused. |

## Per space (room) — on the IDU device

| Entity | Platform | Default |
|---|---|---|
| Climate | `climate` | Enabled |
| Space temperature | `sensor` | Enabled |
| Energy today | `sensor` | Enabled |
| Active comfort setting | `sensor` | Enabled (diagnostic) |

The climate entity supports the following HVAC modes: **Off**, **Cool**, **Heat**,
**Heat/Cool** (auto), **Fan only**, **Dry**. It also exposes an **Away** preset that
mirrors Quilt's occupancy away state — set automatically when a room is unoccupied or from
the Quilt app — and can be toggled from the thermostat. Turning Away off restores the
room's normal (Active) target; Quilt may re-enter away automatically while the room stays
unoccupied.

The **Active comfort setting** sensor reports which comfort profile Quilt's scheduler is
currently applying to the room (**Active**, **Sleep**, **Away**, **Standby**, or
**Custom**); the profile's configured name is available as its `comfort_setting_name`
attribute. It is read-only — comfort profiles are managed by Quilt's schedule, not
selected from Home Assistant.

**Energy today** is the room's energy use so far today, in kWh, from Quilt's cloud. It
refreshes about every 30 minutes, resets at midnight, and stays available while the
indoor unit is offline. It can be added to Home Assistant's Energy dashboard.

## Per Indoor Unit (IDU)

The **Fan speed** select controls the indoor unit fan: **Auto** (the HVAC system chooses
the speed) plus explicit **Quiet / Low / Medium / High / Blast** speeds. Quilt's fan has no
"off" state — it is always in one of these modes.

| Entity | Platform | Default |
|---|---|---|
| Fan speed | `select` | Enabled |
| LED | `light` | Enabled |
| Louver mode | `select` | Enabled |
| Louver angle | `select` | Enabled |
| Onboard temperature | `sensor` | Enabled |
| Humidity | `sensor` | Enabled |
| Dew point | `sensor` | Enabled |
| Presence | `binary_sensor` | Enabled |
| Occupancy (auto-away) | `binary_sensor` | Enabled |
| Inlet temperature | `sensor` | Disabled |
| Outlet temperature | `sensor` | Disabled |
| Presence level | `sensor` | Disabled |
| HVAC capacity | `sensor` | Disabled |
| HVAC power | `sensor` | Disabled |
| Module power | `sensor` | Disabled |
| LED power | `sensor` | Disabled |
| Coefficient of performance | `sensor` | Disabled |
| Outdoor unit share | `sensor` | Disabled |
| Calibrated temperature | `sensor` | Disabled |
| Coil temperature | `sensor` | Disabled |
| Gas pipe temperature | `sensor` | Disabled |
| Liquid pipe temperature | `sensor` | Disabled |
| Inlet humidity | `sensor` | Disabled |
| Radar channel 0 | `binary_sensor` | Disabled |
| Radar channel 1 | `binary_sensor` | Disabled |
| Radar phase signal | `sensor` | Disabled |
| Radar target signal | `sensor` | Disabled |
| Illuminance | `sensor` | Disabled |
| Self-test | `binary_sensor` | Enabled (diagnostic) |
| Start self-test | `button` | Disabled |
| Cancel self-test | `button` | Disabled |
| Online | `binary_sensor` | Disabled |

**Dew point** is the dew point at the unit's air inlet, computed by the unit; it is
unknown while the unit flags its reading invalid. **Outdoor unit share** is the
fraction of the outdoor unit attributed to this indoor unit (e.g. 50 % each for two
indoor units on one outdoor unit) — useful for apportioning outdoor-unit energy per
room.

### Self-test

**Start self-test** runs the indoor unit's diagnostic self-test — the Quilt app's
"Run diagnostic test". It takes up to 30 minutes (about 20 in practice, cooling then
heating), the room can't be heated or cooled meanwhile, and the results go to Quilt
(and your installer, if any), not to Home Assistant. **Cancel self-test** stops it
(the library sends the same request the Quilt app does, but cancelling hasn't been
verified against a live system yet).
Both buttons are disabled by default so the test can't be started by accident;
enable them from the device page. **Start self-test** is unavailable while a test
runs and **Cancel self-test** while none does. The **Self-test** binary sensor is
on while the unit runs any test (self-test, health check or commissioning). Other
indoor units on the same outdoor unit may wait in standby during the test, and
their **Self-test** sensor is on too.

### Presence vs occupancy

Quilt exposes room-presence data at three latencies; the entities are named so the
fast and slow signals aren't confused:

| Entity | Latency | What it is |
|---|---|---|
| **Presence** | seconds | Realtime radar presence — on while someone is in the room. Combines both radar detection channels the way the Quilt app does (on if either detects). Use this for lighting/automation triggers. |
| **Occupancy (auto-away)** | minutes | Quilt's debounced occupancy decision — the signal that drives away/return setback. Needs roughly 3 minutes of sustained presence to turn on and 20 minutes of absence to turn off (configurable per space in the Quilt app). A short walk-through won't move it. |
| **Radar channel 0 / 1** | seconds | The raw per-channel radar detections behind **Presence**, exposed as diagnostics. The two channels belong to the IDU's single radar and track each other closely; which physical measurement each represents is not documented by Quilt. |

The **Radar phase signal**, **Radar target signal**, and **Illuminance** analog
diagnostics come from a QSM telemetry block that Quilt's cloud API does not
currently populate, so they may remain unknown indefinitely. **Presence level**
reads a wire field that has only ever been observed as `0.0` (even in occupied
rooms) and whose semantics the Quilt app itself never uses — it is kept in case
a future firmware/cloud update starts feeding it.

### Temperatures

Each indoor unit device exposes three room-temperature readings; they are *not*
interchangeable:

| Entity | What it is |
|---|---|
| **Space temperature** | The authoritative room temperature — the Dial's self-heating-corrected reading, which is the exact value Quilt's control loop targets. The climate entity's current temperature uses this. |
| **Onboard temperature** | The IDU's raw onboard sensor. Reads 1–3 °C above the true room temperature (self-heating and near-ceiling placement). Useful for trend/diagnostic purposes only. |
| **Calibrated temperature** | The IDU's own corrected estimate of room temperature (closely tracks Space temperature). |

### Power and efficiency diagnostics

- **HVAC power** is total measured unit draw, not compressor-only: in standby it
  reads the ~2.3 W electronics baseline, and LED/PSU overhead also lands here.
- **Module power** is the unit's per-interval (~5 s) energy measurement converted
  to watts; it excludes the LED and reads ~2.3 W in standby.
- **Coefficient of performance** and **HVAC capacity** report a value only while
  the unit is actively heating or cooling; when idle they are unknown (the wire
  reports 0, which the integration treats as "not applicable" rather than data).

## Per Outdoor Unit (ODU)

| Entity | Platform | Default |
|---|---|---|
| Outdoor temperature | `sensor` | Enabled |
| Coil temperature | `sensor` | Disabled |
| Exhaust temperature | `sensor` | Disabled |
| Compressor frequency | `sensor` | Disabled |
| High-side pressure | `sensor` | Disabled |
| Low-side pressure | `sensor` | Disabled |

## Per Controller (Quilt Dial)

| Entity | Platform | Default |
|---|---|---|
| Temperature | `sensor` | Enabled |
| Humidity | `sensor` | Enabled |
| Illuminance | `sensor` | Enabled |
| Presence | `binary_sensor` | Enabled |
| Use Dial temperature | `switch` | Enabled (configuration) |
| Display | `binary_sensor` | Disabled |
| Power | `sensor` | Disabled |
| Screen brightness | `sensor` | Disabled |
| Encoder temperature | `sensor` | Disabled |
| SoC temperature | `sensor` | Disabled |
| Main board temperature | `sensor` | Disabled |
| Power board temperature | `sensor` | Disabled |
| Calibrated ambient | `sensor` | Disabled |
| Online | `binary_sensor` | Disabled |
| Wi-Fi signal | `sensor` | Disabled |
| Wi-Fi frequency | `sensor` | Disabled |
| Local comms health | `sensor` | Disabled |

- **Use Dial temperature** is the Quilt app's "Temperature sensor" setting: on, the
  room is controlled to the Dial's reading; off, to another sensor (normally the
  indoor unit's own). It stays available while the Dial is offline.
- **Presence** comes from the Dial's own radar, separate from the indoor unit's.
- **Humidity** is only created for Dials with a humidity sensor. A Dial that is
  offline when the integration starts gets it once it reports a reading.
- **Illuminance** is reported in whole lux.
- **Display** is on whenever the screen is awake (glance, active or in use).

## Per wireless sensor

Quilt's wireless sensors appear as their own devices, linked to the unit they're
paired with: a **Remote Sensor** paired to an indoor unit, or a **Zone Sensor**
paired to a Dial (named after the Dial when it has a name). Both create the same
entities:

| Entity | Platform | Default |
|---|---|---|
| Temperature | `sensor` | Enabled |
| Humidity | `sensor` | Enabled |
| Battery | `sensor` | Enabled (diagnostic) |
| Signal strength | `sensor` | Disabled |
