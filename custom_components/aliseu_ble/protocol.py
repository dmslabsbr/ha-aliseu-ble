"""Pure BLE protocol layer for Aliseu ceiling fans (shared by Home Assistant and CLI)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import IntEnum
import logging

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

from .const import (
    CHAR_UUID_LEGACY,
    CHAR_UUID_NEW,
    DEFAULT_CONNECT_TIMEOUT,
    DEFAULT_COOLDOWN,
    DEFAULT_IDLE_TIMEOUT,
    DEFAULT_SCAN_TIMEOUT,
    REVERSE_COOLDOWN,
)

_LOGGER = logging.getLogger(__name__)


class AliseuBLEError(Exception):
    """Base exception for Aliseu BLE errors."""


class AliseuConnectionError(AliseuBLEError):
    """Raised when the fan cannot be reached or connected."""


class AliseuCommandError(AliseuBLEError):
    """Raised when writing a command to the fan fails."""


class AliseuUnsupportedDeviceError(AliseuBLEError):
    """Raised when the connected BLE device does not expose Aliseu characteristics."""


class AliseuCommand(IntEnum):
    """1-byte ASCII commands accepted by Aliseu BLE fans."""

    LIGHT = 0x50  # 'P' — Toggle light ON/OFF
    FAN = 0x4D  # 'M' — Toggle fan motor ON/OFF
    SPEED = 0x56  # 'V' — Cycle speed (1: Max, 2: Med, 3: Min)
    REVERSE = 0x52  # 'R' — Reverse blade direction (4s cooldown)
    TIMER = 0x54  # 'T' — Cycle auto-off timer (1h, 2h, 4h, continuous)

    @property
    def cooldown(self) -> float:
        """Return required cooldown in seconds after sending this command."""
        if self is AliseuCommand.REVERSE:
            return REVERSE_COOLDOWN
        return DEFAULT_COOLDOWN


COMMAND_ALIASES: dict[str, AliseuCommand] = {
    "light": AliseuCommand.LIGHT,
    "luz": AliseuCommand.LIGHT,
    "p": AliseuCommand.LIGHT,
    "fan": AliseuCommand.FAN,
    "ventilador": AliseuCommand.FAN,
    "motor": AliseuCommand.FAN,
    "m": AliseuCommand.FAN,
    "speed": AliseuCommand.SPEED,
    "velocidade": AliseuCommand.SPEED,
    "v": AliseuCommand.SPEED,
    "reverse": AliseuCommand.REVERSE,
    "reverso": AliseuCommand.REVERSE,
    "reversao": AliseuCommand.REVERSE,
    "r": AliseuCommand.REVERSE,
    "timer": AliseuCommand.TIMER,
    "t": AliseuCommand.TIMER,
}


def parse_command(value: str) -> AliseuCommand:
    """Parse a command name or 1-letter alias into an AliseuCommand."""
    key = value.strip().lower()
    if key in COMMAND_ALIASES:
        return COMMAND_ALIASES[key]
    valid = ", ".join(["light/luz", "fan/ventilador", "speed/velocidade", "reverse/reverso", "timer"])
    raise ValueError(f"Comando inválido '{value}'. Opções válidas: {valid}")


def is_aliseu_name(name: str | None) -> bool:
    """Return True if the BLE Local Name matches an Aliseu fan."""
    if not name:
        return False
    return name.replace("\x00", "").strip().replace(" ", "").lower() == "aliseu"


@dataclass(slots=True)
class AliseuDiscoveredDevice:
    """Represents an Aliseu fan discovered during a BLE scan."""

    address: str
    name: str
    rssi: int | None = None


async def async_scan_aliseu(
    timeout: float = DEFAULT_SCAN_TIMEOUT,
) -> list[AliseuDiscoveredDevice]:
    """Scan nearby BLE peripherals and return only Aliseu fans."""
    _LOGGER.debug("Starting BLE scan for Aliseu fans (timeout=%.1fs)", timeout)
    discovered = await BleakScanner.discover(timeout=timeout, return_adv=True)
    results: list[AliseuDiscoveredDevice] = []
    for device, adv_data in discovered.values():
        local_name = adv_data.local_name or device.name
        if is_aliseu_name(local_name):
            results.append(
                AliseuDiscoveredDevice(
                    address=device.address,
                    name=local_name or "ALISEU",
                    rssi=adv_data.rssi,
                )
            )
    results.sort(key=lambda d: d.rssi if d.rssi is not None else -999, reverse=True)
    return results


ConnectFactory = Callable[[], Awaitable[BleakClient]]


class AliseuFanClient:
    """Manages on-demand BLE connections and serialized commands for one Aliseu fan."""

    def __init__(
        self,
        address: str,
        connect_fn: ConnectFactory | None = None,
        idle_timeout: float = DEFAULT_IDLE_TIMEOUT,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
    ) -> None:
        self._address = address
        self._connect_fn = connect_fn
        self._idle_timeout = idle_timeout
        self._connect_timeout = connect_timeout
        self._lock = asyncio.Lock()
        self._client: BleakClient | None = None
        self._char_uuid: str | None = None
        self._idle_task: asyncio.Task[None] | None = None

    @property
    def address(self) -> str:
        """Return the BLE address/UUID of the fan."""
        return self._address

    @property
    def is_connected(self) -> bool:
        """Return True if a GATT connection is currently active."""
        return self._client is not None and self._client.is_connected

    def _cancel_idle_timer(self) -> None:
        if self._idle_task is not None and not self._idle_task.done():
            self._idle_task.cancel()
        self._idle_task = None

    def _schedule_idle_disconnect(self) -> None:
        self._cancel_idle_timer()
        if self._idle_timeout <= 0:
            return
        self._idle_task = asyncio.create_task(self._idle_disconnect_worker())

    async def _idle_disconnect_worker(self) -> None:
        try:
            await asyncio.sleep(self._idle_timeout)
            async with self._lock:
                await self._disconnect_locked()
        except asyncio.CancelledError:
            return
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Error during idle disconnect for %s: %s", self._address, err)

    async def _connect_locked(self) -> BleakClient:
        if self._client is not None and self._client.is_connected:
            return self._client

        await self._disconnect_locked()
        try:
            if self._connect_fn is not None:
                client = await self._connect_fn()
            else:
                client = BleakClient(self._address, timeout=self._connect_timeout)
                await client.connect()
        except (BleakError, TimeoutError, OSError) as err:
            raise AliseuConnectionError(
                f"Falha ao conectar ao ventilador Aliseu ({self._address}): {err}"
            ) from err

        self._client = client
        self._char_uuid = None
        _LOGGER.debug("Connected to Aliseu fan %s", self._address)
        return client

    async def _disconnect_locked(self) -> None:
        client = self._client
        self._client = None
        self._char_uuid = None
        if client is None:
            return
        try:
            if client.is_connected:
                await client.disconnect()
                _LOGGER.debug("Disconnected from Aliseu fan %s", self._address)
        except (BleakError, TimeoutError, OSError) as err:
            _LOGGER.debug("Ignoring disconnect error for %s: %s", self._address, err)

    def _resolve_candidate_chars(self, client: BleakClient) -> list[str]:
        if self._char_uuid is not None:
            return [self._char_uuid]

        services = client.services
        if services is not None:
            has_legacy = services.get_characteristic(CHAR_UUID_LEGACY) is not None
            has_new = services.get_characteristic(CHAR_UUID_NEW) is not None
            if has_legacy and has_new:
                return [CHAR_UUID_NEW, CHAR_UUID_LEGACY]
            if has_legacy:
                return [CHAR_UUID_LEGACY]
            if has_new:
                return [CHAR_UUID_NEW]
            if len(list(services)) > 0:
                raise AliseuUnsupportedDeviceError(
                    f"Dispositivo {self._address} não expõe características Aliseu (1001/ffe1)."
                )

        # Fallback order when GATT service list is not pre-populated
        return [CHAR_UUID_NEW, CHAR_UUID_LEGACY]

    async def _write_once_locked(self, client: BleakClient, payload: bytes) -> None:
        candidates = self._resolve_candidate_chars(client)
        last_err: Exception | None = None
        for char_uuid in candidates:
            try:
                _LOGGER.debug(
                    "Writing %s to %s (char=%s, response=False)",
                    payload.hex(),
                    self._address,
                    char_uuid,
                )
                await client.write_gatt_char(char_uuid, payload, response=False)
                self._char_uuid = char_uuid
                return
            except (BleakError, TimeoutError, OSError) as err:
                last_err = err
                _LOGGER.debug(
                    "Write failed on char %s for %s: %s", char_uuid, self._address, err
                )
        raise AliseuCommandError(
            f"Falha ao enviar comando para {self._address}: {last_err}"
        ) from last_err

    async def async_send_command(self, command: AliseuCommand) -> None:
        """Connect on demand, send a 1-byte command, wait cooldown, and schedule idle disconnect."""
        payload = bytes([int(command)])
        async with self._lock:
            self._cancel_idle_timer()
            last_err: Exception | None = None
            for attempt in range(2):
                try:
                    client = await self._connect_locked()
                    await self._write_once_locked(client, payload)
                    last_err = None
                    break
                except AliseuUnsupportedDeviceError:
                    await self._disconnect_locked()
                    raise
                except AliseuBLEError as err:
                    last_err = err
                    await self._disconnect_locked()
                    if attempt == 0:
                        _LOGGER.debug(
                            "Retrying command %s for %s after error: %s",
                            command.name,
                            self._address,
                            err,
                        )
                        continue
            if last_err is not None:
                raise last_err

            await asyncio.sleep(command.cooldown)
            if self._idle_timeout > 0:
                self._schedule_idle_disconnect()
            else:
                await self._disconnect_locked()

    async def async_disconnect(self) -> None:
        """Immediately cancel idle timer and close any active BLE connection."""
        self._cancel_idle_timer()
        async with self._lock:
            await self._disconnect_locked()
