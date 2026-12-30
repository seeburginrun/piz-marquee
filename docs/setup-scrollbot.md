# Scroll Bot setup

piz-marquee also drives a Pimoroni **Scroll Bot**: a Pi Zero W with a Scroll pHAT HD
(17×7 LEDs) inside the coral acrylic robot. The LED panel is the bot's mouth, so instead of a
split-flap board it shows a clock, mouths (teeth, smile, frown, tongue, surprised, yawn), a
talking waveform, weather icons, rain, a 17-hour temperature graph, a heartbeat for Unraid, an
equaliser for Plex, and scrolling text where words are needed.

It has its own admin page at `http://scrollbot.local:8080/admin`, with a live model of the bot,
buttons to trigger animations, quick messages, playlist and config editing, settings and maintenance.

```
 ┌──────────── Pi Zero W (Pi OS Lite 32-bit) ───────────┐
 │ pi-marquee-web     Python :8080, admin page + API       │
 │      └─ sources: Open-Meteo, Home Assistant, Unraid,   │
 │                  Tautulli, family dates                 │
 │ pi-marquee-scroll  plays the playlist on the LEDs (I2C) │
 └────────────────────────────────────────────────────────┘
```

## 1. Build the bot

Follow Pimoroni's Scroll Bot assembly guide for the acrylic. Two things matter for the software:

- The Scroll pHAT HD sits on the Pi Zero W's GPIO header. The Zero needs a soldered header (or a
  "WH" model with one fitted).
- Power is the Zero's **PWR IN** micro-USB (the one nearest the corner), 5V 2.5A is plenty.

## 2. Flash the SD card

In **Raspberry Pi Imager**:

1. Device: **Raspberry Pi Zero**. (The Zero W can't run the 64-bit OS.)
2. OS: **Raspberry Pi OS (other) → Raspberry Pi OS Lite (32-bit)**.
3. Customisation:
   - hostname `scrollbot`, user `pi` and a password you keep in your password manager
   - **Wi-Fi: required**, as the Zero W has no Ethernet. It only does **2.4 GHz**, so pick an SSID
     that offers 2.4 GHz, and set the country to `GB`
   - time zone `Europe/London`
   - **SSH: public-key only**, paste `id_ed25519.pub`
4. Write with verification on.

First boot on a Zero is slow: allow 3–5 minutes before trying SSH. Give it a fixed IP (a DHCP reservation on your router) and,
if it is on another VLAN from your PC, allow TCP 22 and 8080 to it (see setup-splitflap.md).

```bash
ssh -i ~/.ssh/id_ed25519 pi@scrollbot.local
sudo apt update && sudo apt full-upgrade -y && sudo reboot
```

An upgrade on a Zero takes a while. Let it finish; don't pull the power.

## 3. Install

Download `scrollbot.zip` from the [latest release](https://github.com/seeburginrun/piz-marquee/releases/latest),
copy it across and run the installer (it already knows it's for the Scroll Bot). A zip install
can't use the **Update** button, which needs a git clone: to update, install a newer zip the same way.

```bash
scp -i ~/.ssh/id_ed25519 scrollbot.zip pi@scrollbot.local:~/
ssh -i ~/.ssh/id_ed25519 pi@scrollbot.local
sudo apt install -y unzip && unzip -o scrollbot.zip && cd scrollbot
sudo bash install.sh
sudo reboot
```

The installer:

- installs Python, Flask/Waitress, numpy and smbus2 from apt (nothing is compiled on the Zero)
- turns on I2C and adds you to the `i2c` group
- creates a small Python venv with Pimoroni's `scrollphathd` library
- installs `pi-marquee-web` and `pi-marquee-scroll` (no browser, no desktop)
- starts from the Scroll Bot example playlists: `bedroom`, `kitchen`, `homelab`
- locks SSH to keys only, and asks for the admin page password

After the reboot the mouth shows a dim line while it waits for the web service, then starts the
playlist. Check the pHAT is seen on the I2C bus:

```bash
i2cdetect -y 1        # a "74" in the grid is the Scroll pHAT HD
```

## 4. Configure

Open `http://scrollbot.local:8080/admin` and log in as `admin`.

- **Content → sources.yaml**: the same settings as the split-flap board (weather location, Home Assistant
  token, Unraid URL and API key, Tautulli). You can copy the `sources.yaml` from the split-flap board as is.
- **Content → playlists**: edit, press **Preview** to see what would play now (the bot model plays it
  too), then **Save** and **Make active**.
- **Settings**: brightness (start around 50%: the LEDs are bright behind the acrylic), scroll speed,
  how often the fun animations appear, screen-off times (it yawns and goes dark), and
  **Upside down** if text on your bot reads the wrong way up.

### Page types

Every item can have `when: {days: [mon, fri], hours: "07:00-08:30"}` and `label: "Wake up"`.
Items with nothing to say are skipped.

| Type | Shows | Options |
|---|---|---|
| `clock` | `13:05`, colon blinking | `secs` |
| `weather` | icon + temperature; rain drops when the chance is high; 17-hour temperature graph | `show: now \| tomorrow`, `describe`, `rain`, `rain_over` (default 50), `say_rain`, `graph` |
| `bins` | bin icon + day, then which bins | `within_days` (default 1) |
| `countdown` | `9D`, then `TO HALLOWEEN`; teeth on the day | `events`, `within_days`, `max` |
| `birthdays` | days to go; on the day a gasp, talk and `HAPPY BIRTHDAY` | `within_days` |
| `weekday` | today's (or tomorrow's) activities | `days: {mon: "SWIMMING 5PM"}`, `day` |
| `docker` | frown and the stopped containers; silent when all are up | `only`, `ignore`, `quiet_when_ok` |
| `unraid` | heartbeat while the array is started; frown and the reason if not | `detail`, `secs` |
| `plex` | equaliser and what's playing; silent when idle | |
| `jellyfin` | the same, for Jellyfin | |
| `air` | the air quality index, and a frown when it's poor | `over` (stay silent up to this index) |
| `pollen` | the worst pollen today and its level (Europe only) | `min`: low, moderate, high |
| `drawing` | a picture you drew on the admin page | `name`, `secs`, `text` (up to 4 characters beside a 7-column icon) |
| `homeassistant` | any HA template as scrolling text, with a mouth chosen by HA | `lines` or `template`, `mood` |
| `labman` | a surprised face for urgent problems, then labman's headline and the first problem; silent otherwise | `only` (`critical` or `warning`), `quiet_when_ok` |
| `calendar` | today's and tomorrow's events from Home Assistant calendars and the `ical` addresses in one scrolling line | `calendars`, `days`, `anim` |
| `text` | your words | `text`, `anim` (play first), `talk` (waveform first) |
| `big` | up to 4 characters, static (e.g. `ON`, `12°`) | `text`, `secs` |
| `animation` | one animation | `name`: teeth, smile, frown, surprised, tongue, yawn, wave, equaliser, heartbeat, rain, plasma |

`mood` makes the mouth react to the house. Its template should render to an animation name or
nothing, for example:

```yaml
  - type: homeassistant
    lines: ["INSIDE {{ states('sensor.nest_thermostat_current_temperature') }}°"]
    mood: "{{ 'frown' if states('sensor.nest_thermostat_current_temperature') | float(20) < 17 else 'smile' }}"
```

## 5. Using it

- **Make it do something**: the buttons play an animation on the bot straight away.
- **Say something**: the mouth flashes, gasps, talks, then scrolls the message. It repeats every few
  minutes (Settings: `message_repeat_minutes`) until the time you chose is up. **Stop** clears it.
- **Draw your own**: draw a picture on the 17 × 7 grid with bright and dim lights. Save it, show it for
  10 seconds, or add it to the playlist.
- The model of the bot on the admin page **follows the real bot**: it shows what the mouth is
  showing right now. Clicking a playlist item, Preview or the arrows plays it on the model only,
  for 30 seconds, then it goes back to following.

## Troubleshooting

| Problem | Fix |
|---|---|
| Mouth stays dark | `journalctl -u pi-marquee-scroll -b`. "Cannot open the Scroll pHAT HD" means I2C is off or the pHAT isn't seated: run `i2cdetect -y 1` |
| Dim line that never changes | The mouth can't reach the web service: `systemctl status pi-marquee-web` |
| Text upside down | Settings → Mouth orientation → Upside down |
| Wi-Fi drops | The Zero W is 2.4 GHz only; check the Wi-Fi tile in Maintenance (-70 dBm or worse is weak) |
| Pages slow to load in the admin page | Normal on a Zero for the first load; the board data itself refreshes every 30 s |

Always shut down from **Maintenance → Shut down** (or `sudo poweroff`) before unplugging, and wait
for the green LED to stop flashing.

## Trying it without the hardware

On any machine with Python:

```bash
mkdir -p config && cp config.example/sources.yaml config/ && cp -r config.example/scroll/. config/
MARQUEE_DEVICE=scroll MARQUEE_CONFIG=./config python3 app/server.py   # admin on :8080
python3 bin/scrollbot.py --terminal                                         # the mouth in your terminal
```

`scrollbot_sim.py` (in `tools/` in the repository, or the package folder) shows all the visuals on any computer, without a server.
