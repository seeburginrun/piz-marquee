# Architecture

One Python web service and one display driver per device. The mode comes from `MARQUEE_DEVICE`
in `/etc/default/pi-marquee` (`board`, `scroll` or `unicorn`), which the installer sets.

```
                         ┌───────────────────────── /opt/pi-marquee ─────────────────────────┐
  browser (admin) ──────▶│ pi-marquee-web  app/server.py  :8080                               │
                         │   ├─ resolves config/playlists/<active>.yaml every refresh_seconds │
                         │   │    via sources.py / scroll_sources.py / unicorn_sources.py     │
                         │   ├─ /api/board  → what the display should show now                │
                         │   ├─ config editor, settings, messages, maintenance (pi-marquee-maint)     │
                         │   └─ Unicorn: LEDs ← shm (the admin page's live view)              │
                         │                                                                    │
                         │ display service (one of):                                          │
                         │   pi-marquee-kiosk    Cage → Chromium → /board (board.js + Solari)  │
                         │   pi-marquee-scroll   bin/scrollbot.py → Scroll pHAT HD (I2C)       │
                         │   pi-marquee-unicorn  bin/unicorn.py  → Unicorn HAT HD (SPI)        │
                         └────────────────────────────────────────────────────────────────────┘
  sources ◀── Open-Meteo · Home Assistant /api/template · Unraid GraphQL · Tautulli · sources.yaml family data
```

## Services

| Unit | Runs | Mode |
|---|---|---|
| `pi-marquee-web` | `python3 app/server.py` (Waitress, 8 threads) | all |
| `pi-marquee-kiosk` | `cage -s -- bin/kiosk.sh` on tty1, via PAM session `pi-marquee-kiosk` | board |
| `pi-marquee-scroll` | `venv/bin/python bin/scrollbot.py` | scroll |
| `pi-marquee-unicorn` | `venv/bin/python bin/unicorn.py` | unicorn |

The drivers poll `/api/board` once a second from localhost (no auth needed there) and report what
they're showing to `/api/now`. A broken data source never stops a display: its item is skipped and
the error appears in the admin page.

The drivers also send the id of the settings they're showing (`/api/board?shown=<id>`, empty while
they start). `app/last_good.py` uses it. Once a change has been on the display for 60 seconds, the
settings are copied to `.last-good-<device>.zip` in the config folder. If the display was working
before the change and doesn't manage that within 3 minutes (5 after a restart), the copy goes back
and the display service restarts.

## Configuration

`/opt/pi-marquee/config/` (mode 700, owned by the service user):

| File | Contents |
|---|---|
| `settings.yaml` | Active playlist, display settings, screen brightness and off/on times. Rewritten by the admin page |
| `sources.yaml` | Connection details and family data. **Same format on every device**; holds tokens |
| `playlists/*.yaml` | `pages:` list of items with a `type`, options, and optional `when:` / `label:` |
| `drawings.yaml` | Pictures from the pixel editor: rows of `#`, `+` and `.` on the Scroll Bot, rows of hex colours on the Unicorn |
| `.admin_password` | Werkzeug password hash (`pi-marquee-passwd`) |
| `.api_tokens` | Machine tokens: name, scopes and a SHA-256 of the token (`pi-marquee-token`) |

Saving through the admin page validates the YAML and the page types, and keeps a `.bak` of the
previous version.

### Page types by mode

| Board (`sources.py`) | Scroll Bot (`scroll_sources.py`) | Unicorn (`unicorn_sources.py`) |
|---|---|---|
| text, clock, weather, homeassistant, birthdays, countdown, bins, weekday, unraid, docker, plex, jellyfin, air, pollen, labman, calendar | clock, text, big, animation, drawing, weather, bins, countdown, birthdays, weekday, docker, unraid, plex, jellyfin, air, pollen, homeassistant, labman, calendar | clock, effect, text, drawing, weather, docker, unraid, plex, jellyfin, air, pollen, bins, countdown, birthdays, weekday, homeassistant, labman, calendar |

All modes share the data fetching (HTTP cache, Unraid GraphQL helpers, date parsing) in `sources.py`.

## What `/api/board` returns

- **Board:** `pages` (fixed-width lines with `^` centre, `>` right, `@` accent, `L|R` markup already
  applied), display settings and a `version` hash. `board.js` reloads itself when the display settings
  or `reload` token change.
- **Scroll Bot and Unicorn:** `items`, each `{name, kind, when, steps}`, plus `message`, `play`
  (on-demand animation), `display`, `screen`, `now`, and for Unicorn `last_key_at`.

### Visual steps

A step is a small dict played the same way by the driver and, for the Scroll Bot, by the admin
preview (`static/scroll-visuals.js` mirrors `visuals.py`; keep them in step).

