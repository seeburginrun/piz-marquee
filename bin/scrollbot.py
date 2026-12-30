#!/usr/bin/env python3
"""Scroll Bot driver: plays the pi-marquee playlist on the Scroll pHAT HD mouth.

Runs as the pi-marquee-scroll service. It polls the local pi-marquee web service
(/api/board) for the resolved playlist, messages and on-demand animations, and
draws each visual on the 17x7 LEDs with Pimoroni's scrollphathd library.

  scrollbot.py                 # on the Pi, drives the LEDs
  scrollbot.py --terminal      # anywhere: draws the mouth in the terminal instead
"""
import argparse
import datetime as dt
import json
import logging
import os
import random
import signal
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import visuals  # noqa: E402

log = logging.getLogger("scrollbot")
API = os.environ.get("MARQUEE_API", "http://127.0.0.1:%s" % os.environ.get("MARQUEE_PORT", "8080"))


# ── outputs ──────────────────────────────────────────────

class PHAT:
    """Pimoroni Scroll pHAT HD over I2C."""

    def __init__(self):
        import scrollphathd
        self.s = scrollphathd
        self.s.set_clear_on_exit(True)
        self.rotation = None
        self.level = None

    def configure(self, brightness, rotate):
        if rotate != self.rotation:
            self.s.rotate(degrees=rotate)
            self.rotation = rotate
        if brightness != self.level:
            self.s.set_brightness(max(0.02, min(1.0, brightness)))
            self.level = brightness

    def draw(self, grid):
        for y, row in enumerate(grid):
            for x, v in enumerate(row):
                self.s.set_pixel(x, y, max(0.0, min(1.0, v)))
        self.s.show()

    def clear(self):
        self.s.clear()
        self.s.show()


class Terminal:
    """Draws the mouth in a terminal, for testing without the hardware."""

    def __init__(self):
        if os.name == "nt":
            os.system("")
        self.brightness = 1.0
        sys.stdout.write("\x1b[?25l\x1b[2J")

    def configure(self, brightness, rotate):
        self.brightness = brightness

    def draw(self, grid):
        out = ["\x1b[H"]
        for row in grid:
            out.append("  ")
            for v in row:
                v = max(0.0, min(1.0, v)) * self.brightness
                r, g, b = (int(74 + (255 - 74) * v), int(28 + (179 - 28) * v), int(13 + (56 - 13) * v))
                out.append(f"\x1b[38;2;{r};{g};{b}m" + ("██" if v > 0.02 else "▪ "))
            out.append("\x1b[0m\n")
        sys.stdout.write("".join(out))
        sys.stdout.flush()

    def clear(self):
        self.draw(visuals.blank())


# ── state from the web service ───────────────────────────

class Feed:
    """Polls /api/board in the background so playback never waits on the network."""

    def __init__(self, interval=1.0):
        self.data = None
        self.ok = False
        self.shown = None               # the id of the settings on the LEDs, set by the player
        self.lock = threading.Lock()
        self.interval = interval
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                with urllib.request.urlopen(f"{API}/api/board?shown={self.shown or ''}", timeout=5) as r:
                    d = json.load(r)
                with self.lock:
                    self.data, self.ok = d, True
            except Exception as e:
                if self.ok:
                    log.warning("cannot reach the web service: %s", e)
                self.ok = False
            time.sleep(self.interval)

    def get(self):
        with self.lock:
            return self.data

    @staticmethod
    def report(now):
        try:
            req = urllib.request.Request(API + "/api/scroll/now", data=json.dumps(now).encode(),
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=3).read()
        except Exception:
            pass


# ── player ───────────────────────────────────────────────

def in_window(off_at, on_at, now):
    if not off_at or not on_at:
        return False
    off_t, on_t = dt.time.fromisoformat(str(off_at)), dt.time.fromisoformat(str(on_at))
    t = now.time()
    return (off_t <= t < on_t) if off_t < on_t else (t >= off_t or t < on_t)


