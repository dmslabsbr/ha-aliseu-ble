"""Local JSON device storage for the Aliseu BLE standalone CLI."""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "aliseu-ble" / "devices.json"


class StorageError(Exception):
    """Raised when the local devices JSON file cannot be parsed."""


def load_devices(path: Path = DEFAULT_CONFIG_PATH) -> dict[str, str]:
    """Load saved alias -> BLE address mappings from disk."""
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        raise StorageError(
            f"Erro ao ler arquivo de configuração '{path}': {err}"
        ) from err

    devices_obj = raw.get("devices", {}) if isinstance(raw, dict) else None
    if not isinstance(devices_obj, dict):
        raise StorageError(f"Formato inválido em '{path}': esperado objeto 'devices'.")

    result: dict[str, str] = {}
    for alias, entry in devices_obj.items():
        if isinstance(entry, dict) and isinstance(entry.get("address"), str):
            result[alias] = entry["address"]
    return result


def save_devices(devices: dict[str, str], path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Persist alias -> BLE address mappings atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "devices": {alias: {"address": addr} for alias, addr in sorted(devices.items())}
    }
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    tmp_path.replace(path)


def add_device(
    alias: str, address: str, path: Path = DEFAULT_CONFIG_PATH
) -> dict[str, str]:
    """Add or update a fan alias."""
    devices = load_devices(path)
    devices[alias.strip()] = address.strip()
    save_devices(devices, path)
    return devices


def remove_device(alias: str, path: Path = DEFAULT_CONFIG_PATH) -> bool:
    """Remove a saved fan alias. Returns True if removed."""
    devices = load_devices(path)
    key = alias.strip()
    if key not in devices:
        return False
    del devices[key]
    save_devices(devices, path)
    return True


def resolve_target(target: str, path: Path = DEFAULT_CONFIG_PATH) -> str:
    """Resolve a saved alias to its BLE address, or return target as a direct address."""
    devices = load_devices(path)
    return devices.get(target.strip(), target.strip())
