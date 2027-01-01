"""Tests for QuiltCoordinator."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from quilt_hp._proto import quilt_hds_pb2
from quilt_hp.exceptions import QuiltAuthError, QuiltConnectionError, QuiltError
from quilt_hp.models.actions import ActionOutcome
from quilt_hp.models.controller import Controller
from quilt_hp.models.enums import (
    ActionResult,
    ComfortSettingType,
    HVACMode as QHVACMode,
    IndoorUnitTestMode,
    RemoteSensorControlMode,
)
from quilt_hp.models.system import SystemSnapshot

from custom_components.quilt_hp.const import DOMAIN
from custom_components.quilt_hp.coordinator import SELF_TEST_PENDING_S, QuiltCoordinator
from custom_components.quilt_hp.registry import async_remove_deleted

from .conftest import (
    get_stream_callback,
    make_comfort_setting,
    make_controller,
    make_entry_mock,
    make_idu,
    make_location,
    make_snapshot,
    make_space,
    register_device,
)

# ── Setup / shutdown ──────────────────────────────────────────────────────────


async def test_async_setup_fetches_snapshot_and_starts_stream(
    hass: HomeAssistant, mock_client
) -> None:
    """async_setup should login, fetch snapshot, build indexes, start stream."""
    client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.login.assert_awaited_once()
    client.get_snapshot.assert_awaited_once()
    stream.start.assert_awaited_once()
    assert coordinator.data is not None
    assert coordinator.client is client
    assert "space-001" in coordinator.spaces_by_id
    assert "idu-001" in coordinator.idu_by_id
    assert coordinator.first_idu_id_by_space_id["space-001"] == "idu-001"


async def test_async_setup_registers_all_stream_handlers(
    hass: HomeAssistant, mock_client
) -> None:
    """Every per-entity handler plus on_error/on_connected must be registered."""
    _client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    for name in (
        "on_space_update",
        "on_indoor_unit_update",
        "on_outdoor_unit_update",
        "on_controller_update",
        "on_qsm_update",
        "on_remote_sensor_update",
        "on_controller_remote_sensor_update",
        "on_error",
        "on_connected",
    ):
        assert getattr(stream, name).call_count == 1, name


async def test_async_setup_closes_client_on_failure(
    hass: HomeAssistant, mock_client
) -> None:
    """A failing setup step must close the gRPC client."""
    client, _stream = mock_client
    client.get_snapshot = AsyncMock(side_effect=Exception("snapshot failed"))

    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    with pytest.raises(Exception, match="snapshot failed"):
        await coordinator.async_setup()

    client.__aexit__.assert_awaited()


async def test_async_setup_closes_client_on_login_failure(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    client.login = AsyncMock(side_effect=QuiltError("login failed"))

    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    with pytest.raises(QuiltError):
        await coordinator.async_setup()

    client.__aexit__.assert_awaited()


async def test_async_setup_closes_client_on_cancellation(
    hass: HomeAssistant, mock_client
) -> None:
    """CancelledError (setup timeout) must still close the client."""
    client, stream = mock_client
    stream.start = AsyncMock(side_effect=asyncio.CancelledError)

    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    with pytest.raises(asyncio.CancelledError):
        await coordinator.async_setup()

    client.__aexit__.assert_awaited()


async def test_async_shutdown_stops_stream_and_closes_client(
    hass: HomeAssistant, mock_client
) -> None:
    client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    with patch(
        "custom_components.quilt_hp.coordinator.async_delete_issue"
    ) as mock_delete:
        await coordinator.async_shutdown()

    stream.stop.assert_awaited_once()
    client.__aexit__.assert_awaited()
    mock_delete.assert_called_once()


# ── Properties and indexes ────────────────────────────────────────────────────


async def test_is_streaming(hass: HomeAssistant, mock_client) -> None:
    _client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    assert not coordinator.is_streaming
    await coordinator.async_setup()
    assert coordinator.is_streaming
    stream.is_connected = False
    assert not coordinator.is_streaming


async def test_comfort_settings_indexed(hass: HomeAssistant, mock_client) -> None:
    client, _stream = mock_client
    cs = make_comfort_setting()
    client.get_snapshot = AsyncMock(return_value=make_snapshot(comfort_settings=[cs]))
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    assert coordinator.cs_by_id[cs.id] is cs
    assert cs in coordinator.cs_by_space_id[cs.space_id]


# ── Stream push handling ──────────────────────────────────────────────────────


async def test_stream_space_update_applies_to_snapshot(
    hass: HomeAssistant, mock_client
) -> None:
    """A pushed Space must be merged into the snapshot and re-indexed."""
    _client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    handler = get_stream_callback(stream, "on_space_update")
    handler(make_space(ambient_temp_c=25.0))

    assert coordinator.spaces_by_id["space-001"].state.ambient_temperature_c == 25.0


async def test_room_leaves_away_when_header_date_goes_backwards(
    hass: HomeAssistant, mock_client
) -> None:
    """A room returning from Away can come with a header date from long before."""
    now = dt_util.utcnow()
    away = make_space(hvac_mode=QHVACMode.AUTO)
    away.controls.comfort_setting_id = "cs-away"
    away.controls_written_at = away.controls_updated_at = now - timedelta(hours=6)
    away.active_comfort_setting_type = ComfortSettingType.AWAY
    client, stream = mock_client
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(
            spaces=[away],
            comfort_settings=[
                make_comfort_setting(),
                make_comfort_setting(cs_id="cs-away", cs_type=ComfortSettingType.AWAY),
            ],
        )
    )
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    assert coordinator.spaces_by_id["space-001"].is_away

    back = make_space(hvac_mode=QHVACMode.HEAT)
    back.controls_written_at = now - timedelta(days=400)
    back.controls_updated_at = now - timedelta(minutes=1)
    get_stream_callback(stream, "on_space_update")(back)

    space = coordinator.spaces_by_id["space-001"]
    assert space.controls.hvac_mode is QHVACMode.HEAT
    assert not space.is_away


async def test_stream_idu_update_applies_to_snapshot(
    hass: HomeAssistant, mock_client
) -> None:
    from quilt_hp.models.enums import FanSpeed

    _client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    handler = get_stream_callback(stream, "on_indoor_unit_update")
    handler(make_idu(fan_speed=FanSpeed.MEDIUM))

    assert coordinator.idu_by_id["idu-001"].controls.fan_speed == FanSpeed.MEDIUM


async def test_stream_push_notifies_listeners(hass: HomeAssistant, mock_client) -> None:
    _client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    calls: list[bool] = []
    unsub = coordinator.async_add_listener(lambda: calls.append(True))

    handler = get_stream_callback(stream, "on_space_update")
    handler(make_space())
    unsub()

    assert calls


async def test_stream_delete_removes_object_and_reindexes(
    hass: HomeAssistant, mock_client
) -> None:
    """A deleted object leaves the snapshot and the indexes, and stays gone."""
    from quilt_hp.models.enums import FanSpeed

    client, stream = mock_client
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(
            indoor_units=[make_idu(), make_idu(idu_id="idu-002")]
        )
    )
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    calls: list[bool] = []
    unsub = coordinator.async_add_listener(lambda: calls.append(True))
    get_stream_callback(stream, "on_delete")("indoor_unit", "idu-002")
    unsub()

    assert calls
    assert "idu-002" not in coordinator.idu_by_id
    assert "idu-001" in coordinator.idu_by_id

    # An update already in flight for the deleted unit must not re-add it.
    handler = get_stream_callback(stream, "on_indoor_unit_update")
    handler(make_idu(idu_id="idu-002", fan_speed=FanSpeed.MEDIUM))
    assert "idu-002" not in coordinator.idu_by_id


async def test_stream_delete_of_unknown_object_does_not_notify(
    hass: HomeAssistant, mock_client
) -> None:
    _client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    calls: list[bool] = []
    unsub = coordinator.async_add_listener(lambda: calls.append(True))
    get_stream_callback(stream, "on_delete")("controller", "ctrl-missing")
    unsub()

    assert not calls


async def test_stream_preset_and_location_updates_reach_entities(
    hass: HomeAssistant, mock_client
) -> None:
    """Preset and location changes stream in without waiting for a poll."""
    client, stream = mock_client
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(comfort_settings=[make_comfort_setting()])
    )
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    get_stream_callback(stream, "on_comfort_setting_update")(
        make_comfort_setting(heat_setpoint_c=19.0)
    )
    get_stream_callback(stream, "on_location_update")(
        make_location(schedule_paused=True)
    )

    assert coordinator.cs_by_id["cs-001"].heating_setpoint_c == 19.0
    assert coordinator.location_by_id["loc-001"].schedule_paused is True


def test_deleted_kinds_match_the_library() -> None:
    """Every kind the stream can delete is looked up in the right list."""
    from quilt_hp.models import system

    from custom_components.quilt_hp import coordinator

    assert coordinator._SNAPSHOT_ATTR_BY_KIND == system._SNAPSHOT_LISTS


# ── Stream error / reconnect handling ─────────────────────────────────────────


async def test_stream_error_creates_issue_and_schedules_restart(
    hass: HomeAssistant, mock_client
) -> None:
    """Stream death must raise a repair issue immediately and schedule a restart."""
    _client, stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()

    on_error = get_stream_callback(stream, "on_error")
    with patch(
        "custom_components.quilt_hp.coordinator.async_create_issue"
    ) as mock_create:
        on_error(Exception("boom"))

    assert coordinator.stream_death_count == 1
    mock_create.assert_called_once()
    assert mock_create.call_args.kwargs["translation_placeholders"] == {"interval": "5"}
    assert "quilt_hp-stream-restart" in entry.created_task_names


async def test_stream_connected_resets_death_count_and_deletes_issue(
    hass: HomeAssistant, mock_client
) -> None:
    _client, stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()

    on_error = get_stream_callback(stream, "on_error")
    on_connected = get_stream_callback(stream, "on_connected")

    with patch("custom_components.quilt_hp.coordinator.async_create_issue"):
        on_error(Exception("boom"))
    assert coordinator.stream_death_count == 1

    with patch(
        "custom_components.quilt_hp.coordinator.async_delete_issue"
    ) as mock_delete:
        on_connected()

    assert coordinator.stream_death_count == 0
    mock_delete.assert_called_once()


async def test_reconnect_schedules_full_refresh_but_first_connect_does_not(
    hass: HomeAssistant, mock_client
) -> None:
    _client, stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()

    on_connected = get_stream_callback(stream, "on_connected")

    on_connected()  # first connect — no gap to close
    assert "quilt_hp-reconnect-refresh" not in entry.created_task_names

    on_connected()  # reconnect — events may have been lost
    assert "quilt_hp-reconnect-refresh" in entry.created_task_names


async def test_reconnect_full_refresh_fetches_snapshot(
    hass: HomeAssistant, mock_client
) -> None:
    """The reconnect refresh must actually re-fetch the snapshot."""
    client, stream = mock_client
    entry = make_entry_mock(hass)  # actually run background tasks
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()

    on_connected = get_stream_callback(stream, "on_connected")
    client.get_snapshot.reset_mock()

    on_connected()
    on_connected()
    await hass.async_block_till_done()

    client.get_snapshot.assert_awaited_once()


async def test_full_refresh_inflight_guard(hass: HomeAssistant, mock_client) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.get_snapshot.reset_mock()
    coordinator._full_refresh_inflight = True
    await coordinator._async_full_refresh()
    client.get_snapshot.assert_not_awaited()


async def test_restart_stream_with_backoff_restarts(
    hass: HomeAssistant, mock_client
) -> None:
    """A restart fetches a fresh snapshot, then replaces the dead stream."""
    client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    stream.start.reset_mock()
    client.get_snapshot.reset_mock()

    with patch("custom_components.quilt_hp.coordinator.asyncio.sleep", AsyncMock()):
        await coordinator._restart_stream_with_backoff()

    client.get_snapshot.assert_awaited_once()
    stream.stop.assert_awaited_once()
    stream.start.assert_awaited_once()


async def test_restart_stream_auth_failure_starts_reauth(
    hass: HomeAssistant, mock_client
) -> None:
    """A rejected refresh token starts reauth and never reconnects the stream."""
    client, stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    stream.start.reset_mock()

    client.get_snapshot.side_effect = QuiltAuthError("token rejected")
    client.login.side_effect = QuiltAuthError("refresh token revoked")
    with patch("custom_components.quilt_hp.coordinator.asyncio.sleep", AsyncMock()):
        await coordinator._restart_stream_with_backoff()

    entry.async_start_reauth.assert_called_once_with(hass)
    stream.start.assert_not_awaited()


async def test_restart_stream_transient_failure_backs_off(
    hass: HomeAssistant, mock_client
) -> None:
    """A non-auth failure retries with a doubling delay, then reconnects."""
    client, stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    stream.start.reset_mock()

    snapshot = client.get_snapshot.return_value
    client.get_snapshot.side_effect = [QuiltError("unavailable"), snapshot]
    sleep = AsyncMock()
    with patch("custom_components.quilt_hp.coordinator.asyncio.sleep", sleep):
        await coordinator._restart_stream_with_backoff()

    assert [c.args[0] for c in sleep.await_args_list] == [30.0, 60.0]
    stream.start.assert_awaited_once()
    entry.async_start_reauth.assert_not_called()


async def test_restart_backoff_escalates_across_deaths(
    hass: HomeAssistant, mock_client
) -> None:
    """start() returning is not proof of health: repeated restarts escalate.

    A stream that dies again right after each restart must not retry every
    30 s forever.
    """
    _client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    sleep = AsyncMock()
    with patch("custom_components.quilt_hp.coordinator.asyncio.sleep", sleep):
        for _ in range(6):
            await coordinator._restart_stream_with_backoff()

    assert [c.args[0] for c in sleep.await_args_list] == [
        30.0,
        60.0,
        120.0,
        240.0,
        480.0,
        600.0,
    ]


def _die_after(coordinator, stream, *, uptime_s: float) -> None:
    """Fire on_connected, then on_error *uptime_s* later."""
    on_connected = get_stream_callback(stream, "on_connected")
    on_error = get_stream_callback(stream, "on_error")
    with (
        patch("custom_components.quilt_hp.coordinator.async_create_issue"),
        patch("custom_components.quilt_hp.coordinator.async_delete_issue"),
        patch(
            "custom_components.quilt_hp.coordinator.time.monotonic",
            side_effect=[1000.0, 1000.0 + uptime_s],
        ),
    ):
        on_connected()
        on_error(Exception("UNAUTHENTICATED"))


async def test_restart_backoff_not_reset_by_connect_then_immediate_failure(
    hass: HomeAssistant, mock_client
) -> None:
    """A stream rejected right after connecting keeps the escalated delay.

    on_connected fires before the server has accepted Subscribe.
    """
    _client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    coordinator._stream_restart_delay = 240.0

    _die_after(coordinator, stream, uptime_s=1.0)

    assert coordinator._stream_restart_delay == 240.0


async def test_restart_backoff_reset_after_healthy_connection(
    hass: HomeAssistant, mock_client
) -> None:
    """A stream that stayed up before dying starts over at the initial delay."""
    _client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    coordinator._stream_restart_delay = 240.0

    _die_after(coordinator, stream, uptime_s=30.0)

    assert coordinator._stream_restart_delay == 30.0


async def test_restart_backoff_reset_after_long_session_with_reconnects(
    hass: HomeAssistant, mock_client
) -> None:
    """Uptime counts from the first connect, not the library's last reconnect.

    A dead login usually surfaces right after an internal reconnect, so a
    session that was healthy for hours must still reset the delay.
    """
    _client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    coordinator._stream_restart_delay = 240.0
    on_connected = get_stream_callback(stream, "on_connected")
    on_error = get_stream_callback(stream, "on_error")

    with (
        patch("custom_components.quilt_hp.coordinator.async_create_issue"),
        patch("custom_components.quilt_hp.coordinator.async_delete_issue"),
        patch(
            "custom_components.quilt_hp.coordinator.time.monotonic",
            side_effect=[1000.0, 9000.0, 9001.0],
        ),
    ):
        on_connected()  # session starts
        on_connected()  # library reconnects hours later
        on_error(Exception("UNAUTHENTICATED"))  # rejected 1 s after reconnect

    assert coordinator._stream_restart_delay == 30.0


# ── Auth retry ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "login_error",
    [
        QuiltConnectionError("Quilt sign-in service busy [TooManyRequestsException]"),
        QuiltConnectionError("Could not reach the Quilt sign-in service"),
        QuiltError("connection reset"),
    ],
)
async def test_auth_retry_transient_login_failure_does_not_reauth(
    hass: HomeAssistant, mock_client, login_error
) -> None:
    """Throttling or an outage during re-login is not a credential verdict."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.login = AsyncMock(side_effect=login_error)
    with pytest.raises(QuiltError) as excinfo:
        await coordinator._with_auth_retry(
            AsyncMock(side_effect=QuiltAuthError("expired"))
        )
    assert excinfo.value is login_error


