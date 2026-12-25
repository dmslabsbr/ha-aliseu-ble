"""Button entities for the Aliseu BLE integration (5 stateless commands)."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import (
    CONNECTION_BLUETOOTH,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import AliseuConfigEntry
from .const import DOMAIN, MANUFACTURER, MODEL
from .protocol import AliseuBLEError, AliseuCommand, AliseuFanClient


@dataclass(frozen=True, kw_only=True)
class AliseuButtonEntityDescription(ButtonEntityDescription):
    """Describes an Aliseu BLE button entity."""

    command: AliseuCommand


BUTTON_DESCRIPTIONS: tuple[AliseuButtonEntityDescription, ...] = (
    AliseuButtonEntityDescription(
        key="light",
        translation_key="light",
        icon="mdi:ceiling-fan-light",
        command=AliseuCommand.LIGHT,
    ),
    AliseuButtonEntityDescription(
        key="fan",
        translation_key="fan",
        icon="mdi:ceiling-fan",
        command=AliseuCommand.FAN,
    ),
    AliseuButtonEntityDescription(
        key="speed",
        translation_key="speed",
        icon="mdi:fan-speed-2",
        command=AliseuCommand.SPEED,
    ),
    AliseuButtonEntityDescription(
        key="reverse",
        translation_key="reverse",
        icon="mdi:rotate-3d-variant",
        command=AliseuCommand.REVERSE,
    ),
    AliseuButtonEntityDescription(
        key="timer",
        translation_key="timer",
        icon="mdi:timer-outline",
        command=AliseuCommand.TIMER,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AliseuConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the 5 Aliseu BLE button entities for a config entry."""
    runtime = entry.runtime_data
    async_add_entities(
        AliseuButtonEntity(
            client=runtime.client,
            address=runtime.address,
            device_name=runtime.name,
            description=description,
        )
        for description in BUTTON_DESCRIPTIONS
    )


class AliseuButtonEntity(ButtonEntity):
    """Stateless button entity that sends a 1-byte BLE command to an Aliseu fan."""

    entity_description: AliseuButtonEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        client: AliseuFanClient,
        address: str,
        device_name: str,
        description: AliseuButtonEntityDescription,
    ) -> None:
        """Initialize the button entity."""
        self.entity_description = description
        self._client = client
        mac = format_mac(address)
        self._attr_unique_id = f"{mac}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, mac)},
            connections={(CONNECTION_BLUETOOTH, address)},
            name=device_name,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )

    async def async_press(self) -> None:
        """Send the BLE command to the fan."""
        try:
            await self._client.async_send_command(self.entity_description.command)
        except AliseuBLEError as err:
            raise HomeAssistantError(str(err)) from err
