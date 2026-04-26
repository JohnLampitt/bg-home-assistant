import logging
from datetime import timedelta
from typing import Any
import functools

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=5)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the BG Home switch."""
    device = hass.data[DOMAIN][config_entry.entry_id]

    async def async_update_data():
        """Fetch data from API endpoint."""
        try:
            return await hass.async_add_executor_job(device.get_state)
        except Exception as err:
            raise UpdateFailed(f"Error communicating with device: {err}")

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name="bghome",
        update_method=async_update_data,
        update_interval=SCAN_INTERVAL,
    )

    await coordinator.async_config_entry_first_refresh()

    switches = []

    if device.type == "BG1":
        switches.extend(BGHomeSwitch(coordinator, device, slot) for slot in range(1, 3))
    elif device.type == "EHC31":
        switches.extend(BGHomeSwitch(coordinator, device, slot) for slot in range(1, 4))
    else:
        # Default to a single switch if not recognized as a multi-socket device
        switches.append(BGHomeSwitch(coordinator, device, 1))

    async_add_entities(switches)


class BGHomeSwitch(CoordinatorEntity, SwitchEntity):
    """Representation of a BG Home switch."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, device, slot):
        """Initialize the switch."""
        super().__init__(coordinator)
        self._device = device
        self._slot = slot

        self._attr_name = f"Socket {slot}"
        self._attr_unique_id = f"{device.mac.hex()}-s{slot}"

    @property
    def device_info(self):
        """Return device registry information for this entity."""
        return {
            "identifiers": {(DOMAIN, self._device.mac.hex())},
            "name": self.coordinator.name,
            "manufacturer": "BG Electrical",
            "model": self._device.type,
            "sw_version": "1.0.0",
        }

    @property
    def is_on(self) -> bool:
        """Return true if switch is on."""
        # For single sockets, broadlink typically just uses 'pwr', but BG devices often use pwr1, pwr2 etc.
        # Fallback to checking 'pwr' if 'pwr{self._slot}' doesn't exist (useful for unknown devices).
        return bool(self.coordinator.data.get(f"pwr{self._slot}", self.coordinator.data.get("pwr", 0)))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        state = {f"pwr{self._slot}": 1}
        try:
            await self.hass.async_add_executor_job(functools.partial(self._device.set_state, **state))
        except Exception as err:
            _LOGGER.error(f"Failed to turn on socket {self._slot}: {err}")
        else:
            await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        state = {f"pwr{self._slot}": 0}
        try:
            await self.hass.async_add_executor_job(functools.partial(self._device.set_state, **state))
        except Exception as err:
            _LOGGER.error(f"Failed to turn off socket {self._slot}: {err}")
        else:
            await self.coordinator.async_request_refresh()
