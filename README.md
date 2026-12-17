# AI Automotive Computer

Give any AI the keys to your car, with the safety rules built into the hardware.

An ESP32 relay box wires into your car's switch circuits (ignition, starter, locks, windows, lights, wipers), and optionally onto its **CAN bus**. An MCP server lets any AI that speaks MCP use the car: Claude, ChatGPT, Grok, Cursor, Codex, a local model. The AI also gets live engine data and fault codes, through OBD-II over CAN, an ELM327, or the 1991–95 Chrysler OBD1 bridge.

**Aftermarket EFI:** MegaSquirt/MicroSquirt, Holley (HP, Dominator, Terminator X, Sniper), Haltech, Speeduino and rusEFI plug in as **connectors**. Pick yours with the builder and the AI reads that ECU's live data over CAN. Your ECU keeps running the engine; this project only reads it.

Inspired by Muhammad Zulali's [xj-scanner](https://github.com/MZULALI/xj-scanner) and his "Claude built my 1994 Jeep a brain" video. His OBD1 Jeep scanner is built in here as one of the engine adapters. This version is vehicle-agnostic: you describe your car's wiring in one file.

```
  any AI ──MCP──▶  aac server  ──Wi-Fi/HTTP──▶  ESP32 relay box ──▶ car's switch wires
 (Claude, ChatGPT, (laptop, Pi,                  (safety rules       (ignition, starter,
  Grok, local...)   Jetson)                       live here)          locks, windows...)
                       │
                       │                         └──CAN──▶ car's CAN bus (OBD-II, body, speed)
                       └──USB/BT──▶ engine computer (OBD-II ELM327, or 1991-95 Chrysler OBD1)
```

## Try it now, no car needed

```sh
git clone https://github.com/harborapps/AI-Automotive-Computer && cd AI-Automotive-Computer
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m aac.cli --sim demo        # unlock, lights, remote start, stop, lock on a simulated car
```

Then hook the simulator to Claude (or any MCP client) and ask it to start the car:

```json
{ "mcpServers": { "car": {
    "command": "/full/path/to/AI-Automotive-Computer/.venv/bin/python",
    "args": ["-m", "aac.server", "--sim"],
    "cwd": "/full/path/to/AI-Automotive-Computer" } } }
```

## Pick your ECU: the connector builder

```sh
python -m aac.build                              # step-by-step wizard
python -m aac.build --list                       # everything available
python -m aac.build --add megasquirt --can box   # MegaSquirt via the ESP32's CAN port
python -m aac.build --add holley:serial=123456 --can python-can --channel can0
python -m aac.build --add rusefi --can sim       # try it on the simulator right now
```

The builder checks your picks fit together (one CAN bus runs at one speed) and self-tests each connector. It then writes `aac.yaml`, the firmware's `build_config.h` (bus speed, listen-only mode, and the ECU's speed signal so the box can refuse to start while moving), and `build/SETUP.md` with the exact steps for your ECU.

| Connector | For |
|---|---|
| `megasquirt` | MegaSquirt MS2/MS3/MS3-Pro, MicroSquirt, MSPNP |
| `holley` | Holley HP, Dominator, Terminator X / X Max, Sniper (Racepak CAN output) |
| `haltech` | Haltech Elite, Nexus |
| `speeduino` | Speeduino on Teensy/STM32 boards |
| `rusefi` | rusEFI, FOME, epicEFI boards |
| `obd2-can`, `obd2-elm327` | Factory ECUs, over CAN or through an ELM327 |
| `chrysler-sbec` | 1991–95 Chrysler/Jeep OBD1 |

ECU connectors are read-only: no tune changes, ever. Adding a new ECU is one folder; see [connectors/README.md](connectors/README.md).

## What the AI can do

| Tool | What it does |
|---|---|
| `car_status`, `list_controls` | Battery, engine running, start state, run timer, every relay |
| `read_engine_data`, `read_fault_codes` | Live engine data and trouble codes (needs an engine adapter) |
| `lock_doors`, `unlock_doors`, `move_windows`, `headlights`, `wipers`, `honk` | The everyday controls |
| `set_control`, `press_control` | Any channel you wired, by name |
| `start_engine`, `stop_engine` | Remote start/stop. **Needs `confirm=true`**, so the AI must ask you first |
| `extend_run_time` | Keep a remote-started engine running another 15 minutes |
| `emergency_stop` | Release every relay at once |
| `clear_fault_codes` | Erase codes. Needs `confirm=true` |
| `can_status`, `can_list_ids`, `can_capture`, `can_decode` | Watch the CAN bus: every ID, rates, moving bytes, DBC-decoded signals |
| `can_record_baseline`, `can_find_changes` | Find an unknown signal: record, press the button, see which bytes changed |
| `obd_query`, `read_vin` | Raw OBD-II over CAN, and the VIN |
| `can_action` | Send a named CAN command you set up (lock, unlock, lights...) |
| `can_send_frame`, `can_send_signal` | Raw frame or DBC signal, allow-listed IDs only. **Needs `confirm=true`** |

## Safety

These limits run **on the ESP32 itself**, so no AI, script or bug on the computer side can get around them:

