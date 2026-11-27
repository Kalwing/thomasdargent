"""
Page to add quotes remotely. No auth here: protect /quotes/add with Caddy basic_auth.
"""
import json
import re
from collections import Counter
from pathlib import Path
from flask import Blueprint, render_template, request, redirect, url_for, current_app, abort
from .quote_store import load_inbox, add_to_inbox

bp = Blueprint("admin", __name__)

DATE_PATTERN = re.compile(r"^(\*|[0-6]) (\*|\d{2})/(\*|\d{2})/(\*|\d{4})$")
TAG_PATTERN = re.compile(r"^[a-z0-9_]+$")


def known_tags() -> list[str]:
    path = Path(current_app.static_folder) / "data/quotes.json"
    with open(path, "r", encoding="utf-8") as file:
        quotes = json.load(file) + load_inbox()
    counts = Counter(q["tag"] for q in quotes if q["tag"])
    return [tag for tag, _ in counts.most_common()]  # most used first


OPENING_CONTEXT = set(" \t\n([{\u2018\u201c\u2014\u2013-/")


def smart_quotes(text: str) -> str:
    """
    Typographic quotes: "a" -> \u201ca\u201d, 'a' -> \u2018a\u2019, it's -> it\u2019s, '90s -> \u201990s.
    HTML tags are left untouched (quotes are rendered as HTML on the site).
    """
    out = []
    prev = None  # last character of text outside HTML tags
    in_tag = False
    for i, char in enumerate(text):
        if in_tag:
            in_tag = char != ">"
            out.append(char)
            continue
        if char == "<" and ">" in text[i:]:
            in_tag = True
            out.append(char)
            continue
        opening = prev is None or prev in OPENING_CONTEXT
        if char == '"':
            char = "\u201c" if opening else "\u201d"
        elif char == "'":
            following = text[i + 1:i + 2]
            char = "\u2018" if opening and not following.isdigit() else "\u2019"
        out.append(char)
        prev = char
    return "".join(out)


def quote_from_form(form) -> tuple[dict, list[str]]:
    """Build a quote object from the form, and the list of errors (empty if valid)."""
    errors = []
    tag = form.get("tag", "").strip().lower()
    date = form.get("date", "").strip()
    lines = []
    for author, text in zip(form.getlist("author"), form.getlist("quote")):
        # The site renders the two characters "\n" as a line break
        text = smart_quotes(text.strip().replace("\r\n", "\n")).replace("\n", "\\n")
        if text:
            lines.append({"author": smart_quotes(author.strip()), "quote": text})

    if not lines:
        errors.append("The quote is empty.")
    if not TAG_PATTERN.match(tag):
        errors.append("Tag must be lowercase letters, digits or underscores (e.g. basic, lyric).")
    if tag == "date" and not DATE_PATTERN.match(date):
        errors.append('Date quotes need a pattern "D dd/mm/YYYY", e.g. "* 25/12/*" or "0 */*/*".')
    if date and tag != "date":
        errors.append('A date pattern only works with the "date" tag.')

    quote = {"lines": lines, "tag": tag}
    if tag == "date":
        quote["date"] = date
    return quote, errors


@bp.route("/quotes/add", methods=["GET", "POST"])
def add_quote():
    errors = []
    if request.method == "POST":
        # Basic auth is resent by the browser on cross-site posts: refuse them (CSRF),
        # quotes are rendered unescaped on public pages.
        if request.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
            abort(403)
        quote, errors = quote_from_form(request.form)
        if not errors:
            add_to_inbox(quote)
            return redirect(url_for("admin.add_quote", added=1), code=303)

    return render_template(
        "quotes/add_quote.html",
        errors=errors,
        form=request.form,
        added=request.args.get("added") == "1",
        tags=known_tags(),
        pending=list(reversed(load_inbox())),
    ), (400 if errors else 200)
