# Unicorn HAT HD setup

piz-marquee also drives a Pimoroni **Unicorn HAT HD** (16×16 RGB LEDs) on a Raspberry Pi 3.
It shows a clock, status colours (weather, containers, Unraid, Plex, bins, countdowns) and lighting
effects, and scrolls messages sent from the admin page, Home Assistant or other apps.

```
 ┌──────────────────── Pi 3 (Pi OS Lite) ─────────────────────┐
 │ pi-marquee-unicorn draws over SPI: playlists, effects and    │
 │                   messages                                  │
 │ pi-marquee-web     admin page :8080, API, live LED view      │
 └─────────────────────────────────────────────────────────────┘
```

## 1. Hardware

- Fit the Unicorn HAT HD on the Pi 3's 40-pin header, power off.
- Use a proper 5V 2.5A supply. At full white the HAT draws a lot; brightness defaults to 40%.
- The HAT works with a case lid off or a diffuser in front. A sheet of paper or frosted acrylic
  a few millimetres in front blends the pixels and makes text far easier to read.

## 2. Flash the SD card

Raspberry Pi Imager → **Raspberry Pi 3** → **Raspberry Pi OS Lite (64-bit)**. Customisation:
hostname `unicorn`, user `pi` and a password, Wi-Fi or Ethernet, time zone `Europe/London`,
**SSH public-key only** with `id_ed25519.pub`. Give it a fixed IP (a DHCP reservation on your router).

```bash
ssh -i ~/.ssh/id_ed25519 pi@unicorn.local
sudo apt update && sudo apt full-upgrade -y && sudo reboot
```

## 3. Install

Download `unicorn.zip` from the [latest release](https://github.com/seeburginrun/piz-marquee/releases/latest),
copy it across and run the installer (it already knows it's for the Unicorn HAT HD). A zip install
can't use the **Update** button, which needs a git clone: to update, install a newer zip the same way.

```bash
scp -i ~/.ssh/id_ed25519 unicorn.zip pi@unicorn.local:~/
ssh -i ~/.ssh/id_ed25519 pi@unicorn.local
sudo apt install -y unzip && unzip -o unicorn.zip && cd unicorn
sudo bash install.sh
sudo reboot
```

The installer:

- installs Python, numpy, spidev and Pillow from apt
- turns on SPI and adds you to the `spi` and `gpio` groups
- creates a small venv with Pimoroni's `unicornhathd` library
- installs `pi-marquee-web` and `pi-marquee-unicorn`, with the `mixed` playlist active

After the reboot, the clock appears on the HAT within about 20 seconds.


## 4. The admin page

`http://unicorn.local:8080/admin` (user `admin`).

- **Live**: the 16×16 LEDs as they are now.
- **Show something now**: the clock, or an effect for 15 seconds.
- **Say something**: a white flash, a burst of rainbow, then your message in rainbow letters.
- **Playlist**: `mixed` (default), `status`, `ambient`.
- **Settings**: brightness; rotation; text speed; screen-off times (it fades out).
- **Draw your own**: a 16 × 16 pixel editor. Save a picture, show it for 10 seconds, or add it to the
  playlist.
- **Content** and **Maintenance**: the same as the split-flap board and Scroll Bot pages.

## 5. Playlists and page types

Every item can have `when: {days: [...], hours: "07:00-22:00"}` and `label:`.

| Type | Shows | Options |
|---|---|---|
| `clock` | hours over minutes in time-of-day colours, a seconds comet round the edge | `secs` |
| `effect` | rainbow, plasma, swirl, checker, fire, candle, stars, matrix, life, equaliser, heart | `name`, `secs` |
| `weather` | animated weather icon, temperature coloured blue→red, rain chance in blue | `show: now \| tomorrow`, `rain_over` |
| `docker` | a square per container: dim green running, flashing red stopped, then the names | `only`, `ignore`, `quiet_when_ok`, `secs` |
| `unraid` | beating heart while the array is started; a red cross and the reason if not | `secs` |
| `plex` | colour equaliser and the title (skipped when idle) | |
| `jellyfin` | the same, for Jellyfin | |
| `air` | the air quality index, coloured from green to purple | `over` (stay silent up to this index) |
| `pollen` | the worst pollen today, coloured by its level (Europe only) | `min`: low, moderate, high |
| `drawing` | a picture you drew on the admin page | `name`, `secs` |
| `bins` | each bin drawn in its own colour, then BINS TOMORROW | `within_days`; give bins a `colour:` in sources.yaml |
| `countdown` | `9D` in the event's colour, then the name; rainbow on the day | `events`, `within_days` |
| `birthdays` | days to go in pink; rainbow and HAPPY BIRTHDAY on the day | `within_days` |
| `weekday` | today's or tomorrow's activities | `days`, `day`, `color` |
| `homeassistant` | an HA template as text, coloured by another template | `lines` or `template`, `color` |
| `labman` | a red alert for urgent problems, then the headline and the first problem; nothing otherwise | `only` (`critical` or `warning`), `quiet_when_ok` |
| `calendar` | today's and tomorrow's events from Home Assistant calendars and the `ical` addresses, scrolling in a colour | `calendars`, `days`, `color` |
| `text` | your words | `text`, `color` (rainbow or a colour name) |

Bin colours in `sources.yaml`:

```yaml
  bins:
    - {name: GREY BIN, first: "2026-10-22", every_weeks: 2, colour: grey}
    - {name: BLUE BIN, first: "2026-10-29", every_weeks: 2, colour: blue}
```

## Troubleshooting

| Problem | Fix |
|---|---|
| HAT dark, log says "Cannot open the Unicorn HAT HD" | SPI is off or the HAT isn't seated: `ls /dev/spidev0.*` should list devices; reboot after install |
| Text reads backwards | Update (`git pull` or the Update button): fixed 27 November 2026 |
| Too bright / too dim | Settings → Brightness |
| Picture sideways | Settings → Rotation |

## Trying it without the hardware

`unicorn_sim.py` (in `tools/` in the repository, or the package folder) shows the HAT in any terminal (Windows Terminal included): the
status cards and effects. With `--url http://unicorn.local:8080 --password …`
it mirrors the real Pi's LEDs live.

## Credits

Weather icons by LoveBootCaptain (MIT), from Pimoroni's Unicorn HAT HD examples, which also inspired
the effects.
