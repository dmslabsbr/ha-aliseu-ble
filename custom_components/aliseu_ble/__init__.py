"""The Aliseu BLE integration for Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
import logging

from .const import CONF_ADDRESS, CONF_NAME, DEFAULT_IDLE_TIMEOUT
from .protocol import AliseuConnectionError, AliseuFanClient

_LOGGER = logging.getLogger(__name__)

try:
    from bleak import BleakClient
    from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
    from homeassistant.components import bluetooth
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
    from homeassistant.core import Event, HomeAssistant
except ModuleNotFoundError:
    # Allows standalone CLI tools to import custom_components.aliseu_ble.protocol
    # without requiring Home Assistant installed in the local Python environment.
    pass
else:
    PLATFORMS: list[Platform] = [Platform.BUTTON]

    @dataclass(slots=True)
    class AliseuRuntimeData:
        """Runtime data stored on a ConfigEntry."""

        address: str
        name: str
        client: AliseuFanClient

    type AliseuConfigEntry = ConfigEntry[AliseuRuntimeData]

    async def async_setup_entry(hass: HomeAssistant, entry: AliseuConfigEntry) -> bool:
        """Set up Aliseu BLE from a config entry."""
        address: str = entry.data[CONF_ADDRESS]
        name: str = entry.data.get(CONF_NAME, entry.title)

        async def _connect_via_ha() -> BleakClient:
            ble_device = bluetooth.async_ble_device_from_address(
                hass, address, connectable=True
            )
            if ble_device is None:
                raise AliseuConnectionError(
                    f"Ventilador '{name}' ({address}) não encontrado por nenhum adaptador "
                    "Bluetooth ou ESPHome Bluetooth Proxy ativo (verifique active: true)."
                )
            return await establish_connection(
                BleakClientWithServiceCache,
                ble_device,
                name,
            )

        client = AliseuFanClient(
            address=address,
            connect_fn=_connect_via_ha,
            idle_timeout=DEFAULT_IDLE_TIMEOUT,
        )

        async def _async_stop(_event: Event) -> None:
            await client.async_disconnect()

        entry.async_on_unload(
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_stop)
        )

        entry.runtime_data = AliseuRuntimeData(
            address=address,
            name=name,
            client=client,
        )

        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        return True

    async def async_unload_entry(hass: HomeAssistant, entry: AliseuConfigEntry) -> bool:
        """Unload an Aliseu BLE config entry."""
        unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        if unload_ok:
            await entry.runtime_data.client.async_disconnect()
        return unload_ok
