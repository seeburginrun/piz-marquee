# piz-marquee

> [!NOTE]
> piz-marquee is a hobby project, built with the help of AI (Claude, by Anthropic). Don't use it in
> production.

piz-marquee runs small home displays on Raspberry Pis. Each Pi gets a web admin page where you pick
what it shows, send it a message and look after it: logs, restarts, updates, reboot and shutdown.
One codebase drives three devices, and you pick the device when you install. The Picade's admin
page is now its own project, [picadmin](https://github.com/seeburginrun/picadmin).

![The split-flap board showing the weather](docs/board.png)

> [!CAUTION]
> Use piz-marquee on your own home network only. The admin page uses a password over plain HTTP, so
> don't forward its port or put it on the internet. See [Security](#security).

## Devices

| Device | Hardware | What it shows | Install option |
|---|---|---|---|
| Split-flap board | Pi 4 and the official 7" Touch Display (or Touch Display 2) | A split-flap board, like a station departures board: clock, weather, bins, countdowns, birthdays, Home Assistant, Unraid, Docker, Plex and Jellyfin | `--display=v1` (default) or `--display=td2` |
| Scroll Bot | Pimoroni Scroll Bot (Pi Zero W and Scroll pHAT HD, 17 × 7 white LEDs) | A robot's mouth that talks, smiles and frowns, with icons, graphs and scrolling text | `--display=scroll` |
| Unicorn HD | Pi 3 and the Pimoroni Unicorn HAT HD (16 × 16 colour LEDs) | Status colours, a clock and lighting effects such as plasma, fire and candle | `--display=unicorn` |

## Built with

- **Raspberry Pi OS Lite** (Bookworm or Trixie) on each Pi.
- **Python 3** with **Flask**, **Waitress** and **PyYAML** for the web service and admin page.
- **Cage** and **Chromium** to show the split-flap board full screen on the 7" display.
- **Pimoroni's `scrollphathd` and `unicornhathd`** libraries to drive the LED boards.
- **YAML files** for the playlists, settings and data sources. There's no database.

## Install it on a Pi

This takes about 30 minutes, or about an hour on a Pi Zero W, which updates slowly. Fit the display
or HAT first, with the power off: the device guides below show how.

You need:

- the Pi and its display or HAT, from the [Devices](#devices) table
- a microSD card of 16 GB or more, and the Pi's official power supply
- a computer with [Raspberry Pi Imager](https://www.raspberrypi.com/software/) and an SSH client

### 1. Make an SSH key

On your computer, skip this step if you already have a key in `~/.ssh/id_ed25519.pub`:

```bash
ssh-keygen -t ed25519 -C "piz-marquee"
cat ~/.ssh/id_ed25519.pub        # you paste this line into Imager in the next step
```

### 2. Flash the SD card

1. Open Raspberry Pi Imager and choose the device and OS for your display:

   | Device | Imager device | Imager OS | Suggested hostname |
   |---|---|---|---|
   | Split-flap board | Raspberry Pi 4 | Raspberry Pi OS (other) > Raspberry Pi OS Lite (64-bit) | `splitflap` |
   | Scroll Bot | Raspberry Pi Zero | Raspberry Pi OS (other) > Raspberry Pi OS Lite (32-bit). The Zero W can't run 64-bit | `scrollbot` |
   | Unicorn HD | Raspberry Pi 3 | Raspberry Pi OS (other) > Raspberry Pi OS Lite (64-bit) | `unicorn` |

2. Choose your SD card, then go through Imager's customisation settings (OS customisation).
3. Set the hostname, the username `pi` and a password. You need the password for `sudo`.
4. Set your Wi-Fi network and country, or skip Wi-Fi if the Pi uses Ethernet. The Zero W only
   joins 2.4 GHz networks.
5. Set your time zone and keyboard layout.
6. On the **Services** tab, turn on SSH with **Allow public-key authentication only**, and paste
   your public key.
7. Write the card, put it in the Pi and power it on. The first boot takes 2 to 5 minutes.

### 3. Connect and update the Pi

```bash
ssh pi@splitflap.local                # use your hostname
sudo apt update && sudo apt full-upgrade -y
sudo reboot
```

Wait a minute for the Pi to restart, then connect again. If `.local` names don't work on your
network, use the Pi's IP address from your router instead. Give the Pi a DHCP reservation on your
router so its address never changes.

### 4. Download piz-marquee

```bash
sudo apt install -y git
git clone https://github.com/seeburginrun/piz-marquee.git ~/pi-marquee
cd ~/pi-marquee
```

### 5. Run the installer

Run the line for your device:

```bash
sudo bash install.sh                    # split-flap board, original 7" display
sudo bash install.sh --display=td2      # split-flap board, Touch Display 2
sudo bash install.sh --display=scroll   # Scroll Bot
sudo bash install.sh --display=unicorn  # Unicorn HAT HD
```

The installer installs what the device needs, copies piz-marquee to `/opt/pi-marquee`, sets up its
services, and turns on I2C or SPI for the LED boards. When it asks, type an admin password for the
admin page twice.

The installer also turns off SSH password logins, but only when your user already has an SSH key.
These options change what it does:

| Option | What it does |
|---|---|
| `--no-password` | Skips the admin password. Set one later with `sudo pi-marquee-passwd` |
| `--no-ssh-lock` | Leaves the SSH settings alone |

### 6. Reboot and check

```bash
sudo reboot
```

About 20 seconds after the Pi starts (longer on a Zero), you see:

| Device | What appears |
|---|---|
| Split-flap board | The board, full screen. If it's upside down, set `MARQUEE_ROTATE=180` in `/etc/default/pi-marquee` and run `sudo systemctl restart pi-marquee-kiosk` |
| Scroll Bot | A dim line on the mouth, then the playlist. `i2cdetect -y 1` should show `74` |
| Unicorn HD | The clock on the LEDs |

If nothing appears, see [Troubleshooting](docs/troubleshooting.md) and the device's logs:
`journalctl -u pi-marquee-web -b`.

### 7. Open the admin page

1. Open `http://<hostname>.local:8080/admin`, such as `http://splitflap.local:8080/admin`.
2. Sign in with the user name `admin` and the password you set.
3. On **Content**, open `sources.yaml` and set your location under `weather`. Fill in the other
   sections for the services you use: see [Connect your data](#connect-your-data).
4. Open a playlist, click **Preview**, then **Save** and **Make active**.

### Update piz-marquee

On the admin page, go to **Maintenance** and click **Update piz-marquee**. It runs `git pull` and
restarts the services.

When a release notes new packages or settings, run the installer again instead. It keeps your
`config` folder:

```bash
cd ~/pi-marquee && git pull && sudo bash install.sh --display=<your device>
```

Each device has its own guide, with the hardware, wiring and page types:

| Guide | What's in it |
|---|---|
| [Split-flap board](docs/setup-splitflap.md) | Hardware, assembly, flashing, install, page types and the admin page |
| [Scroll Bot](docs/setup-scrollbot.md) | Pi Zero W set-up, I2C, page types and mouth orientation |
| [Unicorn HAT HD](docs/setup-unicorn.md) | SPI, page types and the admin page |
| [Hardware](docs/hardware.md) | Pi models, displays and HATs, wiring, power and OS images |
| [Try it in a VM](docs/vmware.md) | The split-flap board in a VMware Workstation VM (Debian 13) |
| [Architecture](docs/architecture.md) | Services, API, playlists and visual steps |
| [Troubleshooting](docs/troubleshooting.md) | Problems met so far and their fixes, including SD card corruption |

## Use the admin page

![The split-flap board's admin page](docs/admin-board.png)

- **Board** shows the live board and every page in the playlist. Type a quick message and click
  **Show message** to put it on the board straight away.
- **Content** edits the playlists and `sources.yaml` in the browser, with a preview before you save.
- **Settings** changes the theme, flip speed, brightness and the times the screen turns off and on.
- **Maintenance** shows system stats and logs, and restarts, updates, reboots or shuts down the Pi.
  It also downloads a backup and puts one back.

The Scroll Bot and Unicorn HD pages show a live model of the LEDs, buttons that play an animation or
effect straight away, and the same message, playlist and maintenance controls. **Draw your own** is a
pixel editor: draw a picture, show it, or add it to the playlist.

![The Scroll Bot admin page](docs/admin-scrollbot.png)

![The Unicorn HD admin page](docs/admin-unicorn.png)

## Connect your data

`sources.yaml` holds the connection details that the pages read. Fill in only the parts you use:

| Section | What it needs | Pages that use it |
|---|---|---|
| `weather` | Latitude and longitude. [Open-Meteo](https://open-meteo.com/) needs no API key | Weather, rain graphs, air quality, pollen (Europe only) |
| `homeassistant` | Address and a long-lived access token | Home Assistant, calendar, who's home |
| `ical` | One or more iCal (`.ics`) addresses | Calendar, without Home Assistant |
| `unraid` | Address and an API key with a read-only role (Unraid 7.2 or later) | Unraid, Docker |
| `tautulli` | Address and API key | Plex now playing |
| `jellyfin` | Address and API key | Jellyfin now playing |
| `labman` | Address and token of a labman homelab monitor. Leave it out if you don't run labman | labman |
| `family` | Birthdays, countdowns and bin collection dates | Birthdays, countdowns, bins |
| `displays` | The address and a message token of each other Pi | One message on every display |

Pages with nothing to show are skipped, so the board stays quiet when every container is up or no
birthday is near.

## If a change stops the display

piz-marquee keeps a copy of the last settings, sources, playlists and drawings the display worked
with. When you change one and the display stops for about three minutes, it puts that copy back and
restarts the display. The admin page tells you, and your change stays beside each file as `.bak`.
It covers changes you make over SSH too. A bad value the display can live with, such as a wrong
colour, stays as you set it.

## Back up a Pi

1. Go to **Maintenance** and click **Download backup**. You get a zip of the playlists, settings,
   sources and drawings.
2. Keep it private. It holds your API keys and your Home Assistant token.
3. After a dead SD card, install piz-marquee again, open **Maintenance**, choose the zip and click
   **Restore**.

The backup leaves out the admin password and the machine tokens, so set those again.

## Send one message to every display

On each other Pi, make a token that can only send messages:

```bash
sudo pi-marquee-token add others message
```

Add that Pi and its token to `displays` in `sources.yaml` on the Pi whose admin page you use:

```yaml
displays:
  - {name: KITCHEN, url: "http://splitflap.local:8080", token: "the token it printed"}
```

The message box then has an **Also on** tick box. If a Pi doesn't answer, the page names it.

## Send messages from other apps

Home Assistant, scripts and other apps can send messages or switch playlists with a machine token.
Make one on the Pi:

```bash
sudo pi-marquee-token add kitchen-automation message,play
```

Each token gets only the scopes you give it: `message`, `play`, `status` or `control`. A token
never opens maintenance actions. [Architecture](docs/architecture.md) lists the API.

## Develop without the hardware

```bash
mkdir -p config && cp config.example/sources.yaml config.example/settings.yaml config/ \
  && cp -r config.example/playlists config/
MARQUEE_CONFIG=./config python3 app/server.py   # split-flap board mode on port 8080
python3 bin/scrollbot.py --terminal             # the Scroll Bot's mouth in the terminal
python3 tools/unicorn_sim.py                    # the Unicorn HAT HD in the terminal, no server
```

Set `MARQUEE_DEVICE=scroll` or `unicorn` to run another device's admin page, with that
device's folder from `config.example/` copied into `config/`. You need Python 3 with Flask,
Waitress and PyYAML, plus Pillow for the Unicorn HD. Run the tests with `python3 -m pytest`.

The split-flap board page needs `app/static/vendor/solari.js`. The installer downloads it; on your
own computer, download it from the pinned commit in `install.sh`.

## Build the device packages

```bash
scripts/build-packages.sh   # writes dist/splitflap.zip, dist/scrollbot.zip and dist/unicorn.zip
```

GitHub Actions builds them for each version tag and attaches them to the release. Each package
holds the full code, a `DEVICE` file so `install.sh` needs no option, the device's
guide as its README, the other guides in `docs/`, and the device's simulator.

## Security

| What | Protected by |
|---|---|
| Admin page and its API | The `admin` password, sent with HTTP Basic authentication over plain HTTP. After 10 different wrong passwords in a minute, that device has to wait a minute |
| Calls from the Pi itself | Nothing: the kiosk browser on the Pi loads the board without a password |
| Other apps | Machine tokens with scopes. The Pi keeps only a SHA-256 hash of each token |
| Root actions | One root-owned helper, `pi-marquee-maint`, with a fixed list of actions. It's the only command the web service may run with `sudo` |
| Cross-site requests | Refused: another web page can't use the admin login your browser remembers |
| SSH | The installer turns off password logins when your user already has an SSH key |

If you skip the password (`--no-password`), anyone on your network can use the admin page until you
run `sudo pi-marquee-passwd`. The admin page shows a warning until you do.

`sources.yaml` holds your Home Assistant token and API keys. Anyone with the admin password can read
it, so make the Home Assistant token on a user who isn't an administrator.

[SECURITY.md](SECURITY.md) explains how to report a vulnerability.

## Roadmap

Version 2.2.0 added the return to the last working settings. Nothing else is waiting. To suggest
something, open an [issue](https://github.com/seeburginrun/piz-marquee/issues).

## Licence

piz-marquee is free software under the [GNU Affero General Public License 3.0](LICENSE) or any
later version. You can use, change and share it, including your changes, as long as you share
them under the same licence. That includes running a changed copy for other people over a
network: they must be able to get its source code.

As an additional term under section 7(b), keep this credit in any copy or changed version, in the
README and on the admin page: "Based on piz-marquee by seeburginrun
(https://github.com/seeburginrun/piz-marquee)".

The licence doesn't cover the name piz-marquee or its logo. If you publish a changed version, give
it your own name, so nobody mistakes it for this one.

## Credits

- Hardik Pandya made the split-flap animation,
  [solari-split-flap](https://github.com/hardikpandya/solari-split-flap), under the MIT licence. The
  installer downloads it at a pinned commit.
- LoveBootCaptain drew the weather icons, under the MIT licence. They come from Pimoroni's
  [unicorn-hat-hd](https://github.com/pimoroni/unicorn-hat-hd) repository, which also inspired the
  Unicorn HD effects.
- Pimoroni makes the `scrollphathd` and `unicornhathd` libraries, under the MIT licence. The
  installer installs them with pip.
- [Open-Meteo](https://open-meteo.com/) provides the weather, air quality and pollen forecasts, under
  CC BY 4.0. The air quality and pollen data come from the Copernicus Atmosphere Monitoring Service.

The licence texts for the files in `app/static/vendor/` sit next to them.
