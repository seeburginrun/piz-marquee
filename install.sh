#!/bin/bash
# pi-marquee installer for Raspberry Pi OS Lite (Bookworm or Trixie).
# Run from the project folder:   sudo bash install.sh   (the DEVICE file picks the mode)
# Options:
#   --display=v1     original 7" Touch Display (800x480, auto-detected; default)
#   --display=td2    Touch Display 2 (720x1280 portrait; adds its overlay, rotates 90)
#   --display=scroll Pimoroni Scroll Bot / Scroll pHAT HD (Pi Zero W, 32-bit OS; no browser)
#   --display=unicorn Pimoroni Unicorn HAT HD 16x16 status and effects (Pi 3 or later; no browser)
#   --display=picade Picade running RetroPie: ROMs, volume and updates page (run as the RetroPie user; no browser)
#   --no-password   skip the admin password prompt (set later with sudo pi-marquee-passwd)
#   --no-ssh-lock   leave SSH password login enabled
set -euo pipefail

SOLARI_COMMIT=909c6dd8cd7fe684ab02a176b18222072fdb8deb
SOLARI_URL="https://raw.githubusercontent.com/hardikpandya/solari-split-flap/${SOLARI_COMMIT}/dist/solari.js"
APP=/opt/pi-marquee
SRC="$(cd "$(dirname "$0")" && pwd)"
# Each download (splitflap, scrollbot, unicorn) says which device it is for in DEVICE
DISPLAY_KIND=$(cat "$SRC/DEVICE" 2>/dev/null || echo v1)
ASK_PASSWORD=1
LOCK_SSH=1

for arg in "$@"; do
  case "$arg" in
    --display=*) DISPLAY_KIND="${arg#*=}" ;;
    --no-password) ASK_PASSWORD=0 ;;
    --no-ssh-lock) LOCK_SSH=0 ;;
    *) echo "Unknown option: $arg"; exit 2 ;;
  esac
done

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo: sudo ./install.sh"; exit 1; }
USER_NAME="${SUDO_USER:-}"
[ -n "$USER_NAME" ] && [ "$USER_NAME" != root ] || { echo "Run as your normal user with sudo, not as root."; exit 1; }
USER_HOME=$(getent passwd "$USER_NAME" | cut -d: -f6)

step() { printf '\n\033[1;33m==> %s\033[0m\n' "$*"; }

SCROLL=0; UNICORN=0; PICADE=0
[ "$DISPLAY_KIND" = scroll ] && SCROLL=1
[ "$DISPLAY_KIND" = unicorn ] && { UNICORN=1; SCROLL=1; }   # shares the scroll path (no browser)
[ "$DISPLAY_KIND" = picade ] && { PICADE=1; SCROLL=1; }     # no browser either; its own branches below
case "$DISPLAY_KIND" in
  scroll)  PRODUCT="Scroll Bot" ;;
  unicorn) PRODUCT="Unicorn HAT HD" ;;
  picade)  PRODUCT="Picade (RetroPie)" ;;
  *)       PRODUCT="Split-flap board (7\" screen)" ;;
esac
step "Installing for: $PRODUCT"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
if [ "$PICADE" = 1 ]; then
  step "Installing packages (python, ALSA tools; no browser needed)"
  apt-get install -y -q --no-install-recommends \
    python3 python3-flask python3-waitress python3-yaml alsa-utils curl git rsync ca-certificates
elif [ "$UNICORN" = 1 ]; then
  step "Installing packages (python, SPI; no browser needed)"
  apt-get install -y -q --no-install-recommends \
    python3 python3-flask python3-waitress python3-yaml python3-numpy python3-spidev python3-pil python3-venv \
    curl git rsync ca-certificates
elif [ "$SCROLL" = 1 ]; then
  step "Installing packages (python, I2C tools; no browser needed)"
  apt-get install -y -q --no-install-recommends \
    python3 python3-flask python3-waitress python3-yaml python3-numpy python3-smbus2 python3-venv \
    i2c-tools curl git rsync ca-certificates
else
  step "Installing packages (cage, chromium, python)"
  BROWSER_PKG=chromium
  apt-cache show chromium >/dev/null 2>&1 || BROWSER_PKG=chromium-browser
  apt-get install -y -q --no-install-recommends \
    cage "$BROWSER_PKG" wlr-randr fonts-dejavu-core \
    python3 python3-flask python3-waitress python3-yaml \
    curl git rsync ca-certificates
