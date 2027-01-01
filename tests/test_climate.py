"""Tests for the climate platform."""

from __future__ import annotations

import math

from homeassistant.components.climate import (
    PRESET_AWAY,
    PRESET_NONE,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.exceptions import ServiceValidationError
import pytest
from quilt_hp.models.enums import (
    ComfortSettingType,
    HVACMode as QHVACMode,
    HVACState as QHVACState,
)

from custom_components.quilt_hp.climate import QuiltClimateEntity
from custom_components.quilt_hp.const import DOMAIN

from .conftest import (
    make_comfort_setting,
    make_idu,
    make_mock_coordinator,
    make_snapshot,
    make_space,
)


@pytest.fixture
def coordinator(hass):
    space = make_space(
        hvac_mode=QHVACMode.HEAT,
        ambient_temp_c=21.0,
        heat_setpoint_c=22.0,
        cool_setpoint_c=25.0,
    )
    snapshot = make_snapshot(spaces=[space])
    return make_mock_coordinator(hass, snapshot)


def _entity(coordinator) -> QuiltClimateEntity:
    return QuiltClimateEntity(coordinator, "space-001", "idu-001")


def test_hvac_mode_heat(coordinator) -> None:
    assert _entity(coordinator).hvac_mode == HVACMode.HEAT


def test_hvac_mode_dry(hass) -> None:
    space = make_space(hvac_mode=QHVACMode.DRY)
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    assert _entity(coordinator).hvac_mode == HVACMode.DRY


def test_hvac_mode_off_when_standby(hass) -> None:
    space = make_space(hvac_mode=QHVACMode.STANDBY)
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    assert entity.hvac_mode == HVACMode.OFF


def test_hvac_mode_unknown_to_the_library(hass) -> None:
    """A mode newer than the library reads as unknown, not off."""
    space = make_space(hvac_mode=QHVACMode.UNSPECIFIED)
    space.controls.unknown_hvac_mode = 9
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    assert _entity(coordinator).hvac_mode is None


def test_current_temperature(coordinator) -> None:
    assert _entity(coordinator).native_current_temperature == 21.0


def test_current_temperature_missing_ambient_returns_none(hass) -> None:
    space = make_space(ambient_temp_c=21.0)
    space.state.ambient_temperature_c = math.nan
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    assert _entity(coordinator).native_current_temperature is None


def test_target_temperature_heat_mode(coordinator) -> None:
    assert _entity(coordinator).native_target_temperature == 22.0


def test_target_temperature_range(hass) -> None:
    space = make_space(
        hvac_mode=QHVACMode.AUTO, heat_setpoint_c=18.0, cool_setpoint_c=26.0
    )
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    assert entity.native_target_temperature_low == 18.0
    assert entity.native_target_temperature_high == 26.0


def test_target_temperature_hidden_in_fan_mode(hass) -> None:
    space = make_space(
        hvac_mode=QHVACMode.FAN, heat_setpoint_c=18.0, cool_setpoint_c=26.0
    )
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    assert entity.native_target_temperature is None
    assert entity.native_target_temperature_low is None
    assert entity.native_target_temperature_high is None


def test_target_temperature_hidden_in_dry_mode(hass) -> None:
    space = make_space(
        hvac_mode=QHVACMode.DRY, heat_setpoint_c=18.0, cool_setpoint_c=26.0
    )
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    assert entity.native_target_temperature is None
    assert entity.native_target_temperature_low is None
    assert entity.native_target_temperature_high is None


def test_target_temperature_hidden_when_standby_sentinel(hass) -> None:
    space = make_space(
        hvac_mode=QHVACMode.STANDBY, heat_setpoint_c=8.0, cool_setpoint_c=40.0
    )
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    assert entity.native_target_temperature is None
    assert entity.native_target_temperature_low is None
    assert entity.native_target_temperature_high is None


def test_target_temperature_shown_when_not_off_even_with_sentinel_values(hass) -> None:
    space = make_space(
        hvac_mode=QHVACMode.HEAT, heat_setpoint_c=8.0, cool_setpoint_c=40.0
    )
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    assert entity.native_target_temperature == 8.0
    # Single-setpoint mode: no range values.
    assert entity.native_target_temperature_low is None
    assert entity.native_target_temperature_high is None


def test_target_temperature_cool_mode_single_setpoint(hass) -> None:
    """COOL mode exposes only the single cool setpoint, not a low/high range."""
    space = make_space(
        hvac_mode=QHVACMode.COOL, heat_setpoint_c=16.0, cool_setpoint_c=23.0
    )
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    assert entity.native_target_temperature == 23.0
    assert entity.native_target_temperature_low is None
    assert entity.native_target_temperature_high is None


def test_target_temperature_heat_mode_single_setpoint(hass) -> None:
    """HEAT mode exposes only the single heat setpoint, not a low/high range."""
    space = make_space(
        hvac_mode=QHVACMode.HEAT, heat_setpoint_c=20.0, cool_setpoint_c=26.0
    )
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    assert entity.native_target_temperature == 20.0
    assert entity.native_target_temperature_low is None
    assert entity.native_target_temperature_high is None


def test_target_temperature_prefers_active_comfort_setting_when_controls_sentinel(
    hass,
) -> None:
    space = make_space(
        hvac_mode=QHVACMode.AUTO, heat_setpoint_c=8.0, cool_setpoint_c=40.0
    )
    cs = make_comfort_setting(heat_setpoint_c=19.5, cool_setpoint_c=25.5)
    snapshot = make_snapshot(spaces=[space], comfort_settings=[cs])
    coordinator = make_mock_coordinator(hass, snapshot)
    entity = _entity(coordinator)
    assert entity.native_target_temperature_low == 19.5
    assert entity.native_target_temperature_high == 25.5


def test_target_temperature_sentinel_falls_back_to_state_setpoint(hass) -> None:
    """When controls AND comfort setting are placeholders, use state setpoint."""
    space = make_space(
        hvac_mode=QHVACMode.HEAT, heat_setpoint_c=8.0, cool_setpoint_c=40.0
    )
    space.state.setpoint_c = 21.5
    cs = make_comfort_setting(heat_setpoint_c=8.0, cool_setpoint_c=40.0)
    snapshot = make_snapshot(spaces=[space], comfort_settings=[cs])
    coordinator = make_mock_coordinator(hass, snapshot)
    assert _entity(coordinator).native_target_temperature == 21.5


@pytest.mark.parametrize(
    "state",
    [QHVACState.DRY, QHVACState.DRY_DEFERRED, QHVACState.DRY_PREPARING],
)
def test_hvac_action_drying_for_dry_states(hass, state) -> None:
    space = make_space(hvac_mode=QHVACMode.DRY, hvac_state=state)
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    assert _entity(coordinator).hvac_action == HVACAction.DRYING


async def test_set_hvac_mode(coordinator) -> None:
    entity = _entity(coordinator)
    await entity.async_set_hvac_mode(HVACMode.COOL)
    coordinator.async_apply_space_mode.assert_awaited_once_with(
        "space-001", QHVACMode.COOL
    )
    coordinator.async_set_space.assert_not_awaited()


async def test_set_temperature_single_heat(coordinator) -> None:
    entity = _entity(coordinator)
    # Coordinator fixture sets mode to HEAT by default
    await entity.async_set_temperature(temperature=23.0)
    coordinator.async_apply_space_temperatures.assert_awaited_once_with(
        "space-001", heat_c=23.0, cool_c=None
    )
    coordinator.async_set_space.assert_not_awaited()


async def test_set_temperature_single_cool(hass) -> None:
    space = make_space(hvac_mode=QHVACMode.COOL)
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    await entity.async_set_temperature(temperature=24.0)
    coordinator.async_apply_space_temperatures.assert_awaited_once_with(
        "space-001", heat_c=None, cool_c=24.0
    )


async def test_set_temperature_range(hass) -> None:
    space = make_space(hvac_mode=QHVACMode.AUTO)
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    entity = _entity(coordinator)
    assert entity.hvac_mode == HVACMode.HEAT_COOL
    await entity.async_set_temperature(target_temp_low=19.0, target_temp_high=27.0)
    coordinator.async_apply_space_temperatures.assert_awaited_once_with(
        "space-001", heat_c=19.0, cool_c=27.0
    )


@pytest.mark.parametrize("mode", [QHVACMode.STANDBY, QHVACMode.FAN, QHVACMode.DRY])
async def test_set_temperature_without_setpoints_leaves_preset(hass, mode) -> None:
    """A mode without setpoints must not save one in the room's preset."""
    space = make_space(hvac_mode=mode)
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    await _entity(coordinator).async_set_temperature(temperature=24.0)
    coordinator.async_apply_space_temperatures.assert_not_awaited()
    coordinator.async_set_space.assert_awaited_once()


@pytest.mark.parametrize(
    ("state", "action"),
    [
        (QHVACState.HEAT, HVACAction.HEATING),
        (QHVACState.COOL, HVACAction.COOLING),
        (QHVACState.FAN, HVACAction.FAN),
        (QHVACState.STANDBY, HVACAction.IDLE),
    ],
)
def test_hvac_action_mapping(hass, state, action) -> None:
    space = make_space(hvac_state=state)
    coordinator = make_mock_coordinator(hass, make_snapshot(spaces=[space]))
    assert _entity(coordinator).hvac_action == action


def test_supported_features_include_turn_on_off(coordinator) -> None:
    features = _entity(coordinator).supported_features
    assert features & ClimateEntityFeature.TURN_ON
    assert features & ClimateEntityFeature.TURN_OFF
    assert features & ClimateEntityFeature.PRESET_MODE


def test_unique_id(coordinator) -> None:
    assert _entity(coordinator).unique_id == "quilt_space_climate_space-001"


def test_device_info(coordinator) -> None:
    info = _entity(coordinator).device_info
    assert (DOMAIN, "i_idu-001") in info.identifiers


# ── Availability ──────────────────────────────────────────────────────────────


def test_available_when_space_and_online_idu(coordinator) -> None:
    assert _entity(coordinator).available is True


def test_unavailable_when_space_missing(coordinator) -> None:
    entity = _entity(coordinator)
    coordinator.spaces_by_id = {}
    assert entity.available is False


def test_unavailable_when_idu_missing(coordinator) -> None:
    entity = _entity(coordinator)
    coordinator.idu_by_id = {}
    assert entity.available is False


def test_unavailable_when_idu_offline(hass) -> None:
    snapshot = make_snapshot(indoor_units=[make_idu(online=False)])
    coordinator = make_mock_coordinator(hass, snapshot)
    assert _entity(coordinator).available is False


def test_unavailable_when_coordinator_failed(coordinator) -> None:
    entity = _entity(coordinator)
    coordinator.last_update_success = False
    assert entity.available is False


# ── Away preset ───────────────────────────────────────────────────────────────


@pytest.fixture
def away_coordinator(hass):
    """Return a room in away mode with Away and Active comfort settings."""
    space = make_space(hvac_mode=QHVACMode.HEAT)
    space.active_comfort_setting_type = ComfortSettingType.AWAY
    settings = [
        make_comfort_setting(
            cs_id="cs-away",
            name="Away",
            cs_type=ComfortSettingType.AWAY,
            hvac_mode=QHVACMode.AUTO,
            heat_setpoint_c=16.0,
            cool_setpoint_c=28.0,
        ),
        make_comfort_setting(
            cs_id="cs-active",
            name="Active",
            cs_type=ComfortSettingType.ACTIVE,
            hvac_mode=QHVACMode.HEAT,
            heat_setpoint_c=21.0,
            cool_setpoint_c=24.0,
        ),
    ]
    snapshot = make_snapshot(spaces=[space], comfort_settings=settings)
    return make_mock_coordinator(hass, snapshot)


def test_preset_modes(coordinator) -> None:
    assert _entity(coordinator).preset_modes == [PRESET_NONE, PRESET_AWAY]


def test_preset_mode_none_when_not_away(coordinator) -> None:
    assert _entity(coordinator).preset_mode == PRESET_NONE


def test_preset_mode_away_when_away(away_coordinator) -> None:
    assert _entity(away_coordinator).preset_mode == PRESET_AWAY


async def test_set_preset_away_applies_away_comfort_setting(coordinator) -> None:
    away_cs = make_comfort_setting(
        cs_id="cs-away",
        cs_type=ComfortSettingType.AWAY,
        hvac_mode=QHVACMode.AUTO,
        heat_setpoint_c=16.0,
        cool_setpoint_c=28.0,
    )
    coordinator.cs_by_space_id = {"space-001": [away_cs]}

    await _entity(coordinator).async_set_preset_mode(PRESET_AWAY)

    coordinator.async_set_space.assert_awaited_once()
    sent_space = coordinator.async_set_space.call_args[0][0]
    kwargs = coordinator.async_set_space.call_args[1]
    assert sent_space.controls.comfort_setting_id == "cs-away"
    assert kwargs["mode"] == QHVACMode.AUTO
    assert kwargs["heat_setpoint_c"] == 16.0
    assert kwargs["cool_setpoint_c"] == 28.0


async def test_set_preset_none_while_away_restores_active(away_coordinator) -> None:
    await _entity(away_coordinator).async_set_preset_mode(PRESET_NONE)

    away_coordinator.async_set_space.assert_awaited_once()
    sent_space = away_coordinator.async_set_space.call_args[0][0]
    kwargs = away_coordinator.async_set_space.call_args[1]
    assert sent_space.controls.comfort_setting_id == "cs-active"
    assert kwargs["mode"] == QHVACMode.HEAT


@pytest.mark.parametrize(
    ("active_mode", "heat_c", "cool_c"),
    [(QHVACMode.HEAT, 20.5, None), (QHVACMode.COOL, None, 20.5)],
)
async def test_set_temperature_while_away_uses_active_mode(
    away_coordinator, active_mode, heat_c, cool_c
) -> None:
    """Quilt saves it in the Active preset, so that preset's mode decides."""
    away_coordinator.cs_by_space_id = {
        "space-001": [
            make_comfort_setting(
                cs_id="cs-active",
                cs_type=ComfortSettingType.ACTIVE,
                hvac_mode=active_mode,
            )
        ]
    }
    await _entity(away_coordinator).async_set_temperature(temperature=20.5)
    away_coordinator.async_apply_space_temperatures.assert_awaited_once_with(
        "space-001", heat_c=heat_c, cool_c=cool_c
    )


async def test_set_range_while_away_leaves_active_preset(away_coordinator) -> None:
    """Editing the Away range changes only the room, not the Active preset."""
    await _entity(away_coordinator).async_set_temperature(
        target_temp_low=17.0, target_temp_high=27.0
    )
    away_coordinator.async_apply_space_temperatures.assert_not_awaited()
    away_coordinator.async_set_space.assert_awaited_once()


async def test_set_preset_none_when_not_away_is_noop(coordinator) -> None:
    await _entity(coordinator).async_set_preset_mode(PRESET_NONE)
    coordinator.async_set_space.assert_not_awaited()


async def test_set_preset_away_missing_setting_raises(coordinator) -> None:
    coordinator.cs_by_space_id = {"space-001": []}
    with pytest.raises(ServiceValidationError):
        await _entity(coordinator).async_set_preset_mode(PRESET_AWAY)
    coordinator.async_set_space.assert_not_awaited()


async def test_set_preset_unsupported_raises(coordinator) -> None:
    with pytest.raises(ServiceValidationError):
        await _entity(coordinator).async_set_preset_mode("sleep")
    coordinator.async_set_space.assert_not_awaited()
