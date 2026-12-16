# The in-car computer (optional)

You can run the MCP server on a laptop at home and reach the car's ESP32 over your home Wi-Fi. If you want the AI to reach the car anywhere, put a small computer in the car:

| | Raspberry Pi 4/5 | Jetson Orin Nano |
|---|---|---|
| Runs the MCP server | Yes | Yes |
| Runs a local model | Small ones, slowly | Usable 3–8B models |
| Power draw | 3–6 W | 7–15 W |

## Setup

1. Install Raspberry Pi OS Lite or JetPack. Power it from a 12 V→5 V USB-C converter on an **ignition-switched or timer-cut** feed, so it doesn't drain the battery.
2. Give it internet: a USB LTE modem or a phone hotspot. Make it a Wi-Fi access point too (`nmcli dev wifi hotspot`) and point the ESP32's `WIFI_SSID` at it, so the box and the computer always find each other.
3. Clone this repo, `pip install -r requirements.txt`, copy and edit `aac.yaml` (`box.url: http://aac.local`).
4. Plug in the ELM327 or the xj_bridge Nano by USB for engine data.
5. Run the server at boot with systemd:

```ini
# /etc/systemd/system/aac.service
[Unit]
Description=AI Automotive Computer MCP server
After=network-online.target

[Service]
WorkingDirectory=/home/pi/AI-Automotive-Computer
ExecStart=/home/pi/AI-Automotive-Computer/.venv/bin/python -m aac.server --http
Restart=always
User=pi

[Install]
WantedBy=multi-user.target
```

```sh
sudo systemctl enable --now aac
```

6. Add the tunnel from [connect-ai.md](connect-ai.md) as a second service.

7. Optional: add a mic and speaker and talk to the car. See [voice.md](voice.md).