fi

if [ -d /opt/flipboard ] && [ ! -d "$APP" ]; then
  step "Moving an old Flipboard install to $APP"
  systemctl disable --now flipboard-web flipboard-kiosk flipboard-scroll flipboard-unicorn 2>/dev/null || true
  mv /opt/flipboard "$APP"
  [ -f /etc/default/flipboard ] && sed -e 's/^FLIPBOARD_/MARQUEE_/; s/^#FLIPBOARD_/#MARQUEE_/' \
    -e 's#/opt/flipboard#/opt/pi-marquee#g; s#flipboard-unicorn#pi-marquee-unicorn#g' /etc/default/flipboard > /etc/default/pi-marquee
  rm -f /etc/systemd/system/flipboard-*.service /etc/default/flipboard /etc/sudoers.d/flipboard \
    /etc/pam.d/flipboard-kiosk /etc/udev/rules.d/99-flipboard-backlight.rules \
    /etc/systemd/journald.conf.d/flipboard.conf /usr/local/sbin/fb-maint \
    /usr/local/bin/flipboard-passwd /usr/local/bin/flipboard-token
  [ -f /etc/ssh/sshd_config.d/10-flipboard.conf ] && mv /etc/ssh/sshd_config.d/10-flipboard.conf /etc/ssh/sshd_config.d/10-pi-marquee.conf
  systemctl daemon-reload
fi

step "Copying the app to $APP"
mkdir -p "$APP"
if [ "$SRC" != "$APP" ]; then
  rsync -a --delete --exclude config/ --exclude venv/ \
    --exclude app/static/vendor/solari.js "$SRC"/ "$APP"/
fi
mkdir -p "$APP/app/static/vendor"

if [ "$SCROLL" = 0 ]; then
step "Fetching the Solari split-flap library (pinned) and extending its character drum"
curl -fsSL "$SOLARI_URL" -o "$APP/app/static/vendor/solari.js.tmp"
python3 - "$APP/app/static/vendor/solari.js.tmp" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
old = "var DRUM = ' ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;!?\\'-';"
new = "var DRUM = ' ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;!?\\'-/%+°()&#';"
if old not in s:
    sys.exit("Unexpected solari.js contents; DRUM line not found")
open(p, "w", encoding="utf-8").write(s.replace(old, new))
PY
mv "$APP/app/static/vendor/solari.js.tmp" "$APP/app/static/vendor/solari.js"
fi

if [ ! -d "$APP/config" ]; then
  step "Creating config from the examples"
  mkdir -p "$APP/config"
  cp "$APP/config.example/sources.yaml" "$APP/config/"
  if [ "$PICADE" = 1 ]; then
    cp -r "$APP/config.example/picade/." "$APP/config/"
  elif [ "$UNICORN" = 1 ]; then
    cp -r "$APP/config.example/unicorn/." "$APP/config/"
  elif [ "$SCROLL" = 1 ]; then
    cp -r "$APP/config.example/scroll/." "$APP/config/"
  else
    cp -r "$APP/config.example/settings.yaml" "$APP/config.example/playlists" "$APP/config/"
  fi
else
  echo "Keeping your existing config in $APP/config"
fi
chown -R "$USER_NAME:$USER_NAME" "$APP"
chmod 700 "$APP/config"

step "Installing services, helper and permissions"
install -m 0755 -o root -g root "$APP/bin/pi-marquee-maint" /usr/local/sbin/pi-marquee-maint
install -m 0755 -o root -g root "$APP/bin/pi-marquee-passwd" /usr/local/bin/pi-marquee-passwd
install -m 0755 -o root -g root "$APP/bin/pi-marquee-token" /usr/local/bin/pi-marquee-token
[ -f /etc/default/pi-marquee ] || install -m 0644 "$APP/system/default-pi-marquee" /etc/default/pi-marquee
sed -i '/^MARQUEE_DEVICE=/d' /etc/default/pi-marquee
if [ "$PICADE" = 1 ]; then
  echo "MARQUEE_DEVICE=picade" >> /etc/default/pi-marquee
  UNITS="pi-marquee-web"
elif [ "$UNICORN" = 1 ]; then
  echo "MARQUEE_DEVICE=unicorn" >> /etc/default/pi-marquee
  UNITS="pi-marquee-web pi-marquee-unicorn"
