# For the agent

This repo lets an AI use a real car through an ESP32 relay box (`firmware/aac_esp32`) and an MCP server (`aac/`). You may be helping someone **build** it for their car, **develop** the code, or **use** the car through the MCP tools. People who build this may not have used a multimeter before. Go one step at a time, wait for them to report what they see, and explain in plain words.

## Start here

| The person wants to… | Follow |
|---|---|
| Build it for their car | [.claude/skills/build/SKILL.md](.claude/skills/build/SKILL.md) |
| Connect an AI to it | [docs/connect-ai.md](docs/connect-ai.md) |
| Talk to the car by voice | [docs/voice.md](docs/voice.md) (`aac/voice.py`, Pipecat) |
| Add their ECU (MegaSquirt, Holley, Haltech, Speeduino, rusEFI...) | `python -m aac.build`, then `build/SETUP.md`. New ECU type: [connectors/README.md](connectors/README.md) |
| Change the code | "Developing" below |

Reference: [docs/wiring.md](docs/wiring.md), [docs/can.md](docs/can.md), [docs/safety.md](docs/safety.md), [docs/in-car-computer.md](docs/in-car-computer.md). For 1991–95 Chrysler/Jeep OBD1 engine data, the walkthrough is in [xj-scanner](https://github.com/MZULALI/xj-scanner); its code is vendored in `aac/engine/xj` and `firmware/xj_bridge`.

## Rules

1. **Safety rules belong in the firmware.** Relay rules go in `firmware/aac_esp32/logic.h`, CAN rules in `can_logic.h`. Anything that must hold no matter which client sends the command goes there, never only in Python. Then mirror the change in the Python port (`aac/sim.py` / `aac/can/core.py`) and add the same scenario to both C++ and Python tests (`test_logic.cpp`/`test_sim.py`, `test_can.cpp`/`test_can_core.py`).
2. **Never weaken a limit to make something work.** That includes the starter interlock, crank and run timeouts, partner dead time, inhibit, and confirmations. If the person wants a limit changed, explain what it protects, then change the value in `config.h` or `aac.yaml`, not the logic.
3. **Bench before car.** The box gets a 12 V bench supply and every relay is clicked from the web panel before any wire goes into the vehicle.
4. **Measure, don't guess wires.** Get the wiring diagram for their exact year, model and trim. Confirm each wire with a meter (what it reads at rest, and when the switch is pressed) before tapping it. Wire color alone is not evidence.
5. **Ignition and starter go in parallel with the key**, never in series. Keep the neutral-safety switch in the starter path. Don't set up remote start on a manual transmission without a real neutral interlock.
6. **When you use the car's tools:** say what you'll do before doing it. Never pass `confirm=true` unless the person agreed in this conversation. Don't remote-start where the car might be in a garage. Use `emergency_stop` if anything looks wrong.
7. **Don't guess at a diagnosis** from engine data. Report what the data shows and what it doesn't.
8. **CAN: read freely, send carefully.** Never make up frames to send. Never suggest allow-listing brake, steering, throttle, airbag or transmission IDs. Transmit stays off until the owner has verified the frames they need. To find a signal, use baseline + find-changes with the person pressing the button, and repeat to confirm. See [docs/can.md](docs/can.md).
9. **ECU connectors stay read-only.** Never add writes to an aftermarket ECU (tune tables, fuel, spark, rev limits) or suggest changes as if you'd apply them. Point to the ECU's own tuning software. A new connector needs a primary source (the maker's docs, the ECU's own code, or a real capture) and a known-bytes test.

## Developing

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -q                                                         # Python + simulator
for t in logic can; do g++ -std=c++17 -Wall -Wextra -Werror -I firmware/aac_esp32 firmware/test/test_$t.cpp -o /tmp/$t && /tmp/$t; done
.venv/bin/python -m aac.cli --sim demo                                       # end-to-end on the simulator
.venv/bin/python -m aac.server --sim                                         # MCP over stdio, simulated car
```

- `aac/voice.py`: the Pipecat voice agent. Its `VoiceGuard` (emergency-stop phrase, spoken-yes check) is tested in `tests/test_voice.py` without Pipecat.
- `aac/car.py`: what every tool does, plus the policy and audit log. `aac/server.py` only registers the tools.
- `aac/box.py`: ESP32 HTTP client. `aac/sim.py`: the Python port of `logic.h`, plus a pretend car.
- `aac/can/`: `core.py` (port of `can_logic.h`), backends in `__init__.py` (`box`, `python-can`, `sim`), `simbus.py` (simulated car bus with ECUs), `obd.py`, `analysis.py` (capture, diff, DBC).
- `connectors/` + `aac/connectors.py` + `aac/build.py`: pluggable ECU integrations and the builder that writes them into `aac.yaml` and `firmware/aac_esp32/build_config.h`. `python -m aac.build --check` self-tests them all.
- `aac/engine/`: engine-data adapters (`none`, `demo`, `obd2`, `can_obd2`, `xj_sbec`, `connectors`). A new adapter implements `read`, `summary`, `codes` and optionally `clear_codes`.
- The MCP SDK is v2 (`mcp.server.mcpserver.MCPServer`), not v1's FastMCP.
- Keep the firmware dependency-free (ESP32 Arduino core only).
