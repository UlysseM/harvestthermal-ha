"""Base entity for Harvest Thermal."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_NAME, DOMAIN
from .coordinator import HarvestDataUpdateCoordinator


class HarvestEntity(CoordinatorEntity[HarvestDataUpdateCoordinator]):
    """Common base entity for all Harvest Thermal entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HarvestDataUpdateCoordinator, key: str) -> None:
        """Initialize the entity with device metadata and a unique ID."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_id)},
            name=DEFAULT_NAME,
            manufacturer="Harvest Thermal",
            configuration_url=coordinator.client.base_url,
        )
