# Split-flap board

A split-flap (Solari) display for a Raspberry Pi 4 and the official 7" touchscreen.
The Pi runs Raspberry Pi OS Lite with no desktop: a tiny Wayland compositor (Cage)
starts Chromium full screen on the board, and a small Python service serves the board
data plus an admin page you open from any browser on your network.

```
 ┌──────────── Raspberry Pi 4 (Pi OS Lite) ─────────────┐
 │  pi-marquee-kiosk:  Cage ─▶ Chromium ─▶ /board         │  7" DSI screen
 │  pi-marquee-web:    Python :8080                       │
 │     ├─ /board, /api/board   (kiosk, localhost)        │
 │     ├─ /admin               (password, from your LAN) │
 │     └─ sources ─▶ Open-Meteo, Home Assistant,         │
 │                   Unraid API, Tautulli                │
 │  config/  settings.yaml  sources.yaml  playlists/*.yaml│
 └───────────────────────────────────────────────────────┘
```

The split-flap animation is [hardikpandya/solari-split-flap](https://github.com/hardikpandya/solari-split-flap)
(MIT). The installer downloads a pinned copy and adds `/ % + ° ( ) & #` to its character drum.

---

Want to try it first without the Pi? See [the VMware guide](vmware.md) for a VMware Workstation VM.
Running it on a Pimoroni Scroll Bot (Pi Zero W) instead of a screen? See [the Scroll Bot guide](setup-scrollbot.md).
A Unicorn HAT HD on a Pi 3? See [the Unicorn guide](setup-unicorn.md).

## 1. What you need

| Item | Notes |
|---|---|
| Raspberry Pi 4 | Any RAM size; 2GB+ is comfortable for Chromium |
| Official 7" Touch Display | The original 800×480 one, or Touch Display 2 (see `--display=td2`) |
| 32GB microSD | A1/A2 rated if you have one |
| Official 5.1V 3A USB-C PSU | The Pi powers the screen too, so a weak supply causes under-voltage |
| Case or stand | Optional. The SmartiPi Touch style cases suit this well |
| Speaker | Optional, for the flap click sound (3.5mm jack) |

## 2. Physical assembly (original 7" display)

Do all of this with the power **off**.

1. Lay the display face down on a soft cloth.
2. Ribbon cable: on the display's driver board the wide ribbon is usually already fitted. Take the
   other end to the Pi's **DISPLAY** connector (the one next to the micro-HDMI ports and away from the
   USB ports; the other similar connector is CAMERA). Gently lift the connector's latch, slide the ribbon
   in with its bare metal contacts facing the contacts inside the connector (the blue stiffener faces
   the other way), push it fully home and press the latch down.
3. Mount the Pi on the four standoffs on the back of the display, ports facing outward.
4. Power the screen from the Pi with the two jumper wires that came with it:
   - display **5V** → Pi **pin 4** (5V)
   - display **GND** → Pi **pin 6** (GND)

   Leave the SDA/SCL wires off. Pi 4 talks to the touch controller over the ribbon.
5. Insert the SD card (after flashing, below) and connect the USB-C PSU to the Pi only.

Touch Display 2 differs: it has a single 2-wire power lead to the same 5V/GND pins and comes with a
15-pin-to-22-pin ribbon option; use the 15-pin end on the Pi 4 DISPLAY port. Install with
`--display=td2`, which adds its overlay and rotates it to landscape.

## 3. Flash Raspberry Pi OS Lite with key-only SSH

On your Mac or PC:

1. If you don't have an SSH key, create one:
   ```bash
   ssh-keygen -t ed25519 -C "piz-marquee"
   cat ~/.ssh/id_ed25519.pub        # copy this line
   ```
   (A YubiKey-backed `ed25519-sk` key works too, if you want a hardware key.)
2. Open **Raspberry Pi Imager** → device **Raspberry Pi 4** → OS **Raspberry Pi OS (other)** →
   **Raspberry Pi OS Lite (64-bit)** → your SD card.
3. In the customisation steps set:
   - hostname `splitflap`
   - username `pi` and a password (needed for `sudo`, never for SSH)
   - Wi-Fi (or skip it and use Ethernet), time zone `Europe/London`, keyboard `gb`
   - **SSH: enabled, public-key authentication only**, paste your public key
4. Write the card, put it in the Pi, power on. First boot takes a couple of minutes and may reboot once.

Then from your computer:

```bash
ssh pi@splitflap.local
```

No password prompt means the key worked. Add a shortcut in `~/.ssh/config`:

```
Host splitflap
  HostName splitflap.local
  User pi
  IdentityFile ~/.ssh/id_ed25519
```

