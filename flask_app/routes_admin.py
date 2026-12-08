"""
Page to add quotes remotely. No auth here: protect /quotes/add with Caddy basic_auth.
"""
import json
import re
from collections import Counter
from pathlib import Path
from flask import Blueprint, render_template, request, redirect, url_for, current_app, abort
from .quote_store import load_inbox, add_to_inbox, quote_tags, quote_key

bp = Blueprint("admin", __name__)

DATE_PATTERN = re.compile(r"^(\*|[0-6]) (\*|\d{2})/(\*|\d{2})/(\*|\d{4})$")
TAG_PATTERN = re.compile(r"^[a-z0-9_]+$")


def all_quotes() -> list[dict]:
    """quotes.json plus the inbox quotes not already in it, newest first."""
    path = Path(current_app.static_folder) / "data/quotes.json"
    with open(path, "r", encoding="utf-8") as file:
        committed = json.load(file)
    known = {quote_key(q) for q in committed}
    pending = [q for q in load_inbox() if quote_key(q) not in known]
    return [
        {"lines": q["lines"], "tags": quote_tags(q), "date": q.get("date"), "pending": is_pending}
        for quotes, is_pending in ((pending, True), (committed, False))
        for q in reversed(quotes)
    ]


def tag_counts(quotes: list[dict]) -> list[tuple[str, int]]:
    """(tag, number of quotes) from all_quotes(), most used first."""
    return Counter(tag for q in quotes for tag in q["tags"]).most_common()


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


def tags_from_form(form) -> list[str]:
    """Ticked known tags, then the new ones typed in (comma or space separated), deduplicated."""
    typed = re.split(r"[,\s]+", form.get("new_tags", ""))
    tags = (tag.strip().lower() for tag in form.getlist("tag") + typed)
    return list(dict.fromkeys(tag for tag in tags if tag))


def quote_from_form(form) -> tuple[dict, list[str]]:
    """Build a quote object from the form, and the list of errors (empty if valid)."""
    errors = []
    tags = tags_from_form(form)
    date = form.get("date", "").strip()
    lines = []
    for author, text in zip(form.getlist("author"), form.getlist("quote")):
        # The site renders the two characters "\n" as a line break
        text = smart_quotes(text.strip().replace("\r\n", "\n")).replace("\n", "\\n")
        if text:
            lines.append({"author": smart_quotes(author.strip()), "quote": text})

    if not lines:
        errors.append("The quote is empty.")
    if not tags:
        errors.append("Pick at least one tag.")
    bad_tags = [tag for tag in tags if not TAG_PATTERN.match(tag)]
    if bad_tags:
        errors.append(f"Tags must be lowercase letters, digits or underscores (e.g. basic, lyric): "
                      f"{', '.join(bad_tags)}.")
    is_dated = "date" in tags
    if is_dated and not DATE_PATTERN.match(date):
        errors.append('Date quotes need a pattern "D dd/mm/YYYY", e.g. "* 25/12/*" or "0 */*/*".')
    if date and not is_dated:
        errors.append('A date pattern only works with the "date" tag.')

    # One tag stays a string, as in quotes.json; several make a list
    quote = {"lines": lines, "tag": tags[0] if len(tags) == 1 else tags}
    if is_dated:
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

    quotes = all_quotes()
    counts = tag_counts(quotes)
    return render_template(
        "quotes/add_quote.html",
        browsing=request.method == "GET" and request.args.get("view") == "list",
        quotes=quotes,
        tag_counts=counts,
        errors=errors,
        form=request.form,
        added=request.args.get("added") == "1",
        tags=[tag for tag, _ in counts],
        selected_tags=tags_from_form(request.form),
        pending=list(reversed(load_inbox())),
    ), (400 if errors else 200)
