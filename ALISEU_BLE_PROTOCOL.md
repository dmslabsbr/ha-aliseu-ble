# Protocolo BLE — Ventilador Aliseu

---

## 1. Visão Geral do Aplicativo (Observações)

- **Tecnologia:** **Bluetooth Low Energy (BLE / GATT)** — **compatível com adaptadores Bluetooth locais e com ESPHome Bluetooth Proxy (`active: true`) no Home Assistant**.

---

## 2. Descoberta (Scan / Advertising)

- O app executa um scan BLE sem filtro de Service UUID por 5 segundos (`ble.startScanWithOptions([], { reportDuplicates: true })`).
- Um dispositivo é reconhecido como ventilador Aliseu se o **Local Name** (após `name.replace(" ", "")`) for exatamente um de:
  - `"ALISEU"`
  - `"Aliseu"`
  - `"aliseu"`
- **Identificador salvo:** endereço MAC BLE (`dev.address` no Android / UUID no iOS).
- **Sem pareamento/bonding no SO:** A conexão é GATT direta, sem PIN e sem pareamento nas configurações do Android.
- **Conexão exclusiva (1 cliente por vez):** Apenas um dispositivo central pode estar conectado ao ventilador por vez. Enquanto houver uma conexão ativa, o ventilador não aparece em novas buscas.

---

## 3. Serviços e Características GATT

O app suporta **duas variantes de módulo BLE** usadas nos ventiladores Aliseu:

| Variante | Service UUID (16-bit) | Service UUID (128-bit completo) | Characteristic UUID (16-bit) | Characteristic UUID (128-bit completo) | Modo de Escrita |
|---|---|---|---|---|---|
| **Módulo Novo (padrão)** | `1000` | `00001000-0000-1000-8000-00805f9b34fb` | `1001` | `00001001-0000-1000-8000-00805f9b34fb` | `Write Without Response` |
| **Módulo Antigo (legado / HM-10)** | `ffe0` | `0000ffe0-0000-1000-8000-00805f9b34fb` | `ffe1` | `0000ffe1-0000-1000-8000-00805f9b34fb` | `Write Without Response` |

### Detecção do módulo
- No Android, após conectar, o app verifica se o serviço `ffe0` está presente na lista de serviços GATT do dispositivo; se estiver, usa `ffe0`/`ffe1`, caso contrário usa `1000`/`1001`.
- No iOS, o app tenta escrever em `1000`/`1001` e, em caso de erro, faz fallback para `ffe0`/`ffe1`.
- Para a nova aplicação em Python/Home Assistant, basta inspecionar os serviços GATT descobertos na conexão (`client.services`): se existir `00001001-0000-1000-8000-00805f9b34fb`, usar `1001`; se existir `0000ffe1-0000-1000-8000-00805f9b34fb`, usar `ffe1`.

### Autenticação e Leitura de Estado
- **Autenticação / criptografia:** Nenhuma. Os comandos são enviados em texto claro imediatamente após conectar ao GATT.
- **Leitura de estado / notificações:** O app **nunca** chama `ble.read()` nem `ble.startNotification()`. O controle é **unidirecional e stateless** (equivalente aos botões do controle remoto RF 433 MHz IC55, cujo retorno ao usuário são os beeps do ventilador).

---

## 4. Tabela de Comandos

Cada comando é **1 único byte ASCII** enviado via `Write Without Response` (`response=False` no `bleak`):

| Função | Botão no App | ASCII | Hex | Decimal | Comportamento descrito no app | Cooldown na UI |
|---|---|---|---|---|---|---|
| **Luz** | `btnLuz` | `'P'` | `0x50` | `80` | Liga ou desliga a luz (toggle) | 500 ms |
| **Ventilador** | `btnVentilador` | `'M'` | `0x4D` | `77` | Liga ou desliga o motor do ventilador (toggle) | 500 ms |
| **Velocidade** | `btnVelocidade` | `'V'` | `0x56` | `86` | Alterna velocidade: 1 beep = Máxima, 2 beeps = Média, 3 beeps = Mínima | 500 ms |
| **Reversão** | `btnReverso` | `'R'` | `0x52` | `82` | Inverte o sentido das pás (exaustão/ventilação) | 4000 ms |
| **Timer** | `btnTimer` | `'T'` | `0x54` | `84` | Desligamento automático: 1 beep = 1h, 2 beeps = 2h, 3 beeps = 4h, beep longo = ligado contínuo | 500 ms |

---

## 5. Recomendações para Integração Home Assistant + ESPHome Bluetooth Proxy

1. **ESPHome Bluetooth Proxy:**
   - Deve estar configurado com `active: true` em `bluetooth_proxy:` para suportar conexões GATT e escritas de características.
2. **Gerenciamento de Conexão (Connect-on-Demand):**
   - Como o ventilador aceita apenas **1 conexão por vez** e cada ESPHome Bluetooth Proxy possui limite de conexões ativas simultâneas (normalmente 3), **não mantenha conexão persistente**.
   - Padrão recomendado: ao receber um comando, conectar usando `bleak-retry-connector` (`establish_connection`) via `homeassistant.components.bluetooth.async_ble_device_from_address`, enviar o byte com `write_gatt_char(char_uuid, bytes([cmd]), response=False)`, respeitar o cooldown (500 ms ou 4000 ms para `'R'`) e desconectar (ou desconectar após um breve timeout de inatividade, ex.: 5–10 s, para agrupar múltiplos cliques seguidos).
3. **Modelagem de Entidades no Home Assistant:**
   - Como o protocolo não retorna estado real do hardware:
     - **Entidades `button` (sempre precisas):** `Luz (Toggle)`, `Ventilador (Toggle)`, `Mudar Velocidade`, `Inverter Sentido`, `Timer`.
     - **Entidades `light` / `fan` (opcional):** possíveis com `assumed_state = True` (estado otimista), sabendo que comandos feitos pelo controle remoto físico 433 MHz ou pelo interruptor da parede dessincronizam o estado assumido.
4. **Config Flow (Adicionar Ventiladores):**
   - Descoberta automática no `manifest.json` do custom component usando `bluetooth` matcher por `local_name`: `"ALISEU"`, `"Aliseu"`, `"aliseu"` (e fallback para adição manual por endereço MAC).

---

## 6. Pontos em Aberto (Para Validar com Hardware Real)

Como esta análise é puramente estática (baseada no APK), vale validar em um ventilador físico:
- **Advertising:** Se o módulo anuncia algum `service_uuid` (`1000` ou `ffe0`) no pacote de advertising ou apenas o `local_name` (`ALISEU`).
- **Propriedades GATT:** Se as características `1001` ou `ffe1` expõem `READ`/`NOTIFY` no firmware (mesmo que o app oficial ignore).
- **Comandos extras:** Se o firmware aceita comandos adicionais não usados na UI do app oficial.
