# Especificação de Desenvolvimento — Aplicação de Controle para Ventiladores Aliseu (BLE)

Este documento reúne os requisitos técnicos, protocolo de comunicação e diretrizes de arquitetura **independentes de plataforma** para a aplicação de controle de ventiladores Aliseu via Bluetooth Low Energy (BLE) — abrangendo o **Custom Component para Home Assistant**, **CLI standalone (Python)** e eventuais clientes mobile/desktop futuros.

---

## 1. Requisitos Funcionais da Aplicação

1. **Descoberta de Ventiladores:** Escanear dispositivos BLE próximos e filtrar ventiladores Aliseu.
2. **Cadastro e Gerenciamento Multi-Dispositivo:** Permitir adicionar múltiplos ventiladores, atribuir nomes amigáveis (ex.: *"Quarto"*, *"Sala"*, *"Escritório"*), editar e remover dispositivos salvos localmente.
3. **Detecção Automática de Hardware:** Suportar tanto módulos BLE novos (`1000`/`1001`) quanto módulos antigos/legados (`ffe0`/`ffe1`) de forma transparente.
4. **Envio de Comandos:** Enviar os 5 comandos de controle (Luz, Ventilador, Velocidade, Reversão e Timer) respeitando os tempos de espera (*cooldown*) do hardware.
5. **Gerenciamento Seguro de Conexão:** Lidar com a restrição de **1 conexão BLE simultânea por ventilador**, liberando a conexão quando ociosa para não bloquear outros clientes ou proxies.

---

## 2. Descoberta (Scan BLE)

### Parâmetros de Scan
- **Filtro de Service UUID no scan:** Não aplicar filtro obrigatório de UUID no scan inicial (fazer scan aberto de periféricos BLE), pois o app oficial não filtra por serviço durante a busca.
- **Duração recomendada do scan:** `5 segundos` (ou scan contínuo passivo no caso de plataformas como Home Assistant / ESPHome Bluetooth Proxy).
- **Pareamento / Bonding no SO:** **Não** solicitar pareamento Bluetooth no sistema operacional (sem PIN/bonding). A comunicação é GATT direta.

### Critério de Identificação
Um periférico BLE deve ser identificado como ventilador Aliseu quando seu **Local Name** (removendo espaços) corresponder a:
- `"ALISEU"`
- `"Aliseu"`
- `"aliseu"`

*(Recomendação: normalizar com `name.strip().replace(" ", "").lower() == "aliseu"` para maior robustez.)*

### Identificador Único do Dispositivo
- **Android / Linux / ESPHome / Windows:** Endereço **MAC BLE** (ex.: `AA:BB:CC:DD:EE:FF`).
- **macOS / iOS (CoreBluetooth):** **UUID do periférico** gerado pelo sistema operacional (CoreBluetooth não expõe o MAC).
- **Persistência:** Armazenar `{ id, friendly_name, module_type? }` localmente. O nome amigável é puramente local (não é gravado no ventilador).

---

## 3. Serviços e Características GATT

O ventilador Aliseu existe em **duas revisões de módulo BLE**. Sua aplicação deve suportar ambas automaticamente:

| Revisão do Módulo | Service UUID (16-bit) | Service UUID (128-bit) | Characteristic UUID (16-bit) | Characteristic UUID (128-bit) | Tipo de Escrita |
|---|---|---|---|---|---|
| **Módulo Novo (padrão)** | `0x1000` | `00001000-0000-1000-8000-00805f9b34fb` | `0x1001` | `00001001-0000-1000-8000-00805f9b34fb` | `Write Without Response` |
| **Módulo Legado (HM-10 / UART)** | `0xFFE0` | `0000ffe0-0000-1000-8000-00805f9b34fb` | `0xFFE1` | `0000ffe1-0000-1000-8000-00805f9b34fb` | `Write Without Response` |

### Algoritmo de Seleção do Serviço/Característica
Após estabelecer a conexão GATT e descobrir os serviços:
1. Verificar se a característica `0000ffe1-0000-1000-8000-00805f9b34fb` (no serviço `ffe0`) existe → usar par `ffe0`/`ffe1`.
2. Caso contrário, verificar se `00001001-0000-1000-8000-00805f9b34fb` (no serviço `1000`) existe → usar par `1000`/`1001`.
3. Fallback (caso a plataforma não liste todos os serviços antes da escrita): tentar `1000`/`1001` e, em caso de erro de serviço/característica inexistente, tentar `ffe0`/`ffe1`.

### Segurança e Telemetria
- **Autenticação / Handshake / Criptografia:** Nenhuma.
- **Read / Notify / Indicate:** Não utilizados pelo protocolo oficial. O canal é **unidirecional (escrita apenas)**.

---