async def test_auth_retry_rejected_refresh_token_reauths(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.login = AsyncMock(
        side_effect=QuiltAuthError("Token refresh failed [NotAuthorizedException]: x")
    )
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._with_auth_retry(
            AsyncMock(side_effect=QuiltAuthError("expired"))
        )


async def test_restart_stream_transient_auth_failure_keeps_retrying(
    hass: HomeAssistant, mock_client
) -> None:
    """Cognito throttling during a restart backs off instead of forcing reauth."""
    client, stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    stream.start.reset_mock()

    snapshot = client.get_snapshot.return_value
    client.get_snapshot.side_effect = [QuiltAuthError("expired"), snapshot]
    client.login = AsyncMock(side_effect=QuiltConnectionError("busy"))
    sleep = AsyncMock()
    with patch("custom_components.quilt_hp.coordinator.asyncio.sleep", sleep):
        await coordinator._restart_stream_with_backoff()

    entry.async_start_reauth.assert_not_called()
    assert [c.args[0] for c in sleep.await_args_list] == [30.0, 60.0]
    stream.start.assert_awaited_once()


async def test_set_indoor_unit_applies_result_to_snapshot(
    hass: HomeAssistant, mock_client
) -> None:
    """The write result is merged into the snapshot so entities update at once."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    updated = make_idu(led_color_code=0x11223344)
    client.set_indoor_unit = AsyncMock(return_value=updated)

    await coordinator.async_set_indoor_unit(make_idu(), led_brightness=1.0)

    assert coordinator.idu_by_id["idu-001"].controls.led_color_code == 0x11223344


async def test_set_space_applies_result_to_snapshot(
    hass: HomeAssistant, mock_client
) -> None:
    """The write result is merged into the snapshot so entities update at once."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    updated = make_space(ambient_temp_c=25.0)
    client.set_space = AsyncMock(return_value=updated)

    await coordinator.async_set_space(make_space(), mode=None)

    assert coordinator.spaces_by_id["space-001"].state.ambient_temperature_c == 25.0


async def test_apply_space_mode_applies_fetched_room(
    hass: HomeAssistant, mock_client
) -> None:
    """apply_mode targets the room, then the fetched room updates the snapshot."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.apply_mode = AsyncMock(
        return_value=ActionOutcome(result=ActionResult.SUCCESS)
    )
    client.get_space = AsyncMock(return_value=make_space(hvac_mode=QHVACMode.COOL))

    await coordinator.async_apply_space_mode("space-001", QHVACMode.COOL)

    client.apply_mode.assert_awaited_once_with(
        QHVACMode.COOL, rooms=["space-001"], system_id=None
    )
    client.set_space.assert_not_awaited()
    assert coordinator.spaces_by_id["space-001"].controls.hvac_mode == QHVACMode.COOL


async def test_apply_space_temperatures_updates_room_and_preset(
    hass: HomeAssistant, mock_client
) -> None:
    """The room and its preset are both refreshed: leaving Away sends the preset."""
    client, _stream = mock_client
    room = make_space(heat_setpoint_c=20.0)
    preset_id = room.controls.comfort_setting_id
    client.get_snapshot.return_value = make_snapshot(
        spaces=[room],
        comfort_settings=[make_comfort_setting(cs_id=preset_id, heat_setpoint_c=20.0)],
    )
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.apply_temperatures = AsyncMock(
        return_value=ActionOutcome(result=ActionResult.SUCCESS)
    )
    client.get_space = AsyncMock(return_value=make_space(heat_setpoint_c=22.0))
    client.get_comfort_setting = AsyncMock(
        return_value=make_comfort_setting(cs_id=preset_id, heat_setpoint_c=22.0)
    )

    await coordinator.async_apply_space_temperatures(
        "space-001", heat_c=22.0, cool_c=None
    )

    client.apply_temperatures.assert_awaited_once_with(
        heat_c=22.0, cool_c=None, rooms=["space-001"], system_id=None
    )
    client.get_comfort_setting.assert_awaited_once_with(preset_id)
    client.set_space.assert_not_awaited()
    assert coordinator.spaces_by_id["space-001"].controls.heating_setpoint_c == 22.0
    assert coordinator.cs_by_id[preset_id].heating_setpoint_c == 22.0


async def test_apply_space_mode_failed_outcome_raises(
    hass: HomeAssistant, mock_client
) -> None:
    """A rejected action raises HomeAssistantError and fetches nothing."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.apply_mode = AsyncMock(
        return_value=ActionOutcome(
            result=ActionResult.FAILED, failure_reason="room offline"
        )
    )

    with pytest.raises(HomeAssistantError, match="room offline"):
        await coordinator.async_apply_space_mode("space-001", QHVACMode.HEAT)
    client.get_space.assert_not_awaited()