class Player:
    def __init__(self, out, feed):
        self.out, self.feed = out, feed
        self.seen_play = None
        self.seen_msg = None
        self.msg_next = 0.0
        self.index = 0
        self.since_fun = 0
        self.asleep = False
        self.rev = None                 # the id of the settings last applied

    # settings helpers
    def cfg(self):
        d = self.feed.get() or {}
        return d, d.get("display") or {}, d.get("screen") or {}

    def apply_settings(self):
        d, disp, scr = self.cfg()
        self.out.configure(scr.get("brightness", 70) / 100, int(disp.get("rotate", 0)))
        self.rev = d.get("config")

    def pending(self):
        """An on-demand animation or a message waiting to interrupt?"""
        d = self.feed.get() or {}
        play, msg = d.get("play"), d.get("message")
        if play and play.get("id") != self.seen_play and self.seen_play is not None:
            return True
        if msg and msg.get("id") != self.seen_msg and msg.get("until", 0) > time.time():
            return True
        return False

    def run_steps(self, steps, interruptible=True):
        """Play steps; returns False if interrupted."""
        speed = (self.cfg()[1].get("scroll_speed") or 20)
        for step in steps:
            for grid, secs in visuals.step_frames(step, speed):
                self.out.draw(grid)
                self.feed.shown = self.rev
                end = time.monotonic() + secs
                while True:
                    left = end - time.monotonic()
                    if left <= 0:
                        break
                    time.sleep(min(left, 0.25))
                    if interruptible and secs > 0.2 and self.pending():
                        return False
                if interruptible and self.pending():
                    return False
        return True

    def handle_interrupts(self):
        d = self.feed.get() or {}
        play, msg = d.get("play"), d.get("message")
        if self.seen_play is None:                         # don't replay an old request after a restart
            self.seen_play = (play or {}).get("id", 0)
        if play and play.get("id") != self.seen_play:
            self.seen_play = play["id"]
            self.feed.report({"kind": "anim", "name": play["name"], "seq": play["id"]})
            self.run_steps(play.get("steps") or [{"v": "anim", "name": play["name"]}], interruptible=False)
        if msg and msg.get("until", 0) > time.time():
            repeat = 60 * ((d.get("display") or {}).get("message_repeat_minutes") or 3)
            if msg.get("id") != self.seen_msg or time.time() >= self.msg_next:
                self.seen_msg = msg["id"]
                self.msg_next = time.time() + repeat
                self.feed.report({"kind": "message", "text": msg.get("text"), "seq": time.time()})
                self.run_steps(msg.get("steps") or [], interruptible=False)

    def sleep_check(self):
        _, _, scr = self.cfg()
        # screen.off: set by the screen-off action (Home Assistant: night, nobody home)
        off = bool(scr.get("off")) or in_window(scr.get("off_at"), scr.get("on_at"), dt.datetime.now())
        if off and not self.asleep:
            self.feed.report({"kind": "anim", "name": "yawn", "seq": time.time()})
            self.run_steps([{"v": "anim", "name": "yawn"}], interruptible=False)
            self.out.clear()
            self.asleep = True
            self.feed.report({"kind": "asleep", "seq": time.time()})
        elif not off and self.asleep:
            self.asleep = False
            self.run_steps([{"v": "anim", "name": "smile"}], interruptible=False)
        return self.asleep

    def loop(self):
        waited = 0
        while self.feed.get() is None:                      # first contact with the web service
            if waited % 20 == 0:
                log.info("waiting for the web service at %s", API)
            self.out.draw(visuals.mouth("flat", 0.3 + 0.2 * (waited % 2)))
            time.sleep(0.5)
            waited += 1
        self.out.clear()
        log.info("connected; starting playback")
        while True:
            self.apply_settings()
            if self.sleep_check():
                self.feed.shown = self.rev
                self.handle_interrupts()                    # messages still wake it briefly
                if self.asleep:
                    self.out.clear()
                time.sleep(1)
                continue
            self.handle_interrupts()
            d, disp, _ = self.cfg()
            items = d.get("items") or []
            if not items:
                self.run_steps([{"v": "clock", "secs": 4}])
                continue
            if self.index >= len(items):
                self.index = 0
            item = items[self.index]
            self.feed.report({"kind": "item", "index": self.index, "n": item.get("n"),
                              "name": item.get("name"), "seq": time.time()})
            finished = self.run_steps(item.get("steps") or [])
            if not finished:
                continue                                    # interrupt: handled at the top of the loop
            self.index += 1
            self.since_fun += 1
            every = int(disp.get("fun_every") or 0)
            if every and self.since_fun >= every:
                self.since_fun = 0
                name = random.choice(visuals.FUN)
                self.feed.report({"kind": "anim", "name": name, "seq": time.time()})
                self.run_steps([{"v": "anim", "name": name}])


def main():
    ap = argparse.ArgumentParser(description="Scroll Bot driver")
    ap.add_argument("--terminal", action="store_true", help="draw in the terminal instead of the LEDs")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.terminal:
        out = Terminal()
    else:
        try:
            out = PHAT()
        except Exception as e:
            sys.exit(f"Cannot open the Scroll pHAT HD ({e}). Is I2C on and the pHAT fitted? "
                     "Use --terminal to test without it.")
    # systemd stops the service with SIGTERM: exit normally so `finally` clears the LEDs
    # (otherwise the last frame stays lit after a stop, restart or update)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        Player(out, Feed()).loop()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            out.clear()
        except Exception:
            pass
        if args.terminal:
            sys.stdout.write("\x1b[0m\x1b[?25h\n")


if __name__ == "__main__":
    main()
