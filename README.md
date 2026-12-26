<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="custom_components/aliseu_ble/brand/dark_icon@2x.png">
    <source media="(prefers-color-scheme: light)" srcset="custom_components/aliseu_ble/brand/icon@2x.png">
    <img alt="Aliseu BLE" src="custom_components/aliseu_ble/brand/icon@2x.png" width="140">
  </picture>
</p>

# 🌀 Aliseu BLE: Controle Local para Ventiladores de Teto 🚀

Controle seus ventiladores de teto **Aliseu** diretamente via **Bluetooth Low Energy (BLE)** — sem nuvem, sem pareamento e com resposta instantânea no **Home Assistant** ou direto pelo terminal com a **CLI standalone** em Python.

Compatível com **adaptadores Bluetooth locais** e **ESPHome Bluetooth Proxy (`active: true`)**, este projeto oferece descoberta automática, suporte às duas revisões de módulo BLE da Aliseu e desconexão inteligente para manter sua rede BLE sempre livre.

<p align="center">
  <img alt="Home Assistant" src="https://img.shields.io/badge/Home%20Assistant-2024.7+-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white">
  <img alt="Bluetooth Low Energy" src="https://img.shields.io/badge/Bluetooth-BLE%20%2F%20GATT-0082FC?style=for-the-badge&logo=bluetooth&logoColor=white">
  <img alt="ESPHome Proxy" src="https://img.shields.io/badge/ESPHome-Proxy%20Active-000000?style=for-the-badge&logo=esphome&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white">
</p>

<p align="center">
  <img alt="Version" src="https://img.shields.io/badge/version-1.2.0-0284C7?style=flat-square">
  <img alt="IoT Class" src="https://img.shields.io/badge/IoT%20class-local%20push-10B981?style=flat-square">
  <img alt="Status" src="https://img.shields.io/badge/status-ativo-22C55E?style=flat-square">
  <img alt="HACS" src="https://img.shields.io/badge/HACS-custom%20repo-orange?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square">
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=dmslabsbr&amp;repository=ha-aliseu-ble&amp;category=integration">
    <img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Add repository to My Home Assistant">
  </a>
</p>

---

## 📑 Sumário

