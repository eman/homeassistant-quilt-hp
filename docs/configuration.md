# Configuration

## Initial setup

1. Go to **Settings** → **Devices & services** in Home Assistant.
2. Select **Add integration** and search for **Quilt**.
3. Enter the email address of your Quilt account.
4. Check your email for a 6-digit verification code. It usually arrives within 1–2 minutes.
5. Enter the code in Home Assistant.

Codes expire after a short time. If a code is rejected, start setup again to get a new one.

If your account has **multiple homes**, you will be asked which one to add. Each home is
a separate integration entry, so run setup again and pick a different home to add the
others.

## Options

After setup, select **Configure** on the integration card:

| Option | Default | Range | Description |
|---|---|---|---|
| **Polling interval** | 5 min | 1–60 min | How often to fetch a full update from Quilt's cloud |

Device state changes normally arrive instantly over Quilt's streaming connection. The
polling interval still matters while the stream is healthy: homes and comfort settings
aren't streamed, so the integration fetches a full update whenever the last one is older
than this interval. Changes made in the Quilt app to schedules or comfort profiles can
therefore take up to one interval to appear. While the stream is down, the interval is
also how often the integration polls for device state.

## Reconfiguration

To change the email address or sign in again without removing the integration:

1. Go to **Settings** → **Devices & services** and find the Quilt integration.
2. Open the menu (**⋮**) and select **Reconfigure**.
3. Follow the sign-in steps.

## Re-authentication

If your Quilt session expires, Home Assistant shows a re-authentication notification.
Select it, then enter your email and a new verification code. Your devices and settings
stay as they are.

## Device naming

Indoor unit devices use their configured name (for example "Living Room IDU"), or
"{Room} Indoor Unit" when none is set. The room is assigned as the device's area.

## Removing the integration

1. Go to **Settings** → **Devices & services** → **Quilt**.
2. Open the entry menu (**⋮**) and select **Delete**.
3. If no other Quilt entry uses the same account, the cached authentication tokens are
   removed from Home Assistant storage automatically.

To fully sign the host out of your Quilt account, also revoke the session from the
Quilt mobile app.
