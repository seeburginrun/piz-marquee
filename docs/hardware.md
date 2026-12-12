# Hardware notes

## The three builds

| | Split-flap board | Scroll Bot | Unicorn HD |
|---|---|---|---|
| Pi | Raspberry Pi 4 (8 GB in this build) | Raspberry Pi Zero W | Raspberry Pi 3 |
| Display | Official 7" Touch Display (800×480, DSI) | Pimoroni Scroll pHAT HD, 17×7 white LEDs, in the Scroll Bot acrylic kit | Pimoroni Unicorn HAT HD, 16×16 RGB |
| Interface | DSI ribbon + 5V/GND jumpers | I2C (address `0x74`) | SPI |
| OS image | Pi OS Lite **64-bit** | Pi OS Lite **32-bit** (the Zero W is ARMv6) | Pi OS Lite **64-bit** |
| Network | Ethernet or Wi-Fi | Wi-Fi only, **2.4 GHz** | Ethernet or Wi-Fi |
| Power | Official 5.1V 3A USB-C | 5V 2.5A micro-USB into PWR IN | 5V 2.5A micro-USB |
| Suggested hostname | `splitflap` | `scrollbot` | `unicorn` |

Imager settings are the same for all three: user `pi` with a password you keep (sudo still needs
it), SSH with public-key authentication only using `id_ed25519.pub`, time zone Europe/London.
Leave verification on. Give each Pi a DHCP reservation on your router.

## 7" Touch Display wiring (original display)

Power off first.

1. Ribbon into the Pi's **DISPLAY** connector, not CAMERA. Lift the latch, insert the ribbon with its
   contacts facing the connector's contacts, then close the latch.
2. Power from the Pi's GPIO header, outer row, at the end away from the USB ports:
   - red → **pin 4** (5V); pin 2 also works
   - black → **pin 6** (GND)
   - never pin 1 (3.3V)
3. Power the **Pi** only, from its USB-C. The Pi powers the screen through the jumpers. Use one
   supply, not two.

The Pi 4 is the right board for the kiosk: Chromium is comfortable in its memory, a 16×6 cascade is
smooth, and its 3A supply covers the screen. A Pi 3 works with a smaller grid and slower flips.

### Which Pis take the 7" display

| Pi | Original 7" | Notes |
|---|---|---|
| 1 A+/B+, 2 B | Yes | Very slow for Chromium |
| 3 B/B+/A+ | Yes | Usable, with limits |
| 4 B | Yes | Recommended |
| 5 | Yes | Needs the 22-pin to 15-pin display cable |
| Zero / Zero 2 W | No | No DSI connector |
| 400 / 500 | No | HDMI only |

Touch Display 2 works with the same models on a recent OS; install with `--display=td2`.

## Scroll Bot

- The LED panel is the robot's **mouth**; the eyes and nose are etched in the acrylic above it, so
  the visuals are mouths, icons and text, never faces.
- The panel supports per-pixel brightness (0–255). Start the overall brightness around 50%, because
  the LEDs are bright behind the acrylic.
- If text reads upside down, set Settings → Mouth orientation → Upside down.

## Unicorn HAT HD

- 256 RGB LEDs on SPI; full-white draws a lot, so brightness defaults to 40%.
- A diffuser a few millimetres in front (paper or frosted acrylic) blends the pixels and makes text far
  easier to read.
- For reference, the original Unicorn pHAT is only 8×4 (WS2812 on GPIO 18), and the Unicorn HAT Mini
  is 17×7. Neither is supported here.

## Power and SD cards

- Check under-voltage with `vcgencmd get_throttled` (`0x0` is clean); the admin page shows it too.
- Use branded A1/A2 cards. An unbranded `SD32G` card was corrupted after an unclean shutdown during
  the first install (see [troubleshooting.md](troubleshooting.md#sd-card-corruption)).
- Always shut down from the admin page or `sudo poweroff`, and wait for the green LED to stop flashing.
