# Troubleshooting

## Setup

### "Cannot connect"

- Check that your Home Assistant host can reach the internet.
- Check that the Quilt app works on your phone, which tells you whether the Quilt cloud is up.
- Make sure outbound HTTPS (port 443) isn't blocked. The integration uses gRPC over HTTPS.
- Wait 2–3 minutes and try again.

### "Invalid passcode"

- Check that all 6 digits were entered correctly.
- Codes expire after a short time. Start setup again to get a new one.
- If the code doesn't arrive within 2 minutes, check your spam or junk folder.
- If setup times out between the email and code steps, start it again.

## After setup

### "Stream degraded" repair notification

The real-time connection dropped and couldn't reconnect yet. The integration falls back
to polling at the [configured interval](configuration.md#options), so updates are
slower but keep working. It keeps retrying and reconnects on its own once connectivity
is back, and the repair clears itself. If it doesn't clear, check your internet
connection and look for `NotifierStream` errors in the [debug log](#debug-logging).

### Entities show as "Unavailable"

- **Device offline:** check that the indoor unit has power and Wi-Fi. A Dial counts as
  offline, and its entities as unavailable, when it hasn't reported for 11 minutes. An
  idle system reports only every 5 minutes, so this allows for one missed report. Its
  **Use Dial temperature** switch stays available, so you can still switch the room away
  from it.
- **Just set up:** allow 1–2 minutes for devices to come online.
- **Cloud connection:** check that the Quilt app works on your phone.
- **Still unavailable:** reload the integration from **Devices & services**.

### Re-authentication keeps coming back

Your Quilt session has expired. Complete re-authentication from the notification. If
it keeps happening, remove and re-add the integration.

### A removed device is still listed

A Dial, indoor unit or sensor removed in the Quilt app is removed from Home Assistant
as soon as Quilt reports the deletion and a refresh confirms it. If one is left behind,
for example because it was deleted while Home Assistant was offline, delete it from
its device page or reload the integration.

### The integration won't load

1. Check **Settings** → **System** → **Logs** and search for "quilt".
2. Restart Home Assistant.
3. Remove and re-add the integration.
4. If it still fails, [report an issue](#reporting-an-issue).

## Debug logging

Add this to `configuration.yaml` and restart Home Assistant:

```yaml
logger:
  default: warning
  logs:
    custom_components.quilt_hp: debug
```

The detailed messages appear in **Settings** → **System** → **Logs** and in
`home-assistant.log` in your config directory.

## Reporting an issue

Open an issue at
[github.com/eman/homeassistant-quilt-hp/issues](https://github.com/eman/homeassistant-quilt-hp/issues)
and include:

- Your Home Assistant version
- The integration version
- The relevant log lines with [debug logging](#debug-logging) enabled
- The integration's diagnostics: on the Quilt integration card, open the menu (**⋮**)
  and select **Download diagnostics**
