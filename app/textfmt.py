"""Text helpers: keep every line inside the board's character set and width.

Line markup understood by fit():
    ^TEXT        centred
    >TEXT        right-aligned
    @TEXT        right-aligned in the accent colour (handled by the board)
    LEFT|RIGHT   left part flush left, right part flush right
    anything else is left-aligned
"""
import unicodedata

# Must match the DRUM string patched into vendor/solari.js by install.sh.
DRUM = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;!?'-/%+°()&#"
ALLOWED = set(DRUM)

_SUBS = {
    "‘": "'", "’": "'", "“": "'", "”": "'", '"': "'",
    "–": "-", "—": "-", "…": "...", "_": " ", "*": " ",
    "º": "°", "=": "-", "[": "(", "]": ")", "{": "(", "}": ")",
    "<": "(", ">": ")", "\t": " ", "£": "#",
}


def clean(text):
    """Upper-case, strip accents, and replace anything the drum can't show."""
    if text is None:
        return ""
    out = []
    for ch in str(text):
        ch = _SUBS.get(ch, ch)
        if len(ch) > 1:
            out.append(ch.upper())
            continue
        if ch not in ALLOWED and ch.upper() not in ALLOWED:
            base = unicodedata.normalize("NFKD", ch)
            base = "".join(c for c in base if not unicodedata.combining(c))
            ch = base if base and base.upper() in ALLOWED else " "
        out.append(ch.upper())
    return "".join(out)


def fit(line, cols):
    """Apply alignment markup and return a line no wider than cols."""
    line = "" if line is None else str(line)
    if line.startswith("@"):
        return "@" + clean(line[1:]).strip()[:cols]
    if line.startswith("^"):
        body = clean(line[1:]).strip()[:cols]
        pad = (cols - len(body)) // 2
        return " " * pad + body
    if line.startswith(">"):
        body = clean(line[1:]).strip()[:cols]
        return body.rjust(cols)
    if "|" in line:
        left, right = line.split("|", 1)
        left, right = clean(left).strip(), clean(right).strip()
        right = right[:cols]
        room = cols - len(right) - 1
        if room < 1:
            return right.rjust(cols)
        left = left[:room]
        return left + " " * (cols - len(left) - len(right)) + right
    return clean(line).rstrip()[:cols]


def wrap(text, cols):
    """Word-wrap free text into board-width lines."""
    words = clean(text).split()
    lines, cur = [], ""
    for w in words:
        while len(w) > cols:
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(w[:cols])
            w = w[cols:]
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= cols:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def paginate(header, rows_body, rows):
    """Split body lines into pages that each start with header.

    If more than one page is needed the header gets ' 1/3' etc.
    """
    per = max(1, rows - 1 if header else rows)
    chunks = [rows_body[i:i + per] for i in range(0, len(rows_body), per)] or [[]]
    pages = []
    for i, chunk in enumerate(chunks):
        if header:
            h = header
            if len(chunks) > 1:
                h = f"{header.lstrip('^')} {i + 1}/{len(chunks)}"
                h = "^" + h if header.startswith("^") else h
            pages.append([h] + chunk)
        else:
            pages.append(chunk)
    return pages


def human_bytes(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if n < 1000 or unit == "PB":
            return f"{n:.0f}{unit}" if n >= 10 or unit == "B" else f"{n:.1f}{unit}"
        n /= 1000
    return f"{n:.1f}PB"


def human_duration(seconds):
    seconds = int(max(0, seconds))
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d}D {h}H"
    if h:
        return f"{h}H {m}M"
    return f"{m}M"