async def test_auth_retry_success_after_relogin(
    hass: HomeAssistant, mock_client
) -> None:
    """First op raises QuiltAuthError, re-login succeeds, retry returns value."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    idu = make_idu()
    client.login.reset_mock()
    client.set_indoor_unit = AsyncMock(side_effect=[QuiltAuthError("expired"), idu])

    result = await coordinator.async_set_indoor_unit(idu, led_brightness=1.0)

    assert result is idu
    assert client.set_indoor_unit.await_count == 2
    client.login.assert_awaited_once()


async def test_auth_retry_login_failure_raises_config_entry_auth_failed(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.set_indoor_unit = AsyncMock(side_effect=QuiltAuthError("expired"))
    client.login = AsyncMock(side_effect=QuiltAuthError("re-login failed"))

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator.async_set_indoor_unit(make_idu(), led_brightness=1.0)


async def test_auth_retry_second_auth_error_raises_config_entry_auth_failed(
    hass: HomeAssistant, mock_client
) -> None:
    """If the retried op is still unauthenticated, reauth must be triggered."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.set_indoor_unit = AsyncMock(side_effect=QuiltAuthError("still expired"))

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator.async_set_indoor_unit(make_idu(), led_brightness=1.0)

    assert client.set_indoor_unit.await_count == 2


