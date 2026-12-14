# Automations

## Use cases

- **Room-by-room comfort** — each Quilt space is a `climate` entity with its own
  setpoints and mode, so bedrooms, offices, and living areas can follow different
  targets and schedules.
- **Presence-aware HVAC** — every indoor unit exposes a realtime radar-based
  `presence` binary sensor (seconds latency; great for lighting and security
  automations) and a debounced `occupancy (auto-away)` sensor that mirrors
  Quilt's own away/return decision (minutes latency; great for HVAC-style
  setback logic).
- **Energy tracking** — the per-room *Energy today* sensors plug directly into HA's
  Energy dashboard (add them as individual devices) and reset at local midnight.
- **Schedule control** — the per-home *Schedules* switch pauses or resumes all Quilt
  schedules at once, e.g. while on vacation or during a party.
- **Ambient signals** — the indoor unit LED is a full RGBW `light` with effects; use it
  as a subtle notification surface in rooms that have one.

## Example automations

Entity IDs below follow HA's generated names (`climate.family_room`,
`binary_sensor.family_room_occupied`, `switch.<home>_schedules`, …) — adjust to yours.

**Set back an empty room, restore it when someone returns:**

```yaml
automation:
  - alias: "Family room away setback"
    triggers:
      - trigger: state
        entity_id: binary_sensor.family_room_occupied
        to: "off"
        for: "00:30:00"
    actions:
      - action: climate.set_temperature
        target:
          entity_id: climate.family_room
        data:
          target_temp_low: 17
          target_temp_high: 27

  - alias: "Family room comfort on return"
    triggers:
      - trigger: state
        entity_id: binary_sensor.family_room_occupied
        to: "on"
    actions:
      - action: climate.set_temperature
        target:
          entity_id: climate.family_room
        data:
          target_temp_low: 20
          target_temp_high: 24
```

**Pause all Quilt schedules while nobody is home:**

```yaml
automation:
  - alias: "Pause Quilt schedules when away"
    triggers:
      - trigger: state
        entity_id: zone.home
        to: "0"
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.home_schedules
  - alias: "Resume Quilt schedules on arrival"
    triggers:
      - trigger: numeric_state
        entity_id: zone.home
        above: 0
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.home_schedules
```

**Turn the room off entirely at night, on in the morning:**

```yaml
automation:
  - alias: "Dining room off overnight"
    triggers:
      - trigger: time
        at: "23:00:00"
    actions:
      - action: climate.turn_off
        target:
          entity_id: climate.dining_room
  - alias: "Dining room on in the morning"
    triggers:
      - trigger: time
        at: "06:30:00"
    actions:
      - action: climate.turn_on
        target:
          entity_id: climate.dining_room
```

**Notify when a room's daily energy exceeds a budget:**

```yaml
automation:
  - alias: "Primary bedroom energy budget"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.primary_bedroom_energy_today
        above: 5   # kWh
    actions:
      - action: notify.mobile_app_phone
        data:
          message: >-
            Primary bedroom has used
            {{ states('sensor.primary_bedroom_energy_today') }} kWh today.
```

**Use the indoor unit LED as a doorbell flash:**

```yaml
automation:
  - alias: "Flash family room LED on doorbell"
    triggers:
      - trigger: state
        entity_id: binary_sensor.doorbell
        to: "on"
    actions:
      - action: light.turn_on
        target:
          entity_id: light.family_room_led
        data:
          rgbw_color: [255, 120, 0, 0]
          brightness: 255
          effect: sparkle_fade
      - delay: "00:00:10"
      - action: light.turn_off
        target:
          entity_id: light.family_room_led
```