- [✨ Recursos](#-recursos)
- [🎛️ Botões e Comandos](#️-botões-e-comandos)
- [🃏 Card Personalizado (Dashboard)](#-card-personalizado-dashboard)
- [🛠️ Tecnologias e Pré-requisitos](#️-tecnologias-e-pré-requisitos)
- [📦 Instalação no Home Assistant](#-instalação-no-home-assistant)
- [📡 Configuração do ESPHome Bluetooth Proxy](#-configuração-do-esphome-bluetooth-proxy)
- [💻 Uso da CLI Standalone](#-uso-da-cli-standalone)
- [🧠 Protocolo BLE e Documentação Técnica](#-protocolo-ble-e-documentação-técnica)
- [🩺 Solução de Problemas (Troubleshooting)](#-solução-de-problemas-troubleshooting)
- [🤝 Como Contribuir](#-como-contribuir)
- [📄 Licença](#-licença)
- [🛒 Onde Comprar (Link Patrocinado)](#-onde-comprar-link-patrocinado)

---

## ✨ Recursos

- [x] **100% local e sem pareamento** — comunicação GATT direta (`Write Without Response`), sem depender de nuvem.
- [x] **Descoberta automática BLE** — reconhece automaticamente anúncios `ALISEU`, `Aliseu` e `aliseu` (incluindo variantes com byte nulo `\x00` ao final).
- [x] **Adição manual por MAC** — cadastre facilmente qualquer ventilador fora do alcance momentâneo do scan.
- [x] **Suporte às duas revisões de módulo BLE Aliseu:**
  - Módulo novo: Service `1000` / Characteristic `1001`
  - Módulo legado (HM-10): Service `ffe0` / Characteristic `ffe1`
- [x] **5 botões (*stateless*) por ventilador** no Home Assistant.
- [x] **Card personalizado integrado (`custom:aliseu-ble-card`)** — registrado automaticamente no Dashboard, com editor visual, modo **Controle Remoto** ou **Compacto** e contador de cooldown de 4 s na Reversão.
- [x] **Conexão sob demanda com *idle disconnect* (8 s)** — não trava o único slot BLE do ventilador nem os slots ativos do ESPHome Bluetooth Proxy.
- [x] **CLI standalone** em Python para descobrir, gerenciar apelidos e controlar pelo terminal.
- [x] **Traduções nativas** em Português (`pt-BR`) e Inglês (`en`) + ícones nativos para tema claro e escuro (`brand/`).

---

## 🎛️ Botões e Comandos

| Botão | Comando ASCII | Hex | Função |
| :--- | :---: | :---: | :--- |
| 💡 **Luz** | `P` | `0x50` | Liga/desliga a luminária |
| 🌀 **Ventilador** | `M` | `0x4D` | Liga/desliga o motor |
| ⚡ **Velocidade** | `V` | `0x56` | Cicla Máxima (1 beep), Média (2 beeps) e Mínima (3 beeps) |
| 🔄 **Reversão** | `R` | `0x52` | Inverte o sentido das pás (cooldown automático de **4 s**) |
| ⏱️ **Timer** | `T` | `0x54` | Cicla 1h, 2h, 4h e contínuo |

> **Nota:** o protocolo BLE da Aliseu é unidirecional e *stateless* — o ventilador não reporta o estado atual de luz, motor ou velocidade.

---

## 🃏 Card Personalizado (Dashboard)

A integração já registra automaticamente o card **`Aliseu BLE`** (`custom:aliseu-ble-card`) no frontend do Home Assistant — **sem precisar instalar um segundo plugin nem cadastrar recursos Lovelace manualmente**.

<p align="center">
  <img alt="Card personalizado Aliseu BLE no Home Assistant" src="docs/aliseu-ble-card.jpg" width="820">
</p>

### Como adicionar
1. No seu Dashboard, clique em **Editar painel → Adicionar cartão**.
2. Procure por **Aliseu BLE** e escolha o ventilador no editor visual.
3. Escolha o estilo preferido: **Controle Remoto** (2 botões principais + 3 secundários) ou **Compacto** (1 linha com os 5 botões).

### Exemplo em YAML (opcional)

```yaml
type: custom:aliseu-ble-card
title: Ventilador do Quarto
layout: remote        # remote | compact
show_header: true
```

---

## 🛠️ Tecnologias e Pré-requisitos

- **[Home Assistant](https://www.home-assistant.io/)** `2024.7.0` ou superior (recomendado `2026.3+` para exibição nativa dos ícones locais em `brand/` e `2026.11+` para o Marketplace nativo).
- Adaptador Bluetooth compatível com Home Assistant **ou** **[ESPHome](https://esphome.io/) Bluetooth Proxy** com `active: true`.
- **[Python](https://www.python.org/)** `3.11+` e **[Bleak](https://github.com/hbldh/bleak)** `>= 0.22.0` (para a CLI standalone).

---

## 📦 Instalação no Home Assistant

### ⚡ Opção 1 — Botão rápido (HACS / My Home Assistant)

Clique no botão abaixo para adicionar automaticamente o repositório ao seu Home Assistant:

[![Add repository to My Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=dmslabsbr&repository=ha-aliseu-ble&category=integration)

Depois, procure por **Aliseu BLE**, instale e reinicie o Home Assistant.

### 🛍️ Opção 2 — Marketplace nativo (Home Assistant 2026.11+)

1. Abra **Configurações → Marketplace** (`Settings → Marketplace`).
2. Clique em **Add from link** (*Adicionar por link*) e informe:
   ```text
   https://github.com/dmslabsbr/ha-aliseu-ble
   ```
3. Instale **Aliseu BLE** e reinicie o Home Assistant se solicitado.
4. Acesse **Configurações → Dispositivos e Serviços**: ventiladores próximos aparecerão automaticamente. Para cadastrar manualmente, clique em **Adicionar Integração → Aliseu BLE** e informe o endereço MAC.

### 📁 Opção 3 — Cópia manual

Copie a pasta `custom_components/aliseu_ble` para `<config>/custom_components/aliseu_ble` e reinicie completamente o Home Assistant.

---

## 📡 Configuração do ESPHome Bluetooth Proxy

Para controlar ventiladores através de um ESP32, habilite **conexões ativas** no YAML do ESPHome:

```yaml
esp32_ble_tracker:

bluetooth_proxy:
  active: true
```

---

## 💻 Uso da CLI Standalone

### Instalação

```bash
git clone https://github.com/dmslabsbr/ha-aliseu-ble.git
cd ha-aliseu-ble

python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### Comandos principais

```bash
# 1. Descobrir ventiladores Aliseu próximos
#    (no macOS retorna UUID; no Linux/Windows retorna MAC)
aliseu-cli scan

# 2. Salvar um apelido local (~/.config/aliseu-ble/devices.json)
aliseu-cli add quarto AA:BB:CC:DD:EE:FF

# 3. Listar ou remover ventiladores salvos
aliseu-cli list
aliseu-cli remove quarto

# 4. Enviar um comando (light/luz, fan/ventilador, speed/velocidade, reverse/reverso, timer)
aliseu-cli send quarto luz
aliseu-cli send quarto ventilador
aliseu-cli send quarto reverso

# 5. Controle interativo direto no terminal
aliseu-cli interactive quarto
```

> Também é possível executar sem instalar o script via `python3 -m aliseu_cli --help`.

---

## 🧠 Protocolo BLE e Documentação Técnica

Quer entender os detalhes de GATT, UUIDs e engenharia reversa do protocolo? Confira:

- 📘 [ALISEU_BLE_PROTOCOL.md](ALISEU_BLE_PROTOCOL.md) — especificação completa do protocolo BLE / GATT.
- 📗 [SPEC_ALISEU_APP.md](SPEC_ALISEU_APP.md) — especificação funcional e técnica do app.

---

## 🩺 Solução de Problemas (Troubleshooting)

- **Ventilador não aparece na descoberta automática:**
  - Verifique se o ventilador não está conectado ao aplicativo oficial no celular — o módulo BLE aceita apenas **1 conexão simultânea**.
  - Confira se o nome anunciado começa com `ALISEU` (alguns firmwares incluem um byte nulo `\x00` ao final; a integração já trata isso automaticamente).
- **Falha ao conectar via ESP32:**
  - Confirme que `bluetooth_proxy: active: true` está configurado no YAML do ESPHome.
- **Alterações ou nova versão não aparecem no Home Assistant:**
  - Sempre que o `manifest.json` muda (ex.: nova versão ou matchers Bluetooth), é necessário um **reinício completo** do Home Assistant.
- **Ícone da integração não aparece:**
  - Ícones locais em `custom_components/aliseu_ble/brand/` são exibidos nativamente a partir do **Home Assistant 2026.3**.

---

## 🤝 Como Contribuir

Contribuições são muito bem-vindas!

1. Faça um *fork* do projeto.
2. Crie uma *branch* para sua alteração (`git checkout -b feat/minha-melhoria`).
3. Valide a sintaxe antes de enviar:
   ```bash
   python3 -m py_compile custom_components/aliseu_ble/*.py aliseu_cli/*.py
   ```
4. Envie um *Pull Request* descrevendo claramente a mudança.

---

## 📄 Licença

Este projeto está licenciado sob a licença **MIT**. Consulte o repositório para mais detalhes.

---

## 🛒 Onde Comprar (Link Patrocinado)

Ainda não tem um ventilador de teto **Aliseu** com controle Bluetooth? Se este projeto foi útil para você, compre pelo link patrocinado abaixo e apoie o desenvolvimento contínuo da integração:

<p align="center">
  <a href="https://link.amazon/B0fSAfzsx" target="_blank" rel="noopener noreferrer">
    <img alt="Comprar ventilador Aliseu na Amazon" src="https://img.shields.io/badge/Comprar%20na%20Amazon-Ventilador%20Aliseu-FF9900?style=for-the-badge&logo=amazon&logoColor=white">
  </a>
</p>

👉 **[Garantir o ventilador Aliseu na Amazon](https://link.amazon/B0fSAfzsx)** *(link de afiliado / patrocinado)*