async def test_auth_retry_does_not_string_match_other_quilt_errors(
    hass: HomeAssistant, mock_client
) -> None:
    """A non-auth QuiltError must not trigger a re-login."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.login.reset_mock()
    client.set_space = AsyncMock(side_effect=QuiltError("Jwt is expired"))

    with pytest.raises(HomeAssistantError):
        await coordinator.async_set_space(make_space(), mode=None)

    client.login.assert_not_awaited()


# ── Writes ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("error", [QuiltError("bad request"), ValueError("8-40 °C")])
async def test_write_wraps_library_errors_in_home_assistant_error(
    hass: HomeAssistant, mock_client, error: Exception
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    space = make_space()
    client.set_space = AsyncMock(side_effect=error)

    with pytest.raises(HomeAssistantError, match="Quilt command failed") as excinfo:
        await coordinator.async_set_space(space, mode=space.controls.hvac_mode)
    assert not isinstance(excinfo.value, ConfigEntryAuthFailed)


async def test_set_schedule_execution_calls_client(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    await coordinator.async_set_schedule_execution(paused=True)
    client.set_schedule_execution.assert_awaited_once_with(paused=True)


# ── Polling fallback ──────────────────────────────────────────────────────────


async def test_poll_rebuilds_indexes(hass: HomeAssistant, mock_client) -> None:
    """Regression: the poll path must rebuild the indexed lookups.

    HA assigns coordinator.data directly from _async_update_data's return
    value, bypassing async_set_updated_data — if the indexes are not rebuilt
    there, entities keep rendering the pre-poll snapshot forever.
    """
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    new_space = make_space(space_id="space-002", ambient_temp_c=30.0)
    new_idu = make_idu(idu_id="idu-002", space_id="space-002")
    client.get_snapshot.return_value = make_snapshot(
        spaces=[new_space], indoor_units=[new_idu]
    )

    result = await coordinator._async_update_data()

    client.invalidate_snapshot.assert_called()
    assert result is client.get_snapshot.return_value
    assert "space-002" in coordinator.spaces_by_id
    assert "space-001" not in coordinator.spaces_by_id
    assert "idu-002" in coordinator.idu_by_id
    assert coordinator.first_idu_id_by_space_id == {"space-002": "idu-002"}


async def test_poll_keeps_report_streamed_during_energy_fetch(
    hass: HomeAssistant, mock_client
) -> None:
    """A report that arrives while the poll fetches energy must survive it."""
    client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.get_snapshot.return_value = make_snapshot()
    streamed = make_idu()
    streamed.state.ambient_temperature_c = 25.0

    async def _get_energy(*_args: object, **_kwargs: object) -> list[object]:
        get_stream_callback(stream, "on_indoor_unit_update")(streamed)
        return []

    client.get_energy = AsyncMock(side_effect=_get_energy)
    coordinator._energy_last_attempt = None  # make the energy fetch due

    result = await coordinator._async_update_data()

    client.get_energy.assert_awaited_once()
    assert result.indoor_units[0].state.ambient_temperature_c == 25.0
    assert coordinator.idu_by_id["idu-001"] is result.indoor_units[0]


async def test_poll_keeps_offline_dial_returning_during_energy_fetch(
    hass: HomeAssistant, mock_client
) -> None:
    """A Dial the poll saw as offline comes back while energy is fetched."""
    client, stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    offline = _dial_update(with_state=True)
    client.get_snapshot.return_value = make_snapshot(controllers=[offline])

    async def _get_energy(*_args: object, **_kwargs: object) -> list[object]:
        assert coordinator.ctrl_by_id["ctrl-001"].is_online is False
        get_stream_callback(stream, "on_controller_update")(make_controller())
        return []

    client.get_energy = AsyncMock(side_effect=_get_energy)
    coordinator._energy_last_attempt = None  # make the energy fetch due

    result = await coordinator._async_update_data()

    client.get_energy.assert_awaited_once()
    assert result.controllers[0].is_online is True
    assert coordinator.ctrl_by_id["ctrl-001"].is_online is True


@pytest.mark.parametrize("reports_during_fetch", [True, False])
async def test_poll_keeps_devices_that_report_during_fetch(
    hass: HomeAssistant, mock_client, reports_during_fetch
) -> None:
    """An offline state fetched just before a device came back is not published."""
    client, stream = mock_client

    def _offline(brightness: float = 0.8) -> SystemSnapshot:
        return make_snapshot(
            indoor_units=[make_idu(online=False, led_brightness=brightness)],
            controllers=[_dial_update(with_state=True)],
        )

    client.get_snapshot = AsyncMock(return_value=_offline())
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    async def _get_snapshot(**_kwargs: object) -> SystemSnapshot:
        if reports_during_fetch:
            get_stream_callback(stream, "on_indoor_unit_update")(make_idu())
            get_stream_callback(stream, "on_controller_update")(make_controller())
        return _offline(brightness=0.3)

    client.get_snapshot = AsyncMock(side_effect=_get_snapshot)

    result = await coordinator._async_update_data()

    client.get_snapshot.assert_awaited_once()
    idu, dial = result.indoor_units[0], result.controllers[0]
    assert idu.is_online is reports_during_fetch
    assert dial.is_online is reports_during_fetch
    assert idu.controls.led_brightness == 0.3  # settings come from the poll
    assert dial.state_empty is not reports_during_fetch
    if reports_during_fetch:
        assert idu.state.ambient_temperature_c == 21.5
        assert dial.ambient_temperature_c == 22.0


async def test_poll_ignores_reports_from_before_an_auth_retry(
    hass: HomeAssistant, mock_client
) -> None:
    """Only a report during the fetch that succeeded outranks its offline state."""
    client, stream = mock_client
    offline = make_snapshot(indoor_units=[make_idu(online=False)])
    client.get_snapshot = AsyncMock(return_value=offline)
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    async def _login(*_args: object, **_kwargs: object) -> None:
        get_stream_callback(stream, "on_indoor_unit_update")(make_idu())

    client.login = AsyncMock(side_effect=_login)
    client.get_snapshot = AsyncMock(
        side_effect=[
            QuiltAuthError("expired"),
            make_snapshot(indoor_units=[make_idu(online=False)]),
        ]
    )

    result = await coordinator._async_update_data()

    client.login.assert_awaited_once()
    assert result.indoor_units[0].is_online is False


async def test_poll_keeps_device_offline_if_last_report_predates_fetch(
    hass: HomeAssistant, mock_client
) -> None:
    """A device that went offline since its last report is shown as offline."""
    client, _stream = mock_client
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(
            indoor_units=[make_idu()], controllers=[make_controller()]
        )
    )
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(
            indoor_units=[make_idu(online=False)],
            controllers=[_dial_update(with_state=True)],
        )
    )

    result = await coordinator._async_update_data()

    assert result.indoor_units[0].is_online is False
    assert result.controllers[0].is_online is False


async def test_poll_failure_raises_update_failed(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    assert coordinator._was_available

    client.get_snapshot.side_effect = Exception("network error")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert not coordinator._was_available


async def test_failed_poll_retries_back_off_to_the_interval(
    hass: HomeAssistant, mock_client
) -> None:
    """Retries come after 10, 20, 40… s, then at the poll interval, and reset."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    coordinator.update_interval = timedelta(minutes=5)

    async def _delays(count: int) -> list[float | None]:
        client.get_snapshot.side_effect = Exception("network error")
        delays: list[float | None] = []
        for _ in range(count):
            with pytest.raises(UpdateFailed) as failed:
                await coordinator._async_update_data()
            coordinator.last_update_success = False
            delays.append(failed.value.retry_after)
        return delays

    assert await _delays(7) == [10.0, 20.0, 40.0, 80.0, 160.0, None, None]

    # A streamed update succeeds: the next failure starts over.
    coordinator.async_set_updated_data(coordinator.data)
    assert await _delays(2) == [10.0, 20.0]


