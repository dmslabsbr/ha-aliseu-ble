"""The Aliseu BLE integration for Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path

from .const import (
    CARD_FILENAME,
    CARD_URL_BASE,
    CARD_VERSION,
    CONF_ADDRESS,
    CONF_NAME,
    DEFAULT_IDLE_TIMEOUT,
    DOMAIN,
)
from .protocol import AliseuConnectionError, AliseuFanClient

_LOGGER = logging.getLogger(__name__)

try:
    from bleak import BleakClient
    from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
    from homeassistant.components import bluetooth
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
    from homeassistant.core import Event, HomeAssistant
    from homeassistant.helpers.typing import ConfigType
except ModuleNotFoundError:
    # Allows standalone CLI tools to import custom_components.aliseu_ble.protocol
    # without requiring Home Assistant installed in the local Python environment.
    pass
else:
    PLATFORMS: list[Platform] = [Platform.BUTTON]
    _FRONTEND_REGISTERED_KEY = "_frontend_registered"

    @dataclass(slots=True)
    class AliseuRuntimeData:
        """Runtime data stored on a ConfigEntry."""

        address: str
        name: str
        client: AliseuFanClient

    type AliseuConfigEntry = ConfigEntry[AliseuRuntimeData]

    async def _async_register_frontend(hass: HomeAssistant) -> None:
        """Serve and register the bundled Lovelace custom card once."""
        domain_data = hass.data.setdefault(DOMAIN, {})
        if domain_data.get(_FRONTEND_REGISTERED_KEY):
            return

        www_path = Path(__file__).parent / "www"
        if not www_path.is_dir():
            _LOGGER.warning("Aliseu BLE www directory not found at %s", www_path)
            return

        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    url_path=CARD_URL_BASE,
                    path=str(www_path),
                    cache_headers=True,
                )
            ]
        )
        add_extra_js_url(hass, f"{CARD_URL_BASE}/{CARD_FILENAME}?v={CARD_VERSION}")
        domain_data[_FRONTEND_REGISTERED_KEY] = True

    async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
        """Set up the Aliseu BLE component and register its Lovelace card."""
        await _async_register_frontend(hass)
        return True

    async def async_setup_entry(hass: HomeAssistant, entry: AliseuConfigEntry) -> bool:
        """Set up Aliseu BLE from a config entry."""
        await _async_register_frontend(hass)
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