elif [ "$SCROLL" = 1 ]; then
  echo "MARQUEE_DEVICE=scroll" >> /etc/default/pi-marquee
  UNITS="pi-marquee-web pi-marquee-scroll"
else
  echo "MARQUEE_DEVICE=board" >> /etc/default/pi-marquee
  UNITS="pi-marquee-web pi-marquee-kiosk"
  chmod +x "$APP/bin/kiosk.sh"
  python3 "$APP/bin/make-blank-cursors.py" "$APP/system/cursors" >/dev/null
  install -m 0644 "$APP/system/pam-pi-marquee-kiosk" /etc/pam.d/pi-marquee-kiosk
  install -m 0644 "$APP/system/99-pi-marquee-backlight.rules" /etc/udev/rules.d/99-pi-marquee-backlight.rules
fi
mkdir -p /etc/systemd/journald.conf.d
install -m 0644 "$APP/system/journald-pi-marquee.conf" /etc/systemd/journald.conf.d/pi-marquee.conf
for unit in $UNITS; do
  sed "s/__USER__/$USER_NAME/g" "$APP/system/$unit.service" > "/etc/systemd/system/$unit.service"
done
SUDOERS=/etc/sudoers.d/pi-marquee
echo "$USER_NAME ALL=(root) NOPASSWD: /usr/local/sbin/pi-marquee-maint" > "$SUDOERS.tmp"
chmod 0440 "$SUDOERS.tmp"
visudo -cf "$SUDOERS.tmp" >/dev/null && mv "$SUDOERS.tmp" "$SUDOERS"
CFGTXT=/boot/firmware/config.txt
[ -f "$CFGTXT" ] || CFGTXT=/boot/config.txt
NEED_REBOOT=0
if [ "$PICADE" = 1 ]; then
  step "Picade: sound, saves folder and EmulationStation volume"
  usermod -aG audio "$USER_NAME"
  install -m 0755 -o root -g root "$APP/bin/picade-setup" /usr/local/sbin/picade-setup
  /usr/local/sbin/picade-setup "$USER_NAME" || echo "Picade setup didn't finish; run it again later: sudo picade-setup $USER_NAME"
elif [ "$UNICORN" = 1 ]; then
  step "Unicorn HAT HD: SPI and the Pimoroni library"
  for g in spi gpio; do getent group "$g" >/dev/null || groupadd -r "$g"; usermod -aG "$g" "$USER_NAME"; done
  if [ -f "$CFGTXT" ] && ! grep -q '^dtparam=spi=on' "$CFGTXT"; then
    if command -v raspi-config >/dev/null; then raspi-config nonint do_spi 0; else echo 'dtparam=spi=on' >> "$CFGTXT"; fi
    NEED_REBOOT=1
  fi
  [ -x "$APP/venv/bin/python" ] || sudo -u "$USER_NAME" python3 -m venv --system-site-packages "$APP/venv"
  sudo -u "$USER_NAME" "$APP/venv/bin/pip" install -q --no-deps --disable-pip-version-check unicornhathd==0.0.4

  # Doom was removed on 27 November 2026: clear an older install's build and game data
  rm -rf "$APP/doom"
  systemctl disable --now pi-marquee-kiosk pi-marquee-scroll 2>/dev/null || true
elif [ "$SCROLL" = 1 ]; then
  step "Scroll pHAT HD: I2C and the Pimoroni library"
  getent group i2c >/dev/null || groupadd -r i2c
  usermod -aG i2c "$USER_NAME"
  if [ -f "$CFGTXT" ] && ! grep -q '^dtparam=i2c_arm=on' "$CFGTXT"; then
    if command -v raspi-config >/dev/null; then raspi-config nonint do_i2c 0; else echo 'dtparam=i2c_arm=on' >> "$CFGTXT"; fi
    NEED_REBOOT=1
  fi
  grep -q '^i2c-dev' /etc/modules 2>/dev/null || echo 'i2c-dev' >> /etc/modules
  modprobe i2c-dev 2>/dev/null || true
  # A small venv that sees the apt numpy/smbus2, plus Pimoroni's pure-Python library
  [ -x "$APP/venv/bin/python" ] || sudo -u "$USER_NAME" python3 -m venv --system-site-packages "$APP/venv"
  sudo -u "$USER_NAME" "$APP/venv/bin/pip" install -q --no-deps --disable-pip-version-check scrollphathd==1.3.0
  # The bot doesn't need the kiosk; stop it if an earlier install set one up
  systemctl disable --now pi-marquee-kiosk 2>/dev/null || true