async def test_poll_recovery_marks_available_again(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    coordinator._was_available = False
    new_snapshot = make_snapshot()
    client.get_snapshot.return_value = new_snapshot

    result = await coordinator._async_update_data()
    assert result is new_snapshot
    assert coordinator._was_available


async def test_poll_auth_failure_propagates_config_entry_auth_failed(
    hass: HomeAssistant, mock_client
) -> None:
    """ConfigEntryAuthFailed must NOT be wrapped in UpdateFailed."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    client.get_snapshot.side_effect = QuiltAuthError("expired")
    client.login = AsyncMock(side_effect=QuiltAuthError("re-login failed"))

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_poll_detects_dead_stream_and_schedules_restart(
    hass: HomeAssistant, mock_client
) -> None:
    _client, stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()

    stream.stream_state = "stopped"
    await coordinator._async_update_data()

    assert "quilt_hp-stream-restart" in entry.created_task_names


@pytest.mark.parametrize(("uptime_s", "expected_delay"), [(600.0, 30.0), (1.0, 240.0)])
async def test_poll_restart_after_clean_end_settles_uptime(
    hass: HomeAssistant, mock_client, uptime_s, expected_delay
) -> None:
    """A poll-triggered restart after a clean end settles the stream's uptime.

    A cleanly ended stream fires no on_error, yet back-off must still reset
    after a healthy session, and the timestamp must clear so the replacement
    stream is measured afresh.
    """
    _client, stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    coordinator._stream_restart_delay = 240.0
    on_connected = get_stream_callback(stream, "on_connected")

    with (
        patch("custom_components.quilt_hp.coordinator.async_delete_issue"),
        patch(
            "custom_components.quilt_hp.coordinator.time.monotonic",
            side_effect=[1000.0, 1000.0 + uptime_s],
        ),
    ):
        on_connected()
        stream.stream_state = "stopped"
        await coordinator._async_update_data()

    assert "quilt_hp-stream-restart" in entry.created_task_names
    assert coordinator._stream_restart_delay == expected_delay
    assert coordinator._stream_connected_at is None


async def test_poll_updates_last_full_fetch(hass: HomeAssistant, mock_client) -> None:
    _client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    before = coordinator._last_full_fetch
    await coordinator._async_update_data()
    assert coordinator._last_full_fetch is not None
    assert coordinator._last_full_fetch >= before


# ── Energy ────────────────────────────────────────────────────────────────────


async def test_energy_fetch_success_uses_start_of_local_day(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    coordinator._energy_last_attempt = None
    metric = SimpleNamespace(space_id="space-001", total_kwh=1.5)
    client.get_energy = AsyncMock(return_value=[metric])

    await coordinator._async_update_energy()

    expected_start = dt_util.start_of_local_day()
    assert coordinator.energy_by_space_id["space-001"] == 1.5
    assert coordinator.energy_last_reset == expected_start
    assert client.get_energy.call_args[0][0] == expected_start


async def test_energy_rate_limited_on_recent_attempt(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    coordinator._energy_last_attempt = dt_util.utcnow()
    client.get_energy.reset_mock()

    await coordinator._async_update_energy()
    client.get_energy.assert_not_called()


async def test_energy_inflight_guard_prevents_concurrent_fetch(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    coordinator._energy_last_attempt = None
    coordinator._energy_fetch_inflight = True
    client.get_energy.reset_mock()

    await coordinator._async_update_energy()
    client.get_energy.assert_not_called()


async def test_energy_failure_advances_attempt_time(
    hass: HomeAssistant, mock_client
) -> None:
    """A failing energy endpoint must not be hammered on every push."""
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    coordinator._energy_last_attempt = None
    client.get_energy = AsyncMock(side_effect=Exception("energy down"))

    await coordinator._async_update_energy()  # swallowed, logged
    assert coordinator._energy_last_attempt is not None
    assert not coordinator._energy_fetch_inflight

    await coordinator._async_update_energy()  # rate-limited now
    assert client.get_energy.await_count == 1


async def test_energy_auth_failure_raises_and_clears_inflight(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    coordinator._energy_last_attempt = None
    client.get_energy = AsyncMock(side_effect=QuiltAuthError("expired"))
    client.login = AsyncMock(side_effect=QuiltAuthError("re-login failed"))

    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_energy()
    assert not coordinator._energy_fetch_inflight


async def test_stream_push_triggers_energy_refresh_when_due(
    hass: HomeAssistant, mock_client
) -> None:
    client, stream = mock_client
    entry = make_entry_mock(hass)  # actually run background tasks
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()

    coordinator._energy_last_attempt = dt_util.utcnow() - timedelta(hours=1)
    metric = SimpleNamespace(space_id="space-001", total_kwh=2.5)
    client.get_energy = AsyncMock(return_value=[metric])

    handler = get_stream_callback(stream, "on_space_update")
    handler(make_space())
    await hass.async_block_till_done()

    client.get_energy.assert_awaited_once()
    assert coordinator.energy_by_space_id["space-001"] == 2.5


async def test_stream_push_skips_energy_when_not_due(
    hass: HomeAssistant, mock_client
) -> None:
    client, stream = mock_client
    entry = make_entry_mock(hass)
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()

    client.get_energy.reset_mock()

    handler = get_stream_callback(stream, "on_space_update")
    handler(make_space())
    await hass.async_block_till_done()

    client.get_energy.assert_not_awaited()


async def test_stream_push_schedules_refresh_for_stale_snapshot(
    hass: HomeAssistant, mock_client
) -> None:
    _client, stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()

    coordinator._last_full_fetch = dt_util.utcnow() - timedelta(minutes=30)

    handler = get_stream_callback(stream, "on_space_update")
    handler(make_space())

    assert "quilt_hp-stale-snapshot-refresh" in entry.created_task_names


async def test_energy_notify_auth_failure_starts_reauth(
    hass: HomeAssistant, mock_client
) -> None:
    _client, _stream = mock_client
    entry = make_entry_mock()
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()

    coordinator._async_update_energy = AsyncMock(side_effect=ConfigEntryAuthFailed)
    await coordinator._update_energy_and_notify()

    entry.async_start_reauth.assert_called_once_with(hass)


async def test_set_controller_applies_result_to_snapshot(
    hass: HomeAssistant, mock_client
) -> None:
    """The Dial write result is merged, keeping hardware fields it lacks."""
    from quilt_hp.models.enums import RemoteSensorControlMode

    client, _stream = mock_client
    ctrl = make_controller()
    ctrl.serial_number = "QD1-0001"
    client.get_snapshot = AsyncMock(return_value=make_snapshot(controllers=[ctrl]))
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    updated = make_controller()
    updated.remote_sensor_mode = RemoteSensorControlMode.DISABLED
    client.set_controller = AsyncMock(return_value=updated)

    await coordinator.async_set_controller(ctrl, uses_dial_temperature=False)

    client.set_controller.assert_awaited_once_with(ctrl, uses_dial_temperature=False)
    merged = coordinator.ctrl_by_id["ctrl-001"]
    assert merged.uses_dial_temperature is False
    assert merged.serial_number == "QD1-0001"


async def test_self_test_start_and_cancel_call_client(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    client.start_self_test = AsyncMock()
    client.cancel_self_test = AsyncMock()
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    idu = coordinator.idu_by_id["idu-001"]

    await coordinator.async_start_self_test(idu)
    await coordinator.async_cancel_self_test(idu)

    client.start_self_test.assert_awaited_once_with(idu)
    client.cancel_self_test.assert_awaited_once_with(idu)


async def test_self_test_failure_raises_home_assistant_error(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    client.start_self_test = AsyncMock(side_effect=QuiltError("precondition"))
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    with pytest.raises(HomeAssistantError, match="Quilt command failed"):
        await coordinator.async_start_self_test(coordinator.idu_by_id["idu-001"])


# ── Deletions ─────────────────────────────────────────────────────────────────


def _registered_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a real config entry, so deletions can reach the device registry."""
    entry = MockConfigEntry(domain=DOMAIN, title="Quilt")
    entry.add_to_hass(hass)
    return entry


def _two_dials() -> SystemSnapshot:
    return make_snapshot(
        controllers=[make_controller(), make_controller(ctrl_id="ctrl-002")]
    )


async def test_confirmed_deletion_removes_device(
    hass: HomeAssistant, mock_client
) -> None:
    """A deletion the next fetch confirms removes the object's device."""
    client, stream = mock_client
    client.get_snapshot = AsyncMock(return_value=_two_dials())
    entry = _registered_entry(hass)
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    deleted_id = register_device(hass, entry, "c_ctrl-002")
    kept_id = register_device(hass, entry, "c_ctrl-001")

    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(controllers=[make_controller()])
    )
    get_stream_callback(stream, "on_delete")("controller", "ctrl-002")
    assert "ctrl-002" not in coordinator.ctrl_by_id
    await hass.async_block_till_done()

    client.get_snapshot.assert_awaited_once()
    registry = dr.async_get(hass)
    assert registry.async_get(deleted_id) is None
    assert registry.async_get(kept_id) is not None


