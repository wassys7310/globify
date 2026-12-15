"""Rendering for article bodies written by administrators.

Articles use a deliberately small, safe text format instead of raw HTML:

    ## Heading            -> <h2>
    ### Sub-heading       -> <h3>
    - item                -> bullet list (consecutive lines)
    1. item               -> numbered list (consecutive lines)
    > note                -> highlighted note
    **bold**              -> <strong>
    [label](https://...)  -> external link (http/https only)
    blank line            -> paragraph break

Every piece of text is HTML-escaped first, so article content can never inject markup.
"""
import re

from markupsafe import Markup, escape

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_NUMBERED = re.compile(r"^\d+\.\s+")
WORDS_PER_MINUTE = 220


def _inline(text):
    html = str(escape(text))
    html = _BOLD.sub(r"<strong>\1</strong>", html)
    return _LINK.sub(r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', html)


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def render_article(body):
    """Return (html, headings) where headings is [(anchor, text)] for a table of contents."""
    blocks = re.split(r"\n\s*\n", (body or "").replace("\r\n", "\n").strip())
    parts, headings = [], []
    for block in blocks:
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        first = lines[0]
        if first.startswith("### "):
            parts.append(f"<h3>{_inline(first[4:])}</h3>")
            lines = lines[1:]
        elif first.startswith("## "):
            anchor = _slug(first[3:]) or f"section-{len(headings) + 1}"
            headings.append((anchor, first[3:]))
            parts.append(f'<h2 id="{escape(anchor)}">{_inline(first[3:])}</h2>')
            lines = lines[1:]
        if not lines:
            continue
        if all(line.startswith("- ") for line in lines):
            items = "".join(f"<li>{_inline(line[2:])}</li>" for line in lines)
            parts.append(f"<ul>{items}</ul>")
        elif all(_NUMBERED.match(line) for line in lines):
            items = "".join(f"<li>{_inline(_NUMBERED.sub('', line))}</li>" for line in lines)
            parts.append(f"<ol>{items}</ol>")
        elif all(line.startswith("> ") for line in lines):
            parts.append(f'<aside class="prose-note">{_inline(" ".join(line[2:] for line in lines))}</aside>')
        else:
            parts.append(f"<p>{_inline(' '.join(lines))}</p>")
    return Markup("\n".join(parts)), headings


def reading_minutes(body):
    words = len(re.findall(r"\w+", body or ""))
    return max(1, round(words / WORDS_PER_MINUTE))
