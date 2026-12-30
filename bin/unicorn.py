#!/usr/bin/env python3
"""Unicorn HAT HD driver: pi-marquee cards and effects on 16x16 RGB LEDs.

Runs as the pi-marquee-unicorn service. It polls the local web service for the
resolved playlist, messages and requests, and draws everything with Pimoroni's
unicornhathd library.

  unicorn.py               # on the Pi, drives the HAT
  unicorn.py --terminal    # anywhere: draws the 16x16 in the terminal instead
"""
import argparse
import datetime as dt
import logging
import os
import signal
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, HERE)
import unicorn_visuals as U            # noqa: E402
from scrollbot import Feed, in_window  # noqa: E402  (shared polling and schedule helpers)

log = logging.getLogger("unicorn")
N = 16
LED_SHM = os.environ.get("MARQUEE_LEDS", "/dev/shm/pi-marquee-unicorn.leds")


# ── outputs ──────────────────────────────────────────────

class LEDFile:
    """Mirrors every frame to shared memory so the admin page can show it."""

    def __init__(self):
        self.fd = os.open(LED_SHM, os.O_RDWR | os.O_CREAT, 0o644)
        os.ftruncate(self.fd, 768)

    def write(self, frame):
        buf = bytearray(768)
        i = 0
        for row in frame:
            for r, g, b in row:
                buf[i] = int(max(0, min(1, r)) * 255)
                buf[i + 1] = int(max(0, min(1, g)) * 255)
                buf[i + 2] = int(max(0, min(1, b)) * 255)
                i += 3
        os.pwrite(self.fd, bytes(buf), 0)


class HAT:
    def __init__(self):
        import unicornhathd
        self.u = unicornhathd
        self.rot = None
        self.level = None

    def configure(self, brightness, rotate):
        if rotate != self.rot:
            (getattr(self.u, "set_rotation", None) or self.u.rotation)(rotate)
            self.rot = rotate
        if brightness != self.level:
            (getattr(self.u, "set_brightness", None) or self.u.brightness)(max(0.05, min(1.0, brightness)))
            self.level = brightness

    def draw(self, frame):
        for y, row in enumerate(frame):
            for x, (r, g, b) in enumerate(row):
                # unicornhathd counts x from the right (Pimoroni's examples draw at width - x - 1)
                self.u.set_pixel(N - 1 - x, y, int(max(0, min(1, r)) * 255), int(max(0, min(1, g)) * 255), int(max(0, min(1, b)) * 255))
        self.u.show()

    def clear(self):
        self.u.off()


class Terminal:
    def __init__(self):
        if os.name == "nt":
            os.system("")
        self.brightness = 1.0
        sys.stdout.write("\x1b[?25l\x1b[2J")

    def configure(self, brightness, rotate):
        self.brightness = max(0.3, brightness)

    def draw(self, frame):
        out = ["\x1b[H"]
        for row in frame:
            out.append("  ")
            for r, g, b in row:
                c = [int(max(0, min(1, v)) * 255 * self.brightness) for v in (r, g, b)]
                c = c if max(c) > 18 else [24, 24, 28]
                out.append("\x1b[38;2;%d;%d;%dm██" % tuple(c))
            out.append("\x1b[0m\n")
        sys.stdout.write("".join(out))
        sys.stdout.flush()

    def clear(self):
        self.draw(U.blank())


# ── player ───────────────────────────────────────────────