async def test_deletion_after_poll_dropped_object_removes_device(
    hass: HomeAssistant, mock_client
) -> None:
    """The delete event arrives once the poll's snapshot already lacks the Dial."""
    client, stream = mock_client
    client.get_snapshot = AsyncMock(return_value=_two_dials())
    entry = _registered_entry(hass)
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    deleted_id = register_device(hass, entry, "c_ctrl-002")
    on_delete = get_stream_callback(stream, "on_delete")

    client.get_snapshot = AsyncMock(
        side_effect=lambda **_: make_snapshot(controllers=[make_controller()])
    )

    async def _get_energy(*_args: object, **_kwargs: object) -> list[object]:
        on_delete("controller", "ctrl-002")
        on_delete("controller", "ctrl-002")  # a repeat needs no second fetch
        return []

    client.get_energy = AsyncMock(side_effect=_get_energy)
    coordinator._energy_last_attempt = None  # make the energy fetch due

    await coordinator.async_refresh()
    await hass.async_block_till_done()

    client.get_energy.assert_awaited_once()
    assert client.get_snapshot.await_count == 2  # the poll and one confirmation
    assert dr.async_get(hass).async_get(deleted_id) is None

    on_delete("controller", "ctrl-002")  # replayed after the confirmation
    await hass.async_block_till_done()
    assert client.get_snapshot.await_count == 2


