"""Sensors that show what the Posha is cooking right now."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .status import PoshaCookStatus, PoshaStatusCoordinator

POSHA_ICON_URL = "https://mcp.posha-api.com/icon.png"
POSHA_ANIMATED_URL = (
    "https://raw.githubusercontent.com/hunkyn/ha-posha-mcp/main/assets/posha_cooking.gif"
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Posha status sensors."""
    coordinator: PoshaStatusCoordinator = entry.runtime_data.status
    async_add_entities(
        [
            PoshaStatusSensor(coordinator, entry),
            PoshaRecipeSensor(coordinator, entry),
            PoshaStepSensor(coordinator, entry),
            PoshaMinutesSensor(coordinator, entry),
            PoshaFinishSensor(coordinator, entry),
        ]
    )


class PoshaBaseSensor(CoordinatorEntity[PoshaStatusCoordinator], SensorEntity):
    """Base sensor for Posha live cooking status."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: PoshaStatusCoordinator,
        entry: ConfigEntry,
        key: str,
        name: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_name = name
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Posha",
            manufacturer="Posha",
            model="Kitchen Robot",
            configuration_url="https://posha.com",
        )

    @property
    def _status(self) -> PoshaCookStatus | None:
        """Return the latest status snapshot."""
        return self.coordinator.data


class PoshaStatusSensor(PoshaBaseSensor):
    """Cooking state: cooking, paused or idle."""

    _attr_icon = "mdi:chef-hat"

    def __init__(self, coordinator: PoshaStatusCoordinator, entry: ConfigEntry) -> None:
        """Initialize the status sensor."""
        super().__init__(coordinator, entry, "status", "Status")

    @property
    def native_value(self) -> str | None:
        """Return the cooking state."""
        return self._status.state if self._status else None

    @property
    def entity_picture(self) -> str | None:
        """Show the animated Posha image while cooking, else the Posha icon."""
        if self._status is not None and self._status.state == "cooking":
            return POSHA_ANIMATED_URL
        return POSHA_ICON_URL

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return extra details of the current cook."""
        status = self._status
        if status is None:
            return {}
        return {
            "recipe": status.recipe,
            "step": status.step,
            "message": status.message,
            "minutes_remaining": status.minutes_remaining,
            "expected_finish": (
                status.expected_finish.isoformat() if status.expected_finish else None
            ),
            "expected_finish_text": status.expected_finish_text,
            "last_cook": status.last_cook,
            "raw": status.raw,
        }


class PoshaRecipeSensor(PoshaBaseSensor):
    """Name of the recipe being cooked."""

    _attr_icon = "mdi:silverware-fork-knife"

    def __init__(self, coordinator: PoshaStatusCoordinator, entry: ConfigEntry) -> None:
        """Initialize the recipe sensor."""
        super().__init__(coordinator, entry, "recipe", "Recipe")

    @property
    def native_value(self) -> str | None:
        """Return the current recipe name, or a dash when idle."""
        if self._status is None:
            return None
        return self._status.recipe or "\u2014"


class PoshaStepSensor(PoshaBaseSensor):
    """Current step of the cook."""

    _attr_icon = "mdi:format-list-numbered"

    def __init__(self, coordinator: PoshaStatusCoordinator, entry: ConfigEntry) -> None:
        """Initialize the step sensor."""
        super().__init__(coordinator, entry, "step", "Step")

    @property
    def native_value(self) -> str | None:
        """Return the current step, or a dash when idle."""
        if self._status is None:
            return None
        return self._status.step or self._status.message or "\u2014"

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return the step message if it differs from the step."""
        status = self._status
        if status is None:
            return {}
        return {"message": status.message}


class PoshaMinutesSensor(PoshaBaseSensor):
    """Minutes left in the current cook."""

    _attr_icon = "mdi:timer-sand"
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: PoshaStatusCoordinator, entry: ConfigEntry) -> None:
        """Initialize the minutes sensor."""
        super().__init__(coordinator, entry, "minutes_remaining", "Minutes remaining")

    @property
    def native_value(self) -> float | None:
        """Return minutes remaining, or 0 when there is no value."""
        if self._status is None:
            return None
        return self._status.minutes_remaining or 0.0


class PoshaFinishSensor(PoshaBaseSensor):
    """Expected finish time of the current cook."""

    _attr_icon = "mdi:clock-end"

    def __init__(self, coordinator: PoshaStatusCoordinator, entry: ConfigEntry) -> None:
        """Initialize the finish time sensor."""
        super().__init__(coordinator, entry, "expected_finish", "Expected finish")

    @property
    def native_value(self) -> str | None:
        """Return the expected finish time as text, or a dash when idle."""
        if self._status is None:
            return None
        if self._status.expected_finish is None:
            return "\u2014"
        return dt_util.as_local(self._status.expected_finish).strftime("%I:%M %p").lstrip("0")

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return the exact finish time for automations."""
        status = self._status
        if status is None or status.expected_finish is None:
            return {}
        return {"datetime": status.expected_finish.isoformat()}