else
usermod -aG video,render,input,audio "$USER_NAME"
udevadm control --reload && udevadm trigger --subsystem-match=backlight || true

step "Display configuration ($DISPLAY_KIND)"
if [ -f "$CFGTXT" ]; then
  grep -q '^dtoverlay=vc4-kms-v3d' "$CFGTXT" || echo 'dtoverlay=vc4-kms-v3d' >> "$CFGTXT"
  if [ "$DISPLAY_KIND" = td2 ]; then
    grep -q 'vc4-kms-dsi-ili9881-7inch' "$CFGTXT" || printf '\n# pi-marquee: Touch Display 2\ndtoverlay=vc4-kms-dsi-ili9881-7inch\n' >> "$CFGTXT"
    sed -i 's/^MARQUEE_ROTATE=.*/MARQUEE_ROTATE=90/' /etc/default/pi-marquee
  fi
fi
fi

if [ "$LOCK_SSH" = 1 ]; then
  step "Locking SSH to key-only login"
  if [ -s "$USER_HOME/.ssh/authorized_keys" ]; then
    install -m 0644 "$APP/system/sshd-pi-marquee.conf" /etc/ssh/sshd_config.d/10-pi-marquee.conf
    sshd -t && systemctl reload ssh
    echo "Password logins over SSH are now off."
  else
    echo "WARNING: $USER_HOME/.ssh/authorized_keys is empty, so SSH passwords stay ON."
    echo "Copy your key first (ssh-copy-id), then re-run this script."
  fi
fi

if [ "$ASK_PASSWORD" = 1 ] && [ ! -f "$APP/config/.admin_password" ] && [ -t 0 ]; then
  step "Admin page password (user: admin)"
  MARQUEE_CONFIG="$APP/config" /usr/local/bin/pi-marquee-passwd || echo "Skipped; run: sudo pi-marquee-passwd"
fi

step "Starting services: $UNITS"
systemctl daemon-reload
systemctl restart systemd-journald || true
if [ "$PICADE" = 1 ]; then
  :   # RetroPie starts EmulationStation from its own console autologin; leave the boot target alone
elif [ "$SCROLL" = 1 ]; then
  systemctl set-default multi-user.target >/dev/null
else
  systemctl set-default graphical.target >/dev/null
fi
systemctl enable $UNITS >/dev/null
for unit in $UNITS; do systemctl restart "$unit"; done

IP=$(hostname -I | awk '{print $1}')
if [ "$PICADE" = 1 ]; then
cat <<EOF

  Picade page is installed.
  Admin page:  http://$IP:8080/admin   (or http://$(hostname).local:8080/admin)
  Logs:        journalctl -u pi-marquee-web -f
  Backups:     set PICADE_PIBACKUP_URL in /etc/default/pi-marquee to back up before each update

EOF
elif [ "$UNICORN" = 1 ]; then
cat <<EOF

  Unicorn HAT HD is installed.
  Admin page:  http://$IP:8080/admin   (or http://$(hostname).local:8080/admin)
  Logs:        journalctl -u pi-marquee-web -u pi-marquee-unicorn -f

EOF
  if [ "$NEED_REBOOT" = 1 ]; then echo "  SPI was just turned on: reboot now with  sudo reboot"; echo; fi
elif [ "$SCROLL" = 1 ]; then
cat <<EOF

  Scroll Bot is installed.
  Admin page:  http://$IP:8080/admin   (or http://$(hostname).local:8080/admin)
  Config:      $APP/config
  Logs:        journalctl -u pi-marquee-web -u pi-marquee-scroll -f
  Check:       i2cdetect -y 1   (should show 74 for the Scroll pHAT HD)

EOF
  if [ "$NEED_REBOOT" = 1 ]; then echo "  I2C was just turned on: reboot now with  sudo reboot"; echo; fi
else
cat <<EOF

  pi-marquee is installed.
  Admin page:  http://$IP:8080/admin   (or http://$(hostname).local:8080/admin)
  Config:      $APP/config
  Logs:        journalctl -u pi-marquee-web -u pi-marquee-kiosk -f

  If the screen is upside down, set MARQUEE_ROTATE=180 in /etc/default/pi-marquee
  and run: sudo systemctl restart pi-marquee-kiosk
  A reboot is recommended after the first install: sudo reboot

EOF
fi