@pytest.mark.parametrize("deleted_id", ["", "space-1"])
async def test_deleting_unknown_room_keeps_other_rooms_entities(
    hass: HomeAssistant, mock_client, deleted_id
) -> None:
    """An empty ID, or one contained in another room's ID, matches nothing else."""
    client, stream = mock_client
    entry = _registered_entry(hass)
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    registry = er.async_get(hass)
    kept = [
        registry.async_get_or_create(
            domain, DOMAIN, unique_id, config_entry=entry
        ).entity_id
        for domain, unique_id in (
            ("climate", "quilt_space_climate_space-10"),
            ("sensor", "quilt_space_space-10_energy_today"),
        )
    ]
    client.get_snapshot = AsyncMock(side_effect=lambda **_: make_snapshot())

    get_stream_callback(stream, "on_delete")("space", deleted_id)
    await hass.async_block_till_done()
    async_remove_deleted(hass, entry.entry_id, "space", deleted_id)

    client.get_snapshot.assert_not_awaited()
    assert all(registry.async_get(entity_id) for entity_id in kept)


async def test_deleted_object_entities_go_unavailable(
    hass: HomeAssistant, mock_client
) -> None:
    from custom_components.quilt_hp.sensor import (
        CONTROLLER_SENSOR_DESCRIPTIONS,
        QuiltControllerSensor,
    )

    client, stream = mock_client
    client.get_snapshot = AsyncMock(return_value=_two_dials())
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    sensor = QuiltControllerSensor(
        coordinator, "ctrl-002", CONTROLLER_SENSOR_DESCRIPTIONS[0]
    )
    assert sensor.available is True

    get_stream_callback(stream, "on_delete")("controller", "ctrl-002")

    assert sensor.available is False


async def test_deletion_of_moved_object_is_undone_by_fetch(
    hass: HomeAssistant, mock_client
) -> None:
    """A Dial deleted from one room and created in another comes back."""
    client, stream = mock_client
    client.get_snapshot = AsyncMock(return_value=_two_dials())
    entry = _registered_entry(hass)
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    device_id = register_device(hass, entry, "c_ctrl-002")

    moved = make_controller(ctrl_id="ctrl-002", space_id="space-002")
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(controllers=[make_controller(), moved])
    )
    get_stream_callback(stream, "on_delete")("controller", "ctrl-002")
    get_stream_callback(stream, "on_controller_update")(moved)
    await hass.async_block_till_done()

    # The library's tombstone would swallow the re-creation; the confirming
    # fetch restores the Dial instead.
    assert coordinator.ctrl_by_id["ctrl-002"].space_id == "space-002"
    assert dr.async_get(hass).async_get(device_id) is not None


async def test_deletion_during_fetch_is_reapplied(
    hass: HomeAssistant, mock_client
) -> None:
    """A fetch that predates a deletion must not bring the object back."""
    client, stream = mock_client
    client.get_snapshot = AsyncMock(return_value=_two_dials())
    entry = _registered_entry(hass)
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    device_id = register_device(hass, entry, "c_ctrl-002")
    on_delete = get_stream_callback(stream, "on_delete")

    fetches = 0

    async def _get_snapshot(**_kwargs: object) -> SystemSnapshot:
        nonlocal fetches
        fetches += 1
        if fetches == 1:
            on_delete("controller", "ctrl-002")  # arrives mid-fetch
            return _two_dials()  # built before the deletion
        return make_snapshot(controllers=[make_controller()])

    client.get_snapshot = AsyncMock(side_effect=_get_snapshot)
    await coordinator._async_full_refresh()
    await hass.async_block_till_done()

    # The deletion's own refresh ran after the stale one.
    assert fetches == 2
    assert "ctrl-002" not in coordinator.ctrl_by_id
    assert dr.async_get(hass).async_get(device_id) is None


async def test_deleted_room_removes_its_entities(
    hass: HomeAssistant, mock_client
) -> None:
    """Room entities sit on the indoor unit's device, so they're removed alone."""
    client, stream = mock_client
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(
            spaces=[make_space(), make_space(space_id="space-002", name="Den")]
        )
    )
    entry = _registered_entry(hass)
    coordinator = QuiltCoordinator(hass, entry, "user@example.com")
    await coordinator.async_setup()
    registry = er.async_get(hass)
    for unique_id in ("quilt_space_climate_space-002", "quilt_space_climate_space-001"):
        _ = registry.async_get_or_create(
            "climate", DOMAIN, unique_id, config_entry=entry
        )

    client.get_snapshot = AsyncMock(return_value=make_snapshot())
    get_stream_callback(stream, "on_delete")("space", "space-002")
    await hass.async_block_till_done()

    assert (
        registry.async_get_entity_id("climate", DOMAIN, "quilt_space_climate_space-002")
        is None
    )
    assert registry.async_get_entity_id(
        "climate", DOMAIN, "quilt_space_climate_space-001"
    )


