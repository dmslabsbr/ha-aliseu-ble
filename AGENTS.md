# Aliseu BLE

Projeto novo para controle local via **Bluetooth Low Energy (BLE)** de ventiladores de teto **Aliseu**, composto por:

- **Integração Home Assistant** (`custom_components/aliseu_ble/`) — compatível com HACS / Marketplace, adaptadores Bluetooth locais e ESPHome Bluetooth Proxy (`active: true`).
- **CLI standalone** (`aliseu_cli/`) — ferramenta em Python para escanear, salvar apelidos e enviar comandos diretamente pelo terminal.

## Estrutura do projeto

- `custom_components/aliseu_ble/`
  - `const.py` — constantes de UUID GATT, timeouts e cooldowns
  - `protocol.py` — camada BLE pura (reutilizada pelo Home Assistant e pela CLI)
  - `config_flow.py` — descoberta automática e cadastro manual por MAC
  - `button.py` — entidades de botão (*stateless*) para Luz, Ventilador, Velocidade, Reversão e Timer
  - `manifest.json` — metadados da integração e matchers Bluetooth (`local_name`: `ALISEU*`, `Aliseu*`, `aliseu*`)
  - `strings.json` e `translations/` — traduções (`pt-BR`, `en`)
- `aliseu_cli/` — interface de linha de comando (`aliseu-cli`)
- `ALISEU_BLE_PROTOCOL.md` — referência do protocolo BLE / GATT
- `SPEC_ALISEU_APP.md` — especificação funcional e técnica do app
- `pyproject.toml` — empacotamento Python (`pip install -e .`)

## Notas importantes do protocolo BLE

- Ventiladores Aliseu podem anunciar o Local Name com **byte nulo (`\x00`)** ao final (ex.: `ALISEU\x00`).
  - Por isso, `manifest.json` usa curingas (`ALISEU*`, `Aliseu*`, `aliseu*`).
  - `is_aliseu_name()` em `protocol.py` remove `\x00` antes de normalizar.
- Comunicação GATT direta, sem pareamento/bonding, **unidirecional e stateless** (`Write Without Response`).
- O ventilador aceita apenas **1 conexão BLE simultânea**; manter *idle disconnect* (8 s) para não travar slots de proxy.
- Duas variantes de módulo BLE:
  - Novo: Service `1000` / Characteristic `1001`
  - Legado (HM-10): Service `ffe0` / Characteristic `ffe1`
- Comandos de 1 byte ASCII: `P` (Luz), `M` (Ventilador), `V` (Velocidade), `R` (Reversão, cooldown 4 s), `T` (Timer).

## Comandos úteis

```bash
# Instalar em modo editável (em virtualenv)
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# Validar sintaxe dos módulos
python3 -m py_compile custom_components/aliseu_ble/*.py aliseu_cli/*.py

# Testar a CLI
aliseu-cli --help
aliseu-cli scan
```

## Convenções

- Manter `custom_components/aliseu_ble/protocol.py` sem dependência obrigatória de `homeassistant`, para continuar reutilizável pela CLI.
- Ao alterar `strings.json`, manter `translations/pt-BR.json` e `translations/en.json` sincronizados.
- Ao alterar o arquivo `VERSION`, atualizar sempre o campo `"version"` em `custom_components/aliseu_ble/manifest.json` para manter ambos sincronizados.
- Ao alterar `manifest.json` (como `bluetooth` ou `version`), lembrar que o Home Assistant exige reinício completo para recarregar o manifesto.
- Não versionar `.venv/`, `*.egg-info/`, `__pycache__/` nem artefatos temporários.
