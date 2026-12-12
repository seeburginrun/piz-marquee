#!/bin/bash
# Build the three device packages from this repository:
#   dist/splitflap.zip   7" split-flap board (Pi 4)        DEVICE=v1
#   dist/scrollbot.zip   Scroll Bot (Pi Zero W)     DEVICE=scroll
#   dist/unicorn.zip     Unicorn HAT HD (Pi 3)      DEVICE=unicorn
# Each holds the full code, a DEVICE file (so install.sh needs no flags), the device's
# guide as README.md, the other guides in docs/, and the device's simulator.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$REPO/dist"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
command -v zip >/dev/null || { echo "Needs zip (apt install zip)"; exit 1; }

build() {
  local name=$1 device=$2 guide=$3 sim=${4:-}
  local d="$WORK/$name"
  mkdir -p "$d"
  ( cd "$REPO" && tar cf - --exclude=.git --exclude=dist --exclude=docs --exclude=tools \
      --exclude=scripts --exclude=config --exclude=venv --exclude=__pycache__ \
      --exclude=README.md --exclude=app/static/vendor/solari.js . ) | ( cd "$d" && tar xf - )
  echo "$device" > "$d/DEVICE"
  cp "$REPO/docs/$guide" "$d/README.md"
  mkdir -p "$d/docs"
  for g in setup-splitflap.md setup-scrollbot.md setup-unicorn.md vmware.md hardware.md troubleshooting.md; do
    [ "$g" = "$guide" ] || cp "$REPO/docs/$g" "$d/docs/$g"
  done
  cp -r "$REPO/docs/images" "$d/docs/images"
  # links in the device README now point into docs/
  sed -i 's#](vmware.md)#](docs/vmware.md)#g; s#](setup-\([a-z]*\)\.md)#](docs/setup-\1.md)#g;
          s#](troubleshooting.md#](docs/troubleshooting.md#g; s#see setup-splitflap.md#see docs/setup-splitflap.md#g' "$d/README.md"
  [ -n "$sim" ] && cp "$REPO/tools/$sim" "$d/"
  chmod +x "$d/install.sh" "$d"/bin/*
  mkdir -p "$DIST"
  rm -f "$DIST/$name.zip"
  ( cd "$WORK" && zip -qr "$DIST/$name.zip" "$name" )
  echo "Built dist/$name.zip ($(unzip -Z1 "$DIST/$name.zip" | grep -vc '/$') files)"
}

build splitflap v1      setup-splitflap.md
build scrollbot scroll  setup-scrollbot.md scrollbot_sim.py
build unicorn   unicorn setup-unicorn.md   unicorn_sim.py
