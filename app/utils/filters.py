"""Jinja filters for consistent date, number and text formatting."""
from datetime import date, datetime

from markupsafe import Markup, escape

from app.models.base import utcnow


def format_date(value, fmt="%d %b %Y"):
    return value.strftime(fmt) if isinstance(value, (date, datetime)) else "—"


def format_datetime(value, fmt="%d %b %Y, %H:%M"):
    return value.strftime(fmt) if isinstance(value, datetime) else "—"


def time_ago(value):
    if not isinstance(value, datetime):
        return "—"
    seconds = int((utcnow() - value).total_seconds())
    if seconds < 60:
        return "just now"
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= size:
            n = seconds // size
            return f"{n} {unit}{'s' if n != 1 else ''} ago"
    return "just now"


def file_size(num_bytes):
    num = float(num_bytes or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024


def nl2br(value):
    return Markup("<br>".join(escape(value or "").split("\n")))


def safe_url(value):
    """Only allow absolute http(s) URLs in href attributes (blocks javascript: and data:)."""
    value = (value or "").strip()
    return value if value.lower().startswith(("https://", "http://")) else None


def url_host(value):
    url = safe_url(value)
    if not url:
        return ""
    host = url.split("://", 1)[1].split("/", 1)[0]
    return host[4:] if host.startswith("www.") else host


def money(value, currency="EUR"):
    if value is None:
        return "—"
    symbol = {"EUR": "€", "GBP": "£", "USD": "$", "CAD": "CA$", "AUD": "A$", "SEK": "SEK ", "INR": "₹"}.get(currency, currency + " ")
    return f"{symbol}{value:,.0f}"


def as_choices(values):
    """Turn ["A", "B"] or {"a": "A"} into [(value, label)] pairs for select menus."""
    if isinstance(values, dict):
        return list(values.items())
    return [(v, v) for v in values]


def iso_utc(value):
    """Naive UTC datetime -> ISO 8601 with Z, for <time datetime> and JavaScript."""
    return value.strftime("%Y-%m-%dT%H:%M:%SZ") if isinstance(value, datetime) else ""


def zip_pairs(values, labels):
    """Pair two sequences into [(value, label)] for select menus."""
    return list(zip(values, labels))


def highlight(text, words):
    """Wrap search words in <mark>. The text is HTML-escaped FIRST, so nothing in it (or in the
    query) can become markup; only our own <mark> tags are added."""
    import re
    from markupsafe import Markup, escape
    escaped = str(escape(text or ""))
    words = [str(escape(w)) for w in (words or []) if w]
    if not words:
        return Markup(escaped)
    # Short words (< 3 letters) are highlighted only as whole words, matching how search treats them.
    parts = [rf"(?<!\w){re.escape(w)}(?!\w)" if len(w) < 3 else re.escape(w)
             for w in sorted(words, key=len, reverse=True)]
    pattern = re.compile("|".join(parts), re.IGNORECASE)
    return Markup(pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", escaped))


def register_filters(app):
    app.jinja_env.filters.update(
        date=format_date, datetime=format_datetime, time_ago=time_ago, file_size=file_size, nl2br=nl2br,
        safe_url=safe_url, url_host=url_host, money=money, as_choices=as_choices, iso_utc=iso_utc, highlight=highlight, zip_pairs=zip_pairs,
    )