class Player:
    def __init__(self, out, feed):
        self.out, self.feed = out, feed
        self.leds = LEDFile()
        self.index = 0
        self.seen_play = None
        self.seen_msg = None
        self.msg_next = 0.0
        self.asleep = False
        self.dim = 1.0
        self.rev = None                 # the id of the settings last applied

    def cfg(self):
        d = self.feed.get() or {}
        return d, d.get("display") or {}, d.get("screen") or {}

    def show(self, frame):
        self.out.draw(frame)
        self.leds.write(frame)
        self.feed.shown = self.rev

    def apply_settings(self):
        d, disp, scr = self.cfg()
        self.out.configure(scr.get("brightness", 50) / 100 * self.dim, int(disp.get("rotate", 0)))
        self.rev = d.get("config")

    def pending(self):
        d = self.feed.get() or {}
        play, msg = d.get("play"), d.get("message")
        if play and self.seen_play is not None and play.get("id") != self.seen_play:
            return True
        if msg and msg.get("id") != self.seen_msg and msg.get("until", 0) > time.time():
            return True
        return False

    def run_steps(self, steps, interruptible=True):
        speed = self.cfg()[1].get("scroll_speed") or 20
        for step in steps:
            for frame, secs in U.step_frames(step, speed):
                self.show(frame)
                end = time.monotonic() + secs
                while time.monotonic() < end:
                    time.sleep(min(0.1, max(0.0, end - time.monotonic())))
                    if interruptible and self.pending():
                        return False
                if interruptible and self.pending():
                    return False
        return True

    def asleep_now(self):
        _, _, scr = self.cfg()
        # screen.off: set by the screen-off action (Home Assistant: night, nobody home)
        return bool(scr.get("off")) or in_window(scr.get("off_at"), scr.get("on_at"), dt.datetime.now())

    def handle_interrupts(self):
        d = self.feed.get() or {}
        play, msg = d.get("play"), d.get("message")
        if self.seen_play is None:
            self.seen_play = (play or {}).get("id", 0)
        if play and play.get("id") != self.seen_play:
            self.seen_play = play["id"]
            name = play["name"]
            self.feed.report({"kind": "anim", "name": name, "seq": play["id"]})
            if play.get("steps"):                                 # a drawing from the admin page
                self.run_steps(play["steps"], True)
            elif name == "clock":
                self.run_steps([{"v": "clock", "secs": 10}], False)
            else:
                self.run_steps([{"v": "effect", "name": name, "secs": 15}], True)
        if msg and msg.get("until", 0) > time.time():
            repeat = 60 * ((d.get("display") or {}).get("message_repeat_minutes") or 3)
            if msg.get("id") != self.seen_msg or time.time() >= self.msg_next:
                self.seen_msg = msg["id"]
                self.msg_next = time.time() + repeat
                self.feed.report({"kind": "message", "text": msg.get("text"), "seq": time.time()})
                self.run_steps(msg.get("steps") or [], interruptible=False)

    def sleep_check(self):
        off = self.asleep_now()
        if off and not self.asleep:
            for k in range(10, -1, -1):                          # fade out
                self.dim = k / 10
                self.apply_settings()
                time.sleep(0.15)
            self.out.clear()
            self.show(U.blank())
            self.asleep = True
            self.feed.report({"kind": "asleep", "seq": time.time()})
        elif not off and self.asleep:
            self.asleep = False
            self.dim = 1.0
        return self.asleep

    def loop(self):
        while self.feed.get() is None:
            self.show(U.blank())
            time.sleep(0.5)
        log.info("connected; starting playback")
        while True:
            self.apply_settings()
            if self.sleep_check():
                self.feed.shown = self.rev
                self.handle_interrupts()
                time.sleep(1)
                continue
            self.handle_interrupts()
            d = self.feed.get() or {}
            items = d.get("items") or []
            if not items:
                self.run_steps([{"v": "clock", "secs": 5}])
                continue
            if self.index >= len(items):
                self.index = 0
            item = items[self.index]
            self.feed.report({"kind": "item", "index": self.index, "name": item.get("name"), "seq": time.time()})
            if self.run_steps(item.get("steps") or []):
                self.index += 1


def main():
    ap = argparse.ArgumentParser(description="Unicorn HAT HD driver")
    ap.add_argument("--terminal", action="store_true", help="draw in the terminal instead of the HAT")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.terminal:
        out = Terminal()
    else:
        try:
            out = HAT()
        except Exception as e:
            sys.exit(f"Cannot open the Unicorn HAT HD ({e}). Is SPI on and the HAT fitted? "
                     "Use --terminal to test without it.")
    # systemd stops the service with SIGTERM: exit normally so `finally` clears the LEDs
    # (otherwise the last frame stays lit after a stop, restart or update)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    player = Player(out, Feed())
    try:
        player.loop()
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
