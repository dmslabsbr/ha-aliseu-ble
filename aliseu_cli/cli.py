"""Standalone command-line interface for Aliseu BLE ceiling fans."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from custom_components.aliseu_ble.const import DEFAULT_IDLE_TIMEOUT, DEFAULT_SCAN_TIMEOUT
from custom_components.aliseu_ble.protocol import (
    AliseuBLEError,
    AliseuCommand,
    AliseuFanClient,
    async_scan_aliseu,
    parse_command,
)

from .storage import (
    DEFAULT_CONFIG_PATH,
    StorageError,
    add_device,
    load_devices,
    remove_device,
    resolve_target,
)

_COMMAND_FEEDBACK: dict[AliseuCommand, str] = {
    AliseuCommand.LIGHT: "Luz alternada (P / 0x50).",
    AliseuCommand.FAN: "Ventilador alternado (M / 0x4D).",
    AliseuCommand.SPEED: "Velocidade alternada (V / 0x56) — 1 beep: Máx, 2: Méd, 3: Mín.",
    AliseuCommand.REVERSE: "Reversão enviada (R / 0x52) — aguardado cooldown de 4s.",
    AliseuCommand.TIMER: "Timer alternado (T / 0x54) — 1 beep: 1h, 2: 2h, 3: 4h, longo: contínuo.",
}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aliseu-cli",
        description="Controle BLE standalone para ventiladores de teto Aliseu.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Ativa logs detalhados (DEBUG) da camada BLE.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_scan = sub.add_parser("scan", help="Escaneia ventiladores Aliseu BLE próximos.")
    p_scan.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_SCAN_TIMEOUT,
        help=f"Duração do scan em segundos (padrão: {DEFAULT_SCAN_TIMEOUT}).",
    )

    p_add = sub.add_parser("add", help="Salva um ventilador com apelido amigável.")
    p_add.add_argument("alias", help="Apelido (ex.: quarto, sala).")
    p_add.add_argument("address", help="Endereço MAC (Linux/Win) ou UUID (macOS).")

    sub.add_parser("list", help="Lista os ventiladores salvos localmente.")

    p_rm = sub.add_parser("remove", help="Remove um ventilador salvo.")
    p_rm.add_argument("alias", help="Apelido do ventilador a remover.")

    p_send = sub.add_parser("send", help="Envia um comando para um ventilador.")
    p_send.add_argument("target", help="Apelido salvo ou endereço MAC/UUID direto.")
    p_send.add_argument(
        "command",
        help="Comando: light/luz (p), fan/ventilador (m), speed/velocidade (v), reverse/reverso (r), timer (t).",
    )

    p_int = sub.add_parser(
        "interactive",
        help="Abre controle interativo mantendo conexão sob demanda com idle disconnect.",
    )
    p_int.add_argument("target", help="Apelido salvo ou endereço MAC/UUID direto.")

    return parser


async def _cmd_scan(timeout: float) -> int:
    print(f"Escaneando ventiladores Aliseu por {timeout:.1f}s...")
    devices = await async_scan_aliseu(timeout=timeout)
    if not devices:
        print(
            "Nenhum ventilador Aliseu encontrado. Verifique se o ventilador está "
            "energizado, próximo e sem outro celular conectado."
        )
        return 0
    print(f"{'ENDEREÇO / UUID':<38} {'NOME':<10} {'RSSI'}")
    print("-" * 56)
    for dev in devices:
        rssi_str = f"{dev.rssi} dBm" if dev.rssi is not None else "N/A"
        print(f"{dev.address:<38} {dev.name:<10} {rssi_str}")
    return 0


async def _cmd_send(target: str, command_str: str) -> int:
    try:
        command = parse_command(command_str)
    except ValueError as err:
        print(f"Erro: {err}", file=sys.stderr)
        return 2

    address = resolve_target(target)
    client = AliseuFanClient(address=address, idle_timeout=0.0)
    try:
        print(f"Enviando '{command.name.lower()}' para {target} ({address})...")
        await client.async_send_command(command)
        print(_COMMAND_FEEDBACK[command])
        return 0
    finally:
        await client.async_disconnect()


async def _cmd_interactive(target: str) -> int:
    address = resolve_target(target)
    client = AliseuFanClient(address=address, idle_timeout=DEFAULT_IDLE_TIMEOUT)
    menu = (
        f"\nControle interativo — {target} ({address})\n"
        "  [p] Luz   [m] Ventilador   [v] Velocidade   [r] Reverso   [t] Timer   [q] Sair\n"
    )
    print(menu)
    try:
        while True:
            raw = await asyncio.to_thread(input, "aliseu> ")
            choice = raw.strip().lower()
            if not choice:
                continue
            if choice in {"q", "quit", "sair", "exit"}:
                break
            try:
                command = parse_command(choice)
            except ValueError as err:
                print(err)
                continue
            try:
                await client.async_send_command(command)
                print(_COMMAND_FEEDBACK[command])
            except AliseuBLEError as err:
                print(f"Erro BLE: {err}", file=sys.stderr)
    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        await client.async_disconnect()
        print("Desconectado.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    try:
        if args.subcommand == "add":
            add_device(args.alias, args.address)
            print(
                f"Salvo '{args.alias}' -> {args.address} em {DEFAULT_CONFIG_PATH}."
            )
            return 0

        if args.subcommand == "list":
            devices = load_devices()
            if not devices:
                print(
                    "Nenhum ventilador salvo. Use 'aliseu-cli scan' e "
                    "'aliseu-cli add <apelido> <endereco>'."
                )
                return 0
            print(f"{'APELIDO':<20} {'ENDEREÇO / UUID'}")
            print("-" * 58)
            for alias, addr in devices.items():
                print(f"{alias:<20} {addr}")
            return 0

        if args.subcommand == "remove":
            if remove_device(args.alias):
                print(f"Removido '{args.alias}'.")
                return 0
            print(f"Apelido '{args.alias}' não encontrado.", file=sys.stderr)
            return 1

        if args.subcommand == "scan":
            return asyncio.run(_cmd_scan(args.timeout))

        if args.subcommand == "send":
            return asyncio.run(_cmd_send(args.target, args.command))

        if args.subcommand == "interactive":
            return asyncio.run(_cmd_interactive(args.target))

    except (AliseuBLEError, StorageError) as err:
        print(f"Erro: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrompido.", file=sys.stderr)
        return 1
    except Exception as err:  # noqa: BLE001
        print(f"Erro inesperado (verifique Bluetooth/permissões): {err}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