## 4. Tabela de Comandos (Payload)

Cada comando consiste em **exatamente 1 byte (ASCII)** enviado via **`Write Without Response`** (`ATT Write Command`, sem confirmação de camada de aplicação).

| Ação | Caractere ASCII | Hex | Decimal | Binário | Efeito no Ventilador | Cooldown Recomendado |
|---|---|---|---|---|---|---|
| **Luz (Toggle)** | `'P'` | `0x50` | `80` | `01010000` | Liga ou desliga a luminária | `500 ms` |
| **Ventilador (Toggle)** | `'M'` | `0x4D` | `77` | `01001101` | Liga ou desliga o motor | `500 ms` |
| **Velocidade (Ciclo)** | `'V'` | `0x56` | `86` | `01010110` | Alterna velocidade (1 beep: Máxima, 2 beeps: Média, 3 beeps: Mínima) | `500 ms` |
| **Reversão** | `'R'` | `0x52` | `82` | `01010010` | Inverte o sentido de rotação das pás | `4000 ms` |
| **Timer (Ciclo)** | `'T'` | `0x54` | `84` | `01010100` | Alterna desligamento automático (1 beep: 1h, 2 beeps: 2h, 3 beeps: 4h, beep longo: contínuo) | `500 ms` |

### Regras de Envio
- **Serialização (Lock/Queue):** Enfileirar comandos por dispositivo para nunca disparar duas escritas simultâneas na mesma característica.
- **Cooldown obrigatório:** Bloquear/enfileirar o próximo comando por pelo menos **500 ms** após `P`, `M`, `V`, `T` e por **4000 ms** após `R` (tempo que a placa leva para desacelerar e inverter o motor).

---

## 5. Ciclo de Vida da Conexão e Limite de 1 Cliente

O hardware BLE do ventilador Aliseu aceita **apenas 1 conexão central por vez**. Enquanto conectado, ele para de anunciar (*advertising*) e fica invisível para outros dispositivos.

### Estratégia Recomendada: Conexão Sob Demanda com Idle Timeout
Em vez de manter conexão 24/7:
1. Ao receber um comando para o ventilador `X`:
   - Adquirir um *lock* assíncrono por dispositivo.
   - Se não estiver conectado, conectar ao dispositivo (timeout de ~5–10 s, com retry/backoff).
   - Descobrir/resolver a característica (`1001` ou `ffe1`).
   - Escrever o byte do comando (`Write Without Response`).
   - Aguardar o cooldown (`500 ms` ou `4000 ms` para `'R'`).
2. **Desconexão por ociosidade (*Idle Disconnect*):**
   - Manter a conexão aberta por uma janela curta (ex.: **5 a 10 segundos**) após o último comando para permitir cliques rápidos consecutivos (como mudar velocidade 2 vezes seguidas) sem reconectar a cada clique.
   - Expirado o timer sem novos comandos, chamar `disconnect()` para liberar o ventilador e o slot de conexão do adaptador/proxy.
3. **Recuperação de Erro:**
   - Em caso de falha de escrita ou erro de serviço GATT obsoleto, desconectar, limpar cache GATT (quando suportado pela plataforma, ex. Android) e tentar reconectar na próxima ação.

---

## 6. Modelo de Estado e Interface (UX)

Como o protocolo BLE não informa o estado atual do ventilador (se a luz está acesa, se o motor está ligado ou em qual velocidade está), a aplicação deve tratar isso explicitamente:

- **Modo Stateless (Mais Confiável):**
  - Expor **5 botões de ação direta** (`Luz`, `Ventilador`, `Velocidade`, `Reverso`, `Timer`), espelhando o controle físico.
  - Exibir feedback visual/textual lembrando o significado dos beeps do aparelho.
- **Modo Estado Assumido / Otimista (Opcional):**
  - Manter o estado estimado localmente na aplicação (ex.: `light_on`, `fan_on`, `speed`, `direction`), deixando claro ao usuário que comandos feitos pelo **controle remoto físico 433 MHz** ou pelo **interruptor de parede** podem dessincronizar esse estado.

---

## 7. Diretrizes de Implementação por Plataforma

### A. Home Assistant — Custom Component (HACS)
Ideal para uso com **adaptador Bluetooth local** ou **ESPHome Bluetooth Proxy** (`bluetooth_proxy: { active: true }`).

- **Bibliotecas nativas do HA:**
  - `homeassistant.components.bluetooth` (`async_ble_device_from_address`, `BluetoothServiceInfoBleak`)
  - `bleak` + `bleak-retry-connector` (`establish_connection`)