| Scroll Bot `v` | Unicorn `v` |
|---|---|
| `clock`, `anim` (teeth, smile, frown, surprised, tongue, yawn, wave, equaliser, heartbeat, rain, plasma), `wave`, `eq`, `heart`, `rain`, `graph`, `icon`, `big`, `scroll`, `flash`, `plasma`, `drawing`, `blank` | `clock`, `icon` (weather icon strip), `temp`, `dots` (containers), `bin`, `number`, `scroll`, `eq`, `heart`, `alert`, `flash`, `drawing`, `effect` |

Example: a Scroll Bot bins item resolves to
`[{"v":"icon","icon":"bin","text":"TUE","secs":3}, {"v":"scroll","text":"TOMORROW: GREY BIN + GREEN BIN"}]`.

## API

All routes except `/logo.svg` need the admin login. `/board`, `/static/*`, `/api/board` and `/api/now`
also answer localhost without it.

Other apps (Home Assistant, scripts, a homelab dashboard) use a token instead: `Authorization: Bearer <token>`, made with
`sudo pi-marquee-token add <name> <scopes>`. A token opens only its scopes: `message`
(`POST`/`DELETE /api/message`), `play` (`POST /api/play`), `status` (`GET /api/status`) and
`control` (`PATCH /api/settings` with only `playlist`; `POST /api/action` with `screen-on`,
`screen-off`, `reload-board` or `refresh-data`). Only a
SHA-256 of each token is kept, in `config/.api_tokens`.

| Route | Purpose |
|---|---|
| `GET /admin`, `GET /board` | Admin page for the mode; the board page (board mode) |
| `GET /api/board` | Resolved content for the display |
| `POST /api/message`, `DELETE /api/message` | Quick message `{text, minutes}` / clear it. With the admin login, `everywhere: true` (or `?everywhere=1` to clear) also sends it to the `displays` in `sources.yaml` |
| `POST /api/play` (alias `/api/scroll/play`) | On-demand animation or effect `{name}`; Unicorn also takes `clock` |
| `POST /api/now` (alias `/api/scroll/now`) | Driver reports what it's showing |
| `GET /api/config`, `GET/PUT/DELETE /api/config/<file>` | List, read, validate-and-save, delete (playlists only) config files |
| `POST /api/preview` | Resolve unsaved playlist YAML and report source errors |
| `PATCH /api/settings` | Change settings (playlist, display, screen); values are clamped |
| `GET /api/backup`, `POST /api/backup` | Zip of all YAML config / put one back (form field `file`). Every file is checked first, so a bad one changes nothing |
| `GET /api/drawings`, `PUT/DELETE /api/drawings/<name>` | List, save `{rows}` and delete drawings (LED boards) |
| `POST /api/drawings/<name>/show`, `POST /api/drawings/<name>/playlist` | Show a drawing for 10 seconds / add it to the end of the active playlist |
| `GET /api/status` | Host, model, temperature, memory, disk, Wi-Fi, under-voltage, services, source health |
| `POST /api/action` | `restart-kiosk` (restarts the display service), `restart-web`, `update-app`, `update-os`, `reboot`, `shutdown`, plus `reload-board`, `screen-on/off`, `refresh-data` |
| `GET /api/logs?unit=web\|kiosk\|update` | Last 200 journal lines |
| `GET /api/unicorn/leds` | Current 16×16 frame, 768 RGB bytes |

Privileged actions go through `/usr/local/sbin/pi-marquee-maint`, the only command in
`/etc/sudoers.d/pi-marquee` (validated with `visudo` before install).

## Environment variables

Set in `/etc/default/pi-marquee` or for development:

| Variable | Default | Used by |
|---|---|---|
| `MARQUEE_DEVICE` | `board` | server: `board`, `scroll` or `unicorn` |
| `MARQUEE_PORT` | `8080` | server, drivers |
| `MARQUEE_CONFIG` | `/opt/pi-marquee/config` | server |
| `MARQUEE_URL`, `MARQUEE_ROTATE`, `MARQUEE_MODE`, `MARQUEE_CHROMIUM_FLAGS` | | kiosk: page, rotation, forced screen mode (VMs), extra flags |
| `MARQUEE_API` | `http://127.0.0.1:$MARQUEE_PORT` | drivers |
| `MARQUEE_LEDS` | `/dev/shm/pi-marquee-unicorn.leds` | server, Unicorn driver |
| `MARQUEE_MAINT` | `/usr/local/sbin/pi-marquee-maint` | server |

## Security model

- Admin page: HTTP basic auth on the LAN. Don't port-forward it; put it behind SWAG and Authentik
  forward-auth if it's ever needed remotely.
- `sources.yaml` holds tokens; only the service user can read the config folder.
- SSH: keys only, no root login (`/etc/ssh/sshd_config.d/10-pi-marquee.conf`, installed only if
  `authorized_keys` already has a key).
- Journal capped at 50 MB to spare the SD card.
