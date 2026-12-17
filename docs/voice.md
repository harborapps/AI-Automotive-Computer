# Talk to the car (optional)

`python -m aac.voice` turns the in-car computer into a hands-free assistant, built on [Pipecat](https://github.com/pipecat-ai/pipecat). You speak, it answers out loud and uses the same tools as the MCP server.

| Piece | Runs where | Notes |
|---|---|---|
| Speech to text: Whisper | On the computer | `--whisper tiny.en` on a Pi 4, `base.en` (default) on a Pi 5, `small.en` on a Jetson |
| The AI: Claude (default) | Anthropic's API | Needs `ANTHROPIC_API_KEY` and internet |
| The AI: Ollama (`--llm ollama`) | On the computer | No internet needed. A Jetson runs `qwen2.5:3b` or similar; a Pi is slow |
| Voice: Piper | On the computer | `--voice en_US-ryan-high` (default) |

Whisper and Piper download their models the first time they run, so do that once with internet.

## Setup

1. A USB microphone (or a USB speakerphone, which handles echo best) and a speaker. Check them with `arecord -l` and `aplay -l`.
2. Install:
   ```sh
   sudo apt install portaudio19-dev
   .venv/bin/pip install -r requirements-voice.txt
   export ANTHROPIC_API_KEY=sk-ant-...
   ```
3. Try it on the simulator first: `.venv/bin/python -m aac.voice --sim`. Say "lock the doors", "what's the battery at", "start the engine".
4. Then the real car: `.venv/bin/python -m aac.voice`.

## What's different about voice

Everything the firmware and `aac.yaml` enforce still applies. Voice adds two rules in code, because a speaker can mishear:

- **"Emergency stop"** (or "stop everything") releases every relay right away, before the AI even sees what you said.
- **Starting or stopping the engine needs your spoken yes.** The car asks, and the next thing you say must be a clear yes ("yes", "yeah", "go ahead"). Anything else cancels. The AI cannot set the confirmation on its own.

Voice offers the everyday tools only: status, engine data, fault codes, locks, windows, lights, horn, start/stop, extend run time and emergency stop. CAN tools and clearing fault codes stay with the MCP server, where you can read what's happening.

## Run it at boot (optional)

```ini
# /etc/systemd/system/aac-voice.service
[Unit]
Description=AI Automotive Computer voice
After=network-online.target sound.target

[Service]
WorkingDirectory=/home/pi/AI-Automotive-Computer
Environment=ANTHROPIC_API_KEY=sk-ant-...
ExecStart=/home/pi/AI-Automotive-Computer/.venv/bin/python -m aac.voice
Restart=on-failure
User=pi

[Install]
WantedBy=multi-user.target
```
