"""Config flow for Aliseu BLE integration."""

from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.device_registry import format_mac
import voluptuous as vol

from .const import CONF_ADDRESS, CONF_NAME, DOMAIN
from .protocol import is_aliseu_name

_LOGGER = logging.getLogger(__name__)
_MAC_REGEX = re.compile(r"^([0-9A-Fa-f]{2}[:\-]){5}[0-9A-Fa-f]{2}$")
_MANUAL_OPTION = "__manual__"


def _matches_aliseu(info: BluetoothServiceInfoBleak) -> bool:
    """Return True if either advertised name or local_name matches Aliseu."""
    candidates: list[str | None] = [info.name]
    advertisement = getattr(info, "advertisement", None)
    if advertisement is not None:
        candidates.append(getattr(advertisement, "local_name", None))
    return any(
        is_aliseu_name(candidate.replace("\x00", ""))
        for candidate in candidates
        if candidate
    )


def _format_discovery_label(info: BluetoothServiceInfoBleak, address: str) -> str:
    """Build a descriptive dropdown label including RSSI and passive state."""
    details: list[str] = []
    rssi = getattr(info, "rssi", None)
    if rssi is not None:
        details.append(f"{rssi} dBm")
    if not getattr(info, "connectable", True):
        details.append("passivo")
    suffix = f" ({', '.join(details)})" if details else ""
    return f"{_default_fan_name(address)} [{address}]{suffix}"


def _normalize_mac(address: str) -> str:
    """Normalize a BLE MAC address to uppercase colon-separated form."""
    return address.strip().replace("-", ":").upper()


def _default_fan_name(address: str) -> str:
    """Build a friendly default title distinguishing multiple Aliseu fans."""
    suffix = address.replace(":", "").replace("-", "")[-4:].upper()
    return f"Aliseu ({suffix})"


class AliseuConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Aliseu BLE."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered_devices: dict[str, BluetoothServiceInfoBleak] = {}

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a Bluetooth discovery event."""
        _LOGGER.debug(
            "Bluetooth discovery triggered for %s (name=%r, connectable=%s, rssi=%s, source=%s)",
            discovery_info.address,
            discovery_info.name,
            getattr(discovery_info, "connectable", None),
            getattr(discovery_info, "rssi", None),
            getattr(discovery_info, "source", None),
        )
        address = _normalize_mac(discovery_info.address)
        await self.async_set_unique_id(format_mac(address))
        self._abort_if_unique_id_configured()

        self._discovery_info = discovery_info
        default_name = _default_fan_name(address)
        self.context["title_placeholders"] = {"name": default_name}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm discovery and allow setting a friendly name."""
        assert self._discovery_info is not None
        address = _normalize_mac(self._discovery_info.address)
        default_name = _default_fan_name(address)

        if user_input is not None:
            name = user_input[CONF_NAME].strip() or default_name
            return self.async_create_entry(
                title=name,
                data={
                    CONF_ADDRESS: address,
                    CONF_NAME: name,
                },
            )

        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=default_name): str,
                }
            ),
            description_placeholders={
                "name": default_name,
                "address": address,
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle user-initiated setup (select discovered fan or enter MAC manually)."""
        errors: dict[str, str] = {}

        current_unique_ids = self._async_current_ids()
        self._discovered_devices = {}

        seen_info: list[BluetoothServiceInfoBleak] = list(
            async_discovered_service_info(self.hass, connectable=True)
        )
        seen_addresses = {_normalize_mac(info.address) for info in seen_info}
        for info in async_discovered_service_info(self.hass, connectable=False):
            address = _normalize_mac(info.address)
            if address not in seen_addresses:
                seen_info.append(info)
                seen_addresses.add(address)

        for info in seen_info:
            if not _matches_aliseu(info):
                continue
            address = _normalize_mac(info.address)
            unique_id = format_mac(address)
            local_name = getattr(
                getattr(info, "advertisement", None), "local_name", None
            )
            if unique_id in current_unique_ids:
                _LOGGER.debug(
                    "Skipping already configured Aliseu fan %s (name=%r, local_name=%r, connectable=%s, rssi=%s)",
                    address,
                    info.name,
                    local_name,
                    getattr(info, "connectable", None),
                    getattr(info, "rssi", None),
                )
                continue
            _LOGGER.debug(
                "Found Aliseu fan %s (name=%r, local_name=%r, connectable=%s, rssi=%s, source=%s)",
                address,
                info.name,
                local_name,
                getattr(info, "connectable", None),
                getattr(info, "rssi", None),
                getattr(info, "source", None),
            )
            self._discovered_devices[address] = info

        if user_input is not None:
            selected = user_input.get(CONF_ADDRESS, _MANUAL_OPTION)
            if selected == _MANUAL_OPTION:
                return await self.async_step_manual()

            address = _normalize_mac(selected)
            await self.async_set_unique_id(format_mac(address), raise_on_progress=False)
            self._abort_if_unique_id_configured()

            name = user_input.get(CONF_NAME, "").strip() or _default_fan_name(address)
            return self.async_create_entry(
                title=name,
                data={
                    CONF_ADDRESS: address,
                    CONF_NAME: name,
                },
            )

        if not self._discovered_devices:
            _LOGGER.debug(
                "No unconfigured Aliseu BLE fans found (scanned %d advertisement(s)); falling back to manual entry",
                len(seen_info),
            )
            return await self.async_step_manual()

        options = {
            addr: _format_discovery_label(info, addr)
            for addr, info in self._discovered_devices.items()
        }
        options[_MANUAL_OPTION] = "Inserir endereço MAC manualmente..."

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(options),
                    vol.Optional(CONF_NAME, default=""): str,
                }
            ),
            errors=errors,
        )

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle manual entry of BLE MAC address and friendly name."""
        errors: dict[str, str] = {}

        if user_input is not None:
            raw_address = user_input[CONF_ADDRESS].strip()
            if not _MAC_REGEX.match(raw_address):
                errors[CONF_ADDRESS] = "invalid_mac"
            else:
                address = _normalize_mac(raw_address)
                await self.async_set_unique_id(
                    format_mac(address), raise_on_progress=False
                )
                self._abort_if_unique_id_configured()

                name = (
                    user_input.get(CONF_NAME, "").strip()
                    or _default_fan_name(address)
                )
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_ADDRESS: address,
                        CONF_NAME: name,
                    },
                )

        return self.async_show_form(
            step_id="manual",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): str,
                    vol.Optional(CONF_NAME, default=""): str,
                }
            ),
            errors=errors,
        )
