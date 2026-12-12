# Troubleshooting

Problems met while building and installing the three devices, with what caused them and the fix.
Device-specific checks are also at the end of each setup guide.

## Installing

| Symptom | Cause | Fix |
|---|---|---|
| `sudo: ./install.sh: command not found` | The execute bit was lost (zip unpacked or copied via Windows) | `sudo bash install.sh` |
| `bad interpreter` or `$'\r'` errors | Windows line endings | `sudo apt install dos2unix && dos2unix install.sh bin/* system/*` |
| `su -` fails on the Pi | Pi OS locks root | Use `sudo -i` |
| User can't `sudo` (Debian VM) | Root password set during install, so the user isn't in `sudo` | `su -`, then `usermod -aG sudo <user>`, log out and in |

## SSH and networking

| Symptom | Cause | Fix |
|---|---|---|
| Asks for a password / `Permission denied (publickey)` | Pi doesn't have your public key | Paste `id_ed25519.pub` in Imager, or append it to `~/.ssh/authorized_keys` |
| `UNPROTECTED PRIVATE KEY FILE` on Windows | Key file permissions too open | `icacls $env:USERPROFILE\.ssh\id_ed25519 /inheritance:r /grant:r "$($env:USERNAME):R"` |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` | Card was reflashed | `ssh-keygen -R <host>` |
| Connection times out | Different VLAN; the firewall blocks it | Allow TCP 22 and 8080 from your PC to the Pi in your router's firewall |
| `<host>.local` doesn't resolve | mDNS doesn't cross VLANs | Use the IP, or turn on mDNS forwarding between the networks on your router |
| `Connection refused` | Nothing listening on 22, or a Reject rule | On the console: `sudo systemctl status ssh`; `sudo sshd -t` |
| `sshd -t`: `missing privilege separation directory /run/sshd` | Harmless when sshd isn't running | `sudo mkdir -p /run/sshd`, or just `sudo systemctl start ssh` |

Find a Pi's address with `tools/find_pi.py` (same VLAN only) or your router's client list.

## SD card corruption

Seen on the Pi 4 after the first install. The kiosk didn't start and SSH was refused.

The cloud-init `nc: … No such file` lines are harmless first-boot noise. The real problem showed up
in config files written by the installer:

`/etc/sudoers.d/pi-marquee` and `/etc/ssh/sshd_config.d/10-pi-marquee.conf` held fragments of apt's
package database (`Package:`, `Status:`, an LLVM description). Later, `dpkg` couldn't parse
`/var/lib/dpkg/updates/0023`, and reinstalling `ca-certificates`, `libllvm19` and `fontconfig`
failed.

- `vcgencmd get_throttled` returned `0x0` (no under-voltage this boot).
- `dmesg` had no I/O errors, but showed `EXT4-fs … orphan cleanup on readonly fs`: an unclean
  shutdown.
- The card reported itself as `SD32G`, typical of unbranded cards.

**Conclusion:** power was most likely cut while the installer's apt step was writing, which left
files pointing at the wrong blocks.

**Fix:** reflash (verify on in Imager), preferably on a branded A1/A2 card. Don't unplug during the
install, and always `sudo poweroff` (or Maintenance → Shut down) before pulling the plug.

To get SSH back on a damaged card (only to rescue it):

```bash
sudo rm /etc/sudoers.d/pi-marquee /etc/ssh/sshd_config.d/10-pi-marquee.conf
sudo systemctl reset-failed ssh && sudo systemctl start ssh
```

## 7" split-flap board

| Symptom | Cause | Fix |
|---|---|---|
| Login prompt instead of the board | Kiosk not running (install unfinished, wrong boot target, or a crash) | `systemctl status pi-marquee-web pi-marquee-kiosk`; `systemctl get-default` should be `graphical.target` |
| Pointer in the middle of the screen | Cage draws a cursor that touch never moves | Re-run the installer (adds an invisible cursor theme), restart the kiosk |
| Pages slow to change | Realistic spin goes through every letter | Settings → Spin style → Quick or Snappy |
| Upside down | Mounting | `MARQUEE_ROTATE=180` in `/etc/default/pi-marquee`, restart the kiosk |
| No sound in a desktop browser | Audio waits for a user gesture | Click the board once (fixed in `board.js`); sound is off by default in Settings |
| Admin preview silent | `/board?preview=1` is muted on purpose | Open `/board` in its own tab |

## Data sources

| Symptom | Cause | Fix |
|---|---|---|
| Unraid `CERTIFICATE_VERIFY_FAILED` | Self-signed certificate | `url: https://<unraid-ip>`, `verify_ssl: false` |
| Unraid `HTTP 400` | Query fields not in your Unraid version | Fixed: fields are fetched separately; the admin page shows Unraid's own error text |
| Unraid "blocked as a potential CSRF" | `http://` redirected to `https://`, so the POST became a GET | Put the final `https://` address in `sources.yaml` (the error now names it) |
| Read/write API key? | Not needed | A read-only key is enough; permission problems show as 401/403, not 400 |
| HA page empty | Entity IDs in the examples are guesses | Check them in HA → Developer Tools → States |

## Scroll Bot

| Symptom | Fix |
|---|---|
| Mouth upside down | Admin → Settings → Mouth orientation → Upside down (`rotate: 180`) |
| Mouth dark, "Cannot open the Scroll pHAT HD" | I2C off or pHAT not seated: reboot after install; `i2cdetect -y 1` should show `74` |
| Dim line that never changes | The mouth can't reach the web service: `systemctl status pi-marquee-web` |

## Unicorn HAT HD

| Symptom | Fix |
|---|---|
| "Cannot open the Unicorn HAT HD" | SPI off: `ls /dev/spidev0.*`; reboot after install |
| Text reads backwards | Fixed 27 November 2026: the `unicornhathd` library counts x from the right; update (`git pull`) |
