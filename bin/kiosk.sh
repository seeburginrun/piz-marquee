#!/bin/sh
# Runs inside Cage: optional rotation, then Chromium full screen on the board page.
[ -r /etc/default/pi-marquee ] && . /etc/default/pi-marquee

ROT="${MARQUEE_ROTATE:-0}"
MODE="${MARQUEE_MODE:-}"
if command -v wlr-randr >/dev/null && { [ "$ROT" != "0" ] || [ -n "$MODE" ]; }; then
  OUT=$(wlr-randr | awk 'NR==1{print $1}')
  if [ -n "$OUT" ]; then
    # Force a resolution, e.g. 800x480 in a VM to match the Pi's 7" screen.
    [ -n "$MODE" ] && wlr-randr --output "$OUT" --custom-mode "$MODE"
    [ "$ROT" != "0" ] && wlr-randr --output "$OUT" --transform "$ROT"
  fi
fi

BROWSER=$(command -v chromium || command -v chromium-browser)
PROFILE="$HOME/.config/pi-marquee-chromium"
# Stop Chromium offering to "restore pages" after a power cut.
sed -i 's/"exited_cleanly":false/"exited_cleanly":true/; s/"exit_type":"[^"]*"/"exit_type":"Normal"/' \
  "$PROFILE/Default/Preferences" 2>/dev/null

exec "$BROWSER" \
  --kiosk --ozone-platform=wayland \
  --user-data-dir="$PROFILE" \
  --noerrdialogs --disable-infobars --no-first-run \
  --disable-session-crashed-bubble --disable-features=Translate,TranslateUI \
  --autoplay-policy=no-user-gesture-required \
  --check-for-update-interval=31536000 \
  --password-store=basic --disable-pinch --overscroll-history-navigation=0 \
  --enable-gpu-rasterization --ignore-gpu-blocklist --enable-zero-copy ${MARQUEE_CHROMIUM_FLAGS:-} \
  "${MARQUEE_URL:-http://127.0.0.1:8080/board}"
