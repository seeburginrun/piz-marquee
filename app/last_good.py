"""The last settings the display worked with, and going back to them when a change stops it.

The display tells the web service which settings it is showing (``/api/board?shown=<id>``), or
nothing while it is starting. New settings are on trial until the display has shown them for STEADY
seconds without a restart. Then they're copied to a zip. If that hasn't happened after LIMIT
seconds, the copy goes back, unless the display wasn't working before the change either.
"""
import hashlib
import io
import os
import shutil
import zipfile
from pathlib import Path

STEADY = 60
LIMIT = 180
BOOT_LIMIT = 300            # a Pi Zero takes a while to start everything


class LastGood:
    def __init__(self, config, device):
        self.config = Path(config)
        self.zip = self.config / f".last-good-{device}.zip"
        self.good = self.rev(self._saved())
        self.trial = None           # the id of the settings on trial
        self.can_undo = False
        self.started = self.limit = 0
        self.shown, self.seen, self.worked = "", None, None
        self.steady, self.falls = None, 0
        self.first = True
        self.tried = False          # went back, and the display hasn't worked since

    def files(self):
        names = ["settings.yaml", "sources.yaml", "drawings.yaml"]
        names += sorted(f"playlists/{p.name}" for p in (self.config / "playlists").glob("*.yaml"))
        return {n: (self.config / n).read_bytes() for n in names if (self.config / n).is_file()}

    @staticmethod
    def rev(files):
        """A short id for these settings, or None for none."""
        return hashlib.sha1(repr(sorted(files.items())).encode()).hexdigest()[:12] if files else None

    def _saved(self):
        try:
            with zipfile.ZipFile(self.zip) as z:
                return {n: z.read(n) for n in z.namelist()}
        except (OSError, zipfile.BadZipFile):
            return {}

    def report(self, shown, now):
        """The display asked for its pages. ``shown``: the settings it's showing, "" while starting."""
        self.shown, self.seen = shown, now
        if shown:
            self.worked = now
        elif self.steady is not None:
            self.steady, self.falls = None, self.falls + 1

    def check(self, rev, ok, now):
        """Call every few seconds with the settings' id and whether the web service could use them.
        "saved" when they've proved themselves, "undo" when it's time for restore(), or None."""
        first, self.first = self.first, False
        if rev == self.good:
            self.trial = None
            self.tried = self.tried and self.shown != rev
            return None
        if rev != self.trial:
            worked = self.worked is not None and now - self.worked < STEADY
            self.can_undo = self.good is not None and not self.tried and (first or worked or (self.trial is not None and self.can_undo))
            self.trial, self.started, self.limit = rev, now, BOOT_LIMIT if first else LIMIT
            self.steady, self.falls = None, 0
        heard = self.seen is not None and now - self.seen < 30
        if ok and heard and self.shown == rev:
            self.steady = now if self.steady is None else self.steady
            if now - self.steady >= STEADY:
                return "saved" if self._save(rev) else None
        elif ok and heard and self.shown:
            self.started = now          # still busy with a long page from before the change
        else:
            self.steady = None
        if self.can_undo and now - self.started >= self.limit and (self.steady is None or self.falls > 1):
            return "undo"
        return None

    def _save(self, rev):
        files = self.files()
        if self.rev(files) != rev:      # changed again since
            return False
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in files.items():
                z.writestr(name, data)
        tmp = self.zip.with_suffix(".tmp")
        tmp.write_bytes(buf.getvalue())
        os.replace(tmp, self.zip)
        self.good, self.trial, self.tried = rev, None, False
        return True

    def restore(self):
        """Put the copy back. What it replaces stays beside it as .bak, and playlists added since
        stay. Returns the names of the files that changed."""
        saved, now, changed = self._saved(), self.files(), []
        for name, data in saved.items():
            if now.get(name) == data:
                continue
            path = self.config / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                shutil.copy2(path, f"{path}.bak")
            tmp = path.with_suffix(".yaml.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, path)
            changed.append(name)
        for name in now.keys() - saved.keys():
            if not name.startswith("playlists/"):
                os.replace(self.config / name, f"{self.config / name}.bak")
                changed.append(name)
        self.trial, self.tried = None, True         # a second try can't help
        return sorted(changed)