- **Descoberta automática (`manifest.json`):**
  ```json
  {
    "domain": "aliseu_ble",
    "name": "Aliseu BLE Fan",
    "version": "1.0.0",
    "config_flow": true,
    "dependencies": ["bluetooth_adapters"],
    "requirements": ["bleak-retry-connector>=3.4.0"],
    "bluetooth": [
      { "local_name": "ALISEU" },
      { "local_name": "Aliseu" },
      { "local_name": "aliseu" }
    ]
  }
  ```
- **Fluxo de configuração (`config_flow.py`):**
  - `async_step_bluetooth`: captura automaticamente qualquer ventilador anunciado por adaptador local ou ESPHome Proxy.
  - `async_step_user`: lista dispositivos descobertos (`async_discovered_service_info`) + opção de informar endereço MAC manualmente e nome amigável.
- **Entidades recomendadas:**
  - `button.py`: 5 entidades (`Luz`, `Ventilador`, `Velocidade`, `Reverter Sentido`, `Timer`) — sempre funcionam independente de sincronização.
  - Opcionalmente `light.py` e `fan.py` com `assumed_state = True` para integração com assistentes de voz (Google/Alexa/Assist) e dashboards.
- **Cuidado com ESPHome Proxy:** Cada ESP32 rodando Bluetooth Proxy suporta no máximo **3 conexões ativas simultâneas**. Usar **conexão sob demanda com idle disconnect (5–10 s)** garante que você possa controlar dezenas de ventiladores usando um único proxy.

### B. App Standalone Mobile (Flutter / React Native / Kotlin / Swift)
- **Bibliotecas:** `flutter_blue_plus` (Flutter), `react-native-ble-plx` (RN), CoreBluetooth (iOS), Android BluetoothGatt (Kotlin).
- **Permissões:**
  - Android 12+ (API 31+): `BLUETOOTH_SCAN` (com `neverForLocation`), `BLUETOOTH_CONNECT`.
  - Android <= 11: `ACCESS_FINE_LOCATION` + `BLUETOOTH` + `BLUETOOTH_ADMIN`.
  - iOS: `NSBluetoothAlwaysUsageDescription` no `Info.plist`.
- **Fluxo:** Scan 5 s → salvar lista em armazenamento local → tela de controle conecta ao entrar (ou sob demanda no primeiro clique) e desconecta ao sair da tela / ir para background.

### C. App Standalone Desktop / CLI (Python / Node.js / Web)
- **Python (macOS/Linux/Windows):** `bleak` (`BleakScanner` + `BleakClient`).
- **Node.js / Electron:** `@abandonware/noble` ou Web Bluetooth API no Chromium/Electron.
- **Web Bluetooth (Navegador):** Usar `navigator.bluetooth.requestDevice({ filters: [{ name: 'ALISEU' }, { name: 'Aliseu' }, { name: 'aliseu' }], optionalServices: [0x1000, 0xffe0] })`.

---

## 8. Pseudocódigo de Referência (Independente de Plataforma)

```text
CONST SERVICE_NEW  = "00001000-0000-1000-8000-00805f9b34fb"
CONST CHAR_NEW     = "00001001-0000-1000-8000-00805f9b34fb"
CONST SERVICE_OLD  = "0000ffe0-0000-1000-8000-00805f9b34fb"
CONST CHAR_OLD     = "0000ffe1-0000-1000-8000-00805f9b34fb"

CONST COMMANDS = {
  "light":   0x50, // 'P'
  "fan":     0x4D, // 'M'
  "speed":   0x56, // 'V'
  "reverse": 0x52, // 'R'
  "timer":   0x54  // 'T'
}

function send_fan_command(device_id, action):
  acquire_lock(device_id)
  try:
    client = ensure_connected(device_id, timeout=10s)
    char_uuid = resolve_characteristic(client, [CHAR_OLD, CHAR_NEW])
    payload = bytes([COMMANDS[action]])
    client.write_without_response(char_uuid, payload)

    cooldown = 4000ms if action == "reverse" else 500ms
    sleep(cooldown)

    reset_idle_disconnect_timer(device_id, delay=8s)
  finally:
    release_lock(device_id)
```

---

## 9. Checklist de Validação com Hardware Real

Antes de publicar a versão final da sua aplicação, valide com um ventilador Aliseu físico:
- [ ] Confirmar o `Local Name` exato no pacote de advertising (se possui espaços ou maiúsculas/minúsculas).
- [ ] Confirmar qual módulo o seu ventilador possui (`1000`/`1001` ou `ffe0`/`ffe1`).
- [ ] Verificar via dump GATT se as características `1001`/`ffe1` possuem propriedades `READ` ou `NOTIFY` utilizáveis (embora o app oficial não as use).
- [ ] Testar o tempo de reconexão e desconexão via ESPHome Bluetooth Proxy (`active: true`) e confirmar liberação de slot no log do ESPHome.
