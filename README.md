# piz-marquee

> [!NOTE]
> piz-marquee is a hobby project, built with the help of AI (Claude, by Anthropic). Don't use it in
> production.

piz-marquee runs small home displays on Raspberry Pis. Each Pi gets a web admin page where you pick
what it shows, send it a message and look after it: logs, restarts, updates, reboot and shutdown.
One codebase drives four devices, and you pick the device when you install.

![The split-flap board showing the weather](docs/board.png)

> [!CAUTION]
> Use piz-marquee on your own home network only. The admin page uses a password over plain HTTP, so
> don't forward its port or put it on the internet. See [Security](#security).

## Devices

| Device | Hardware | What it shows | Install option |
|---|---|---|---|
| Split-flap board | Pi 4 and the official 7" Touch Display (or Touch Display 2) | A split-flap board, like a station departures board: clock, weather, bins, countdowns, birthdays, Home Assistant, Unraid, Docker and Plex | `--display=v1` (default) or `--display=td2` |
| Scroll Bot | Pimoroni Scroll Bot (Pi Zero W and Scroll pHAT HD, 17 × 7 white LEDs) | A robot's mouth that talks, smiles and frowns, with icons, graphs and scrolling text | `--display=scroll` |
| Unicorn HD | Pi 3 and the Pimoroni Unicorn HAT HD (16 × 16 colour LEDs) | Status colours, a clock and lighting effects such as plasma, fire and candle | `--display=unicorn` |
| Picade | Pimoroni Picade running RetroPie | No display of its own: the admin page manages sound, buttons, ROMs, EmulationStation and updates | `--display=picade` |

## Built with

- **Raspberry Pi OS Lite** (Bookworm or Trixie) on each Pi.
- **Python 3** with **Flask**, **Waitress** and **PyYAML** for the web service and admin page.
- **Cage** and **Chromium** to show the split-flap board full screen on the 7" display.
- **Pimoroni's `scrollphathd` and `unicornhathd`** libraries to drive the LED boards.
- **YAML files** for the playlists, settings and data sources. There's no database.

## Install it

1. Flash Raspberry Pi OS Lite with Raspberry Pi Imager. Set a hostname, a user, Wi-Fi and SSH with
   public-key authentication. The device guides list the Imager settings.
2. Copy piz-marquee to the Pi, either a device package from `scripts/build-packages.sh` or a clone
   of this repository.
3. Run the installer:

   ```bash
   sudo bash install.sh                    # 7" split-flap board (default)
   sudo bash install.sh --display=td2      # split-flap board on the Touch Display 2
   sudo bash install.sh --display=scroll   # Scroll Bot
   sudo bash install.sh --display=unicorn  # Unicorn HAT HD
   sudo bash install.sh --display=picade   # Picade (run as the RetroPie user)
   ```

   A device package already knows its device, so run `sudo bash install.sh` with no option.
4. Enter an admin password when the installer asks for one.
5. Run `sudo reboot`.

Open the admin page at `http://<hostname>.local:8080/admin` and sign in as `admin`.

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

The Scroll Bot and Unicorn HD pages show a live model of the LEDs, buttons that play an animation or
effect straight away, and the same message, playlist and maintenance controls.

![The Scroll Bot admin page](docs/admin-scrollbot.png)

![The Unicorn HD admin page](docs/admin-unicorn.png)

## Connect your data

`sources.yaml` holds the connection details that the pages read. Fill in only the parts you use:

| Section | What it needs | Pages that use it |
|---|---|---|
| `weather` | Latitude and longitude. [Open-Meteo](https://open-meteo.com/) needs no API key | Weather, rain graphs |
| `homeassistant` | Address and a long-lived access token | Home Assistant, calendar, who's home |
| `unraid` | Address and an API key with a read-only role (Unraid 7.2 or later) | Unraid, Docker |
| `tautulli` | Address and API key | Plex now playing |
| `labman` | Address and token of a labman homelab monitor. Leave it out if you don't run labman | labman |
| `family` | Birthdays, countdowns and bin collection dates | Birthdays, countdowns, bins |

Pages with nothing to show are skipped, so the board stays quiet when every container is up or no
birthday is near.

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

Set `MARQUEE_DEVICE=scroll`, `unicorn` or `picade` to run another device's admin page, with that
device's folder from `config.example/` copied into `config/`. You need Python 3 with Flask,
Waitress and PyYAML, plus Pillow for the Unicorn HD. Run the tests with `python3 -m pytest`.

The split-flap board page needs `app/static/vendor/solari.js`. The installer downloads it; on your
own computer, download it from the pinned commit in `install.sh`.

## Build the device packages

```bash
scripts/build-packages.sh   # writes dist/splitflap.zip, dist/scrollbot.zip and dist/unicorn.zip
```

Each package holds the full code, a `DEVICE` file so `install.sh` needs no option, the device's
guide as its README, the other guides in `docs/`, and the device's simulator.

## Security

| What | Protected by |
|---|---|
| Admin page and its API | The `admin` password, sent with HTTP Basic authentication over plain HTTP |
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
- [Open-Meteo](https://open-meteo.com/) provides the weather forecasts, under CC BY 4.0.

The licence texts for the files in `app/static/vendor/` sit next to them.