async def test_full_refresh_requested_while_running_runs_again(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    client.get_snapshot.reset_mock()

    async def _get_snapshot(**_kwargs: object) -> SystemSnapshot:
        if client.get_snapshot.await_count == 1:
            await coordinator._async_full_refresh()  # queued, returns at once
        return make_snapshot()

    client.get_snapshot.side_effect = _get_snapshot
    await coordinator._async_full_refresh()

    assert client.get_snapshot.await_count == 2


# ── Stream subscriptions ──────────────────────────────────────────────────────


async def test_refresh_subscribes_stream_to_new_objects(
    hass: HomeAssistant, mock_client
) -> None:
    """A Dial added after setup must be streamed, not only polled."""
    client, stream = mock_client
    stream.subscribe = AsyncMock()
    coordinator = QuiltCoordinator(hass, make_entry_mock(hass), "user@example.com")
    await coordinator.async_setup()

    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(controllers=[make_controller()])
    )
    await coordinator.async_refresh()
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    stream.subscribe.assert_awaited_once_with(["hds/controller/ctrl-001"])


async def test_streamed_new_object_is_subscribed(
    hass: HomeAssistant, mock_client
) -> None:
    _client, stream = mock_client
    stream.subscribe = AsyncMock()
    coordinator = QuiltCoordinator(hass, make_entry_mock(hass), "user@example.com")
    await coordinator.async_setup()

    get_stream_callback(stream, "on_controller_update")(make_controller())
    await hass.async_block_till_done()

    stream.subscribe.assert_awaited_once_with(["hds/controller/ctrl-001"])
    assert "ctrl-001" in coordinator.ctrl_by_id


async def test_failed_subscribe_is_retried(hass: HomeAssistant, mock_client) -> None:
    client, stream = mock_client
    stream.subscribe = AsyncMock(side_effect=[QuiltError("busy"), None])
    coordinator = QuiltCoordinator(hass, make_entry_mock(hass), "user@example.com")
    await coordinator.async_setup()
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(controllers=[make_controller()])
    )

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert stream.subscribe.await_count == 2


# ── Dial state ────────────────────────────────────────────────────────────────


def _dial_update(*, with_state: bool) -> Controller:
    """Build a Dial stream update as the library parses it from the wire."""
    proto = quilt_hds_pb2.Controller()
    proto.header.object_id = "ctrl-001"
    if with_state:
        proto.state.SetInParent()  # present but empty: the offline Dial
    return Controller.from_proto(proto)


async def test_stream_empty_dial_state_marks_dial_offline(
    hass: HomeAssistant, mock_client
) -> None:
    """An empty state means offline, not a 0 °C reading."""
    client, stream = mock_client
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(controllers=[make_controller()])
    )
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    get_stream_callback(stream, "on_controller_update")(_dial_update(with_state=True))

    ctrl = coordinator.ctrl_by_id["ctrl-001"]
    assert ctrl.is_online is False
    assert ctrl.ambient_temperature_c is None
    assert ctrl.ambient_light_lux is None
    assert ctrl.presence_detected is None
    assert ctrl.name == "Quilt Dial"  # fields outside state are kept


async def test_stream_dial_diff_without_state_keeps_readings(
    hass: HomeAssistant, mock_client
) -> None:
    client, stream = mock_client
    client.get_snapshot = AsyncMock(
        return_value=make_snapshot(controllers=[make_controller()])
    )
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    get_stream_callback(stream, "on_controller_update")(_dial_update(with_state=False))

    ctrl = coordinator.ctrl_by_id["ctrl-001"]
    assert ctrl.is_online is True
    assert ctrl.ambient_temperature_c == 22.0


async def test_set_controller_merges_sparse_reply(
    hass: HomeAssistant, mock_client
) -> None:
    """The server's reply has controls only; everything else is kept."""
    client, _stream = mock_client
    ctrl = make_controller()
    ctrl.serial_number = "QD1-0001"
    client.get_snapshot = AsyncMock(return_value=make_snapshot(controllers=[ctrl]))
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()

    proto = quilt_hds_pb2.Controller()
    proto.header.object_id = "ctrl-001"
    proto.controls.remote_sensor_control_mode = RemoteSensorControlMode.DISABLED
    client.set_controller = AsyncMock(return_value=Controller.from_proto(proto))

    await coordinator.async_set_controller(ctrl, uses_dial_temperature=False)

    merged = coordinator.ctrl_by_id["ctrl-001"]
    assert merged.uses_dial_temperature is False
    assert merged.serial_number == "QD1-0001"
    assert merged.name == "Quilt Dial"
    assert merged.ambient_temperature_c == 22.0
    assert merged.is_online is True


# ── Self-test ─────────────────────────────────────────────────────────────────


async def test_self_test_active_until_unit_reports(
    hass: HomeAssistant, mock_client, freezer
) -> None:
    """A requested test counts as running until the unit could report it."""
    client, _stream = mock_client
    client.start_self_test = AsyncMock()
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    idu = coordinator.idu_by_id["idu-001"]
    assert coordinator.self_test_active(idu) is False

    await coordinator.async_start_self_test(idu)
    assert coordinator.self_test_active(idu) is True

    freezer.tick(timedelta(seconds=SELF_TEST_PENDING_S + 1))
    assert coordinator.self_test_active(idu) is False
    idu.state.test_mode = IndoorUnitTestMode.HEALTH_CHECK
    assert coordinator.self_test_active(idu) is True


async def test_self_test_cancel_clears_request(
    hass: HomeAssistant, mock_client
) -> None:
    client, _stream = mock_client
    client.start_self_test = AsyncMock()
    client.cancel_self_test = AsyncMock()
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    idu = coordinator.idu_by_id["idu-001"]

    await coordinator.async_start_self_test(idu)
    await coordinator.async_cancel_self_test(idu)

    assert coordinator.self_test_active(idu) is False


async def test_self_test_without_stream_polls_when_unit_should_report(
    hass: HomeAssistant, mock_client, freezer
) -> None:
    client, stream = mock_client
    client.start_self_test = AsyncMock()
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    stream.is_connected = False
    client.get_snapshot.reset_mock()

    await coordinator.async_start_self_test(coordinator.idu_by_id["idu-001"])
    await hass.async_block_till_done()
    client.get_snapshot.assert_not_awaited()

    freezer.tick(timedelta(seconds=SELF_TEST_PENDING_S))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    client.get_snapshot.assert_awaited_once()


async def test_shutdown_cancels_pending_self_test_poll(
    hass: HomeAssistant, mock_client, freezer
) -> None:
    client, stream = mock_client
    client.start_self_test = AsyncMock()
    coordinator = QuiltCoordinator(hass, make_entry_mock(), "user@example.com")
    await coordinator.async_setup()
    stream.is_connected = False
    await coordinator.async_start_self_test(coordinator.idu_by_id["idu-001"])

    await coordinator.async_shutdown()
    client.get_snapshot.reset_mock()
    freezer.tick(timedelta(seconds=SELF_TEST_PENDING_S))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    client.get_snapshot.assert_not_awaited()