Give the Pi a fixed address with a DHCP reservation on your router,
so the admin URL never changes.

## 4. Update the OS

```bash
sudo apt update && sudo apt full-upgrade -y && sudo reboot
```

## 5. Install piz-marquee

Get piz-marquee onto the Pi. Clone it from GitHub (best, because the **Update piz-marquee**
button runs `git pull`):

```bash
sudo apt install -y git
git clone https://github.com/seeburginrun/piz-marquee.git ~/pi-marquee
```

or copy it from your computer:

```bash
scp -r pi-marquee pi@splitflap.local:~
```

Then on the Pi:

```bash
cd ~/pi-marquee
sudo bash install.sh                 # original 7" display
# sudo bash install.sh --display=td2 # Touch Display 2
```

The installer:

- installs `cage`, `chromium`, `wlr-randr`, Python Flask/Waitress/YAML (no desktop)
- copies the app to `/opt/pi-marquee` and creates `/opt/pi-marquee/config` from `config.example`
- installs two services: `pi-marquee-web` (port 8080) and `pi-marquee-kiosk` (Cage + Chromium on tty1)
- installs `/usr/local/sbin/pi-marquee-maint`, the only command the web service may run with sudo
- lets the service control the screen backlight (udev rule), caps the journal at 50MB
- turns off SSH password login **if** `~/.ssh/authorized_keys` has a key (otherwise it warns and leaves it alone)
- asks you for the admin page password (user name is always `admin`)

Reboot once afterwards. The board should appear about 20 seconds after power-on.

## 6. Configure

Open `http://splitflap.local:8080/admin` and log in as `admin`.

**Content → sources.yaml** holds connection details:

| Section | What to fill in |
|---|---|
| `weather` | `lat`, `lon`, a short `name`. Uses Open-Meteo; no key needed |
| `homeassistant` | `url` and a long-lived token (HA → your profile → Security → Long-lived access tokens) |
| `labman` | `url` and `token` of a labman homelab monitor (optional; leave it out if you don't run labman) |
| `unraid` | `url` of the Unraid web UI and an API key (Settings → Management Access → API Keys). Unraid 7.2+ has the API built in; older versions need the Unraid Connect plugin |
| `tautulli` | `url` and API key, for the Plex now-playing page |
| `jellyfin` | `url` and API key (Jellyfin → Dashboard → API Keys) |
| `ical` | `urls`: iCal addresses for the calendar page, if you don't use Home Assistant |
| `displays` | your other Pis, so one message can go to them all |
| `family` | birthdays, countdowns and bin collection schedule |

Then open a playlist, press **Preview** to see exactly what each page will show (and any source
errors), **Save**, and **Make active**. Changes reach the screen within a few seconds.

### Playlists included

| Playlist | Shows |
|---|---|
| `home` | Morning hello, clock, weather (tomorrow's in the evening), bins the day before, house temps from HA, birthdays, countdowns, today's activities, Unraid containers only if one is down, Plex only if someone is watching, good night |
| `family` | Countdowns (Christmas, holidays, school terms), birthdays, bins, today's and tomorrow's kids' activities, who's home from HA, Saturday jobs, family rules |
| `homelab` | Unraid array, capacity, uptime and container count; any stopped containers; UP/DOWN for key services (Plex, *arr, SWAG, Authentik, Vaultwarden…); Plex streams; network status from HA |
| `custom` | Quotes, a guest notice, a Friday message |

### Writing pages

```yaml
pages:
  - type: text
    lines: ["^GOOD MORNING", "", "INSIDE|21°", "@KITCHEN"]
    hold: 10                                    # seconds on screen
    when: {days: [mon, tue, wed, thu, fri], hours: "06:30-08:30"}
```

| Markup | Effect |
|---|---|
| `^TEXT` | centred |
| `>TEXT` | right-aligned |
| `@TEXT` | right-aligned in the theme's accent colour |
| `LEFT\|RIGHT` | left part flush left, right part flush right |
| `{time} {weekday} {wd} {day} {month} {mon} {date} {year}` | filled in live (`text`, `clock`, `weekday` pages) |

| Type | Options |
|---|---|
| `text` | `lines: [...]`, or `wrap: "long text"` with optional `header` |
| `clock` | `lines` to change the layout |
| `weather` | `show: today \| tomorrow \| both`, `location: {name, lat, lon}` to override |
| `homeassistant` | `lines: [...]` (one HA template per line) or `template: \|` block; `skip_if_empty`, `drop_blank` |
| `birthdays` | `within_days` (default 30), `header` |
| `countdown` | `events: [...]` or uses `family.countdowns`; `within_days`, `header` |
| `bins` | `within_days` to show only near collection day |
| `weekday` | `days: {mon: [...], ...}`, `day: today \| tomorrow`, `header` |
| `unraid` | `title`, `include_docker` |
| `docker` | `mode: problems \| all \| running`, `only: [...]`, `ignore: [...]`, `quiet_when_ok`, `header` |
| `plex` | `skip_if_idle`, `show_user` |
| `jellyfin` | who's watching what on Jellyfin; `skip_if_idle`, `show_user` |
| `air` | the European air quality index and PM2.5; `over` shows the page only above that index |
| `pollen` | today's highest level of each pollen (Europe only); `min: low \| moderate \| high` |
| `labman` | urgent problems: the count, then the titles over as many rows as they need; `only` (`critical`, the default, or `warning` to include warnings), `show` (titles, default 3), `quiet_when_ok` (default true) |
| `calendar` | a page per day (TODAY, TOMORROW) from Home Assistant calendars and the `ical` addresses, times on the right; `calendars` (entity ids, for example `calendar.family`), `days` (default 2), `title`, `times` |

Home Assistant pages are rendered by HA's own template engine, so anything you can write in
Developer Tools → Template works, for example:

```yaml
  - type: homeassistant
    lines:
      - "^ENERGY TODAY"
      - "USED|{{ states('sensor.house_energy_today') | round(1) }} KWH"
      - "SOLAR|{{ states('sensor.solar_energy_today') | round(1) }} KWH"
      - "CAR|{{ states('sensor.ioniq_5_battery_level') }}%"
```

Check each entity ID in HA → Developer Tools → States; the ones in the examples are guesses.

The board has 16 columns by default, so keep labels short. Lower-case is converted to capitals,
and characters the drum can't show become spaces.

## 7. Admin page

- **Board** – live preview, playlist switcher, quick message (shown immediately for N minutes, with
  presets like DINNER IS READY), source health, and the pages in rotation.
- **Content** – edit `settings.yaml`, `sources.yaml` and playlists with validation, preview before
  saving, create/delete playlists. Saving keeps a `.bak` of the previous version.
- **Settings** – theme, grid size, spin style (Realistic spins through every letter, about 5s per
  page; Quick about 1.7s; Snappy about 0.7s), seconds per page, flip speed, sound, brightness and a
  night-time screen-off schedule.
- **Maintenance** – CPU temperature, memory, SD usage, uptime, under-voltage check, screen state;
  restart kiosk or web service, git-pull update, OS update in the background, reboot, shut down,
  logs for each service, and a config backup to download or put back.

Tapping the screen skips to the next page.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| Screen stays black | `systemctl status pi-marquee-kiosk`, `journalctl -u pi-marquee-kiosk -b`. Check the ribbon is in DISPLAY not CAMERA, and reseated with the latch closed |
| Upside down | `sudo nano /etc/default/pi-marquee`, set `MARQUEE_ROTATE=180`, then `sudo systemctl restart pi-marquee-kiosk` |
| Lightning bolt / "Power" warning in admin | Use the official 3A PSU; the screen draws from the Pi |
| A page never appears | Preview the playlist: it lists source errors. Check `when:` rules and `within_days` |
| Forgot admin password | `sudo pi-marquee-passwd` |
| Pages take too long to change | Settings → Spin style → Quick or Snappy |
| Pointer visible on the screen | Re-run `install.sh` (installs an invisible pointer), then `sudo systemctl restart pi-marquee-kiosk` |
| Locked out of SSH | Connect a keyboard to the Pi, log in on tty2 (Ctrl+Alt+F2), fix `~/.ssh/authorized_keys` |

## Security notes

- The admin page uses HTTP basic auth on your LAN. Don't port-forward it. If you want it from
  outside, put it behind SWAG with Authentik forward-auth like your other services.
- `/board` and `/api/board` answer without a password only to the Pi itself (the kiosk).
- `sources.yaml` holds tokens; the config folder is readable only by the service user.
- SSH is key-only after install; root login is disabled.

## Files

```
install.sh                 installer (run with sudo)
app/server.py              web service, API, scheduler, backlight
app/sources.py             weather, homeassistant, unraid, docker, plex, family sources
app/textfmt.py             character set, alignment, wrapping
app/static/                board page, admin page, logo
bin/kiosk.sh               Chromium launcher run inside Cage
bin/pi-marquee-maint               root maintenance helper (sudoers allows only this)
bin/pi-marquee-passwd       set the admin password
bin/pi-marquee-token        machine tokens for the API (Home Assistant, scripts, other apps)
system/                    systemd units, PAM, udev, journald, sshd drop-ins
config.example/            starting settings, sources and playlists
```