- **The starter can't be switched directly.** Only the start sequence uses it: ignition on, 2 s fuel prime, one timed crank (1.5 s, hard limit 3 s), then a check that the engine is running. If it doesn't run, the ignition goes off. There's a 15 s cooldown between attempts.
- **Remote-started engines switch off after 15 minutes** unless kept alive, and switch the ignition off if the engine stalls.
- **Momentary controls always release** (locks 0.6 s, windows 8 s max), even if Wi-Fi drops mid-press.
- **Paired relays are never on together** (window up/down, lock/unlock), with an 80 ms gap between them.
- **An inhibit input** (hidden switch or hood pin) blocks every command except "off". Use it when a mechanic has the car.
- **All relays are off at power-up**, before Wi-Fi even starts. Every API call needs a token.

The CAN bus is **listen-only by default**: the box can't send or even acknowledge a frame. When you turn transmit on, it sends only named actions you configured, allow-listed raw IDs and read-only OBD-II requests, with a rate limit. With a speed signal configured, the box itself refuses to start or switch on the ignition while the car moves. Details in [docs/can.md](docs/can.md).

The computer side adds more checks: start/stop/clear-codes ask you first, ignition commands are refused while engine data shows the car moving, remote start can be turned off, and every command is logged to `logs/aac_audit.jsonl`.

**Wire the ignition relay in parallel with the key**, like a commercial remote starter (see [docs/wiring.md](docs/wiring.md)). Then the box can only *add* ignition. It can never cut power to an engine someone started with the key and is driving. Read [docs/safety.md](docs/safety.md) before you connect anything to a car.

## Building the real thing

1. **Parts (~$30–60):** ESP32 dev board, 8-channel relay board (5 V coil, opto-isolated), 12 V→5 V buck converter, inline fuse, 100k + 22k resistors, wire, Posi-Taps or T-taps. Optional: SN65HVD230 CAN transceiver (~$3) for the CAN bus, ELM327 adapter for engine data on non-CAN cars, Raspberry Pi or Jetson as the in-car computer.
2. **Find your car's wires.** Use a wiring diagram for your exact model and a multimeter. [docs/wiring.md](docs/wiring.md) explains what to look for on each circuit.
3. **Edit [`firmware/aac_esp32/config.h`](firmware/aac_esp32/config.h)** to match: one line per relay, with pin, kind and role.
4. **Flash it:** copy `secrets.example.h` to `secrets.h`, set Wi-Fi and the token, upload with the Arduino IDE (board "ESP32 Dev Module").
5. **Bench-test before the car:** power it from a 12 V supply and click every relay from the web panel at `http://aac.local/`.
6. **Copy `aac.example.yaml` to `aac.yaml`**, set `box.url` and `box.token`, then run `python -m aac.cli status`.
7. **Connect your AI.** [docs/connect-ai.md](docs/connect-ai.md) covers Claude Desktop, Claude Code, ChatGPT, Grok and others.
8. **Optional: talk to it.** Add a mic and speaker to the in-car computer and run `python -m aac.voice` ([docs/voice.md](docs/voice.md)). "Emergency stop" works by voice, and starting the engine needs your spoken yes.

Or open this repo in Claude Code or Codex and say **"Help me build this for my car."** [AGENTS.md](AGENTS.md) walks the agent through it with you.

## What's in here

| Path | What |
|---|---|
| `firmware/aac_esp32/` | ESP32 relay box: `logic.h` (relay safety rules), `can_logic.h` (CAN rules, ISO-TP), `config.h` (your wiring), web panel |
| `firmware/xj_bridge/` | Arduino Nano bridge for 1991–95 Chrysler/Jeep OBD1, from xj-scanner |
| `firmware/test/` | Tests for the safety logic that run on any computer |
| `aac/` | MCP server, CLI, simulator, ESP32 client, engine adapters |
| `aac/can/` | CAN backends (ESP32, python-can, simulated car bus), OBD-II, capture/diff, DBC |
| `aac/connectors.py`, `aac/build.py` | Connector runtime, and the builder |
| `connectors/` | One folder per ECU integration: manifest, DBC or decoder, setup guide |
| `docs/` | Wiring, CAN bus, safety, connecting AIs, in-car computer setup |
| `tests/` | Python tests (`pytest`) |

## Tests

```sh
.venv/bin/pip install -r requirements-dev.txt && .venv/bin/pytest -q
for t in logic can; do g++ -std=c++17 -I firmware/aac_esp32 firmware/test/test_$t.cpp -o /tmp/$t && /tmp/$t; done
```

CI runs both and compiles the ESP32 and Nano firmware on every push.

## Credits and license

ECU protocol sources are credited in [connectors/README.md](connectors/README.md). rusEFI's DBC (GPLv3) is included unchanged; the Holley test capture comes from 350SBC/AutoDashBackEnd (MIT).

The OBD1 engine adapter (`aac/engine/xj/`, `firmware/xj_bridge/`) comes from [xj-scanner](https://github.com/MZULALI/xj-scanner) by Muhammad Zulali. Its parameter tables come from [ChryslerScanner](https://github.com/laszlodaniel/ChryslerScanner) by László Dániel. Both are GPLv3, so this project is GPLv3 too.

This is a hobby project that switches real circuits in a real vehicle. Check your local laws on remote starting and idling. You use it at your own risk.
