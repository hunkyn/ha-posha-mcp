"""Image entity with the Posha cooking animation."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .status import PoshaStatusCoordinator

POSHA_ICON_URL = "https://mcp.posha-api.com/icon.png"
POSHA_ANIMATED_URL = (
    "https://raw.githubusercontent.com/hunkyn/ha-posha-mcp/main/assets/posha_cooking.gif"
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Posha cooking image."""
    coordinator: PoshaStatusCoordinator = entry.runtime_data.status
    async_add_entities([PoshaCookingImage(hass, coordinator, entry)])


class PoshaCookingImage(ImageEntity):
    """Posha image: animated while cooking, plain icon otherwise."""

    _attr_has_entity_name = True
    _attr_name = "Cooking image"

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: PoshaStatusCoordinator,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the image entity."""
        super().__init__(hass)
        self.coordinator = coordinator
        self._attr_unique_id = f"{DOMAIN}_{entry.entry_id}_cooking_image"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Posha",
            manufacturer="Posha",
            model="Kitchen Robot",
            configuration_url="https://posha.com",
        )
        self._attr_image_url = self._desired_url()
        self._attr_image_last_updated = dt_util.utcnow()
        self._attr_content_type = "image/gif" if self._is_cooking() else "image/png"
        self.async_on_remove(
            coordinator.async_add_listener(self._handle_coordinator_update)
        )

    def _is_cooking(self) -> bool:
        """Return true when the current status is cooking."""
        status = self.coordinator.data
        return status is not None and status.state == "cooking"

    def _desired_url(self) -> str:
        """Return the image URL for the current status."""
        return POSHA_ANIMATED_URL if self._is_cooking() else POSHA_ICON_URL

    @callback
    def _handle_coordinator_update(self) -> None:
        """Switch the picture when the cooking state changes."""
        url = self._desired_url()
        if url == self._attr_image_url:
            return
        self._attr_image_url = url
        self._attr_image_last_updated = dt_util.utcnow()
        self._attr_content_type = "image/gif" if self._is_cooking() else "image/png"
        self._cached_image = None
        self.async_write_ha_state()
