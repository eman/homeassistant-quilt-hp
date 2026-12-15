"""Shared utilities for the Quilt Heat Pump integration."""

from __future__ import annotations

from datetime import timedelta
import math

from homeassistant.util import dt as dt_util

from quilt_hp.models.controller import Controller
from quilt_hp.models.indoor_unit import IndoorUnit

DEVICE_FRESHNESS_TIMEOUT = timedelta(minutes=11)


def is_device_online(device: IndoorUnit | Controller) -> bool:
    """Keep devices available for 11 minutes after their last state report.

    Missing timestamps remain offline. This tolerance is independent of the
    polling interval and the library's shorter online detection window.
    """
    timestamp = (
        device.state.updated_at
        if isinstance(device, IndoorUnit)
        else device.state_updated_at
    )
    return (
        timestamp is not None
        and dt_util.utcnow() - timestamp < DEVICE_FRESHNESS_TIMEOUT
    )


def normalize_float(value: float | None) -> float | None:
    """Return *value* unchanged, or ``None`` if it is ``None`` or ``NaN``.

    The Quilt API uses ``NaN`` as a sentinel for "no reading available".
    Home Assistant expects ``None`` for unknown numeric sensor values and
    raises ``ValueError`` when a state write contains ``NaN``.

    Per :pep:`484`'s numeric tower, ``int`` values are also accepted here
    (``float`` covers them) and are returned unchanged since ``math.isnan``
    never raises for them. Any other, genuinely non-numeric input that
    ``math.isnan`` cannot handle is treated defensively: it is normalized
    to ``None`` rather than raising, matching the ``NaN`` case.
    """
    if value is None:
        return None
    try:
        if math.isnan(value):
            return None
    except TypeError:
        return None
    return value
