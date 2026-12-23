"""Quirk of the Aqara Radiator Thermostat W600 over Matter.

The W600 has no external temperature input over Matter, only a temperature
offset. With "synchronize device internal temperature" in calibration mode,
VTherm computes ``offset = room - (reading - current_offset)`` each time the room
sensor changes, and writes it when it differs from the current offset. Two things
go wrong with this device:

* it reports its temperature in steps of 0.5 °C while the offset moves in steps
  of 0.1 °C, so the formula keeps correcting the rounding of the reading;
* the formula expects a reading that includes the current offset. When the device
  has not reported since the last write, the same correction is added again, and
  the offset can run away to its limit.

This quirk keeps the current offset while the reading is as close to the room as
its step allows, and while the last correction is not visible in the reading yet.
Otherwise it leaves the value of the core. It writes nothing itself.
"""

from __future__ import annotations

from time import monotonic
from typing import TYPE_CHECKING, ClassVar

from homeassistant.const import UnitOfTemperature
from homeassistant.helpers import entity_registry as er

from ..const import (
    SCOPE_OVER_CLIMATE,
    UNDERLYING_CLIMATE,
    VT_CONF_SYNC_DEVICE_INTERNAL_TEMP,
    VT_CONF_SYNC_WITH_CALIBRATION,
)
from .base import BaseQuirk, EntityRole, QuirkIssue, get_device_of_entity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.device_registry import DeviceEntry
    from vtherm_api import CalibrationOffsetRequest

# Read on real devices, firmware 1.0.1.1 and 1.1.1.2.
MATTER_DOMAIN = "matter"
MANUFACTURER = "aqara"
MODEL = "radiator thermostat w600"

ROLE_TEMPERATURE_OFFSET = "temperature_offset"
OFFSET_TRANSLATION_KEY = "temperature_offset"
OFFSET_UNIQUE_ID_PART = "-TemperatureOffset-"

# Half of the step of the reading: it cannot get closer to the room than that.
# The device reports in steps of 0.5 °C. In °F, Home Assistant shows the
# temperature of a climate in whole degrees.
TOLERANCE_CELSIUS = 0.25
TOLERANCE_FAHRENHEIT = 0.5
# Just over the slowest reporting interval seen (about 15 minutes, firmware 1.0.1.1).
STALE_TIMEOUT = 16 * 60.0

# Oldest firmware known to report its temperature within seconds.
TESTED_FIRMWARE = "1.1.1.2"


def _parse_version(version: str | None) -> tuple[int, ...] | None:
    """Convert a version such as ``1.1.1.2`` to integers, None when impossible."""
    try:
        return tuple(int(part) for part in (version or "").strip().split("."))
    except ValueError:
        return None


class AqaraW600Quirk(BaseQuirk):
    """Drops the corrections of the offset that the reading cannot justify."""

    quirk_id: ClassVar[str] = "aqara_w600"
    title: ClassVar[str] = "Aqara W600 (Matter)"
    underlying_types: ClassVar[frozenset[str]] = frozenset({UNDERLYING_CLIMATE})
    vtherm_scopes: ClassVar[frozenset[str]] = frozenset({SCOPE_OVER_CLIMATE})

    # ------------------------------------------------------------------
    # Discovery and configuration
    # ------------------------------------------------------------------
    @classmethod
    def match_device(cls, device: DeviceEntry) -> bool:
        """True for a W600 paired over Matter."""
        return (
            any(identifier[0] == MATTER_DOMAIN for identifier in device.identifiers)
            and (device.manufacturer or "").strip().lower() == MANUFACTURER
            and (device.model or "").strip().lower() == MODEL
        )

    @classmethod
    def discover_entities(cls, hass: HomeAssistant, device: DeviceEntry) -> dict[str, str | None]:
        """Find the number of the temperature offset, even disabled."""
        entries = er.async_entries_for_device(er.async_get(hass), device.id, include_disabled_entities=True)
        for entry in entries:
            if (
                entry.domain == "number"
                and entry.platform == MATTER_DOMAIN
                and (entry.translation_key == OFFSET_TRANSLATION_KEY or OFFSET_UNIQUE_ID_PART in entry.unique_id)
            ):
                return {ROLE_TEMPERATURE_OFFSET: entry.entity_id}
        return {ROLE_TEMPERATURE_OFFSET: None}

    @classmethod
    def entity_roles(cls) -> list[EntityRole]:
        """Role shown in the config flow."""
        return [EntityRole(ROLE_TEMPERATURE_OFFSET, ("number",))]

    # ------------------------------------------------------------------
    # Instance
    # ------------------------------------------------------------------
    def __init__(self, *args) -> None:
        super().__init__(*args)
        # Reading and time of the last correction, None once the reading moved.
        self._pending: tuple[float, float] | None = None

    @property
    def _tolerance(self) -> float:
        if self.hass.config.units.temperature_unit == UnitOfTemperature.FAHRENHEIT:
            return TOLERANCE_FAHRENHEIT
        return TOLERANCE_CELSIUS

    def adjust_calibration_offset(self, request: CalibrationOffsetRequest) -> float | None:
        """Return the current offset (nothing is written), or None to keep the value of the core."""
        reading = request.local_temperature
        now = monotonic()

        # A correction is only made when the reading is off by more than half a step, so it
        # normally moves the reading. Until then, correcting again would add it twice.
        if self._pending is not None:
            pending_reading, since = self._pending
            if reading == pending_reading and now - since < STALE_TIMEOUT:
                return request.current_offset
            self._pending = None

        if abs(reading - request.room_temperature) <= self._tolerance + 1e-6:
            return request.current_offset

        if request.offset != request.current_offset:  # equal when the offset is at its limit
            self._pending = (reading, now)
            self.log.debug(
                "reading %s, room %s: offset %s -> %s",
                reading,
                request.room_temperature,
                request.current_offset,
                request.offset,
            )
        return None

    # -- checks ----------------------------------------------------------
    def check_configuration(self) -> list[QuirkIssue]:
        """Report a VTherm that does not calibrate the device, and an old firmware."""
        issues: list[QuirkIssue] = []
        infos = self.runtime.entry_infos
        if not (infos.get(VT_CONF_SYNC_DEVICE_INTERNAL_TEMP) and infos.get(VT_CONF_SYNC_WITH_CALIBRATION)):
            issues.append(QuirkIssue("w600_calibration_sync_off"))
        device = get_device_of_entity(self.hass, self.underlying_entity_id)
        version = _parse_version(device.sw_version) if device else None
        if version is not None and version < _parse_version(TESTED_FIRMWARE):
            issues.append(
                QuirkIssue(
                    "w600_old_firmware",
                    placeholders={"version": device.sw_version, "tested": TESTED_FIRMWARE},
                )
            )
        return issues
