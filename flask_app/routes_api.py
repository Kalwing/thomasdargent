from flask import Blueprint, render_template, url_for, request, current_app, jsonify
import datetime
import json
import random
from pathlib import Path
from .quote_store import load_inbox, quote_tags

bp = Blueprint("api", __name__)

@bp.route('/', methods=['GET'])
def home():
    return "", 200

@bp.route("/error_brevo", methods=["GET", "POST"])
def brevo_error():
    return {"code": "error_access"}, 400


@bp.route("/success_brevo", methods=["GET", "POST"])
def brevo_success():
    prefix = "brevo/"
    return render_template(f"{prefix}brevo_success_2.html"), 200


# QUOTE GIVER
def date_match(date: datetime.date, pattern: str) -> bool:
    """
    pattern: must follow this structure:
        "D dd/mm/YYYY" with: D the day of the week (monday=0, sunday=6)
                             dd the day of the month on two number
                             mm the month on two number
                             YYYY the year on 4 number
    if any element is equal to a single star, then all values matches for it
    """
    weekday, _date = pattern.split()
    dd, mm, yyyy = _date.split('/')
    match = True
    if weekday != '*':
        match = match and (date.weekday() == int(weekday))
    if match and dd != '*':
        match = match and (date.strftime("%d") == dd)
    if match and mm != '*':
        match = match and (date.strftime("%m") == mm)
    if match and yyyy != '*':
        match = match and (date.strftime("%Y") == yyyy)
    return match

def _pick_tagged(required: list[str], to_avoid: list[str], date: datetime.date=None) -> dict:
    """A random quote with every tag of `required` and none of `to_avoid`, or None."""
    path = Path(current_app.static_folder)/'data/quotes_sorted.json'
    with open(path, 'r') as file:
        quotes = json.loads(file.read())
    for quote in load_inbox():
        for quote_tag in quote_tags(quote):
            quotes.setdefault(quote_tag, []).append(quote)

    if any(tag not in quotes for tag in required):
        return None  # tag incorrect
    # Quotes with several tags keep them in the sorted file: a quote listed under required[0]
    # without a "tag" key has no other tag
    candidates = [quote for quote in quotes[required[0]]
                  if set(required[1:]).issubset(quote_tags(quote))
                  and not set(to_avoid).intersection(quote_tags(quote))]
    if "date" in required:
        tested_date = date if date is not None else datetime.date.today()
        candidates = [quote for quote in candidates if date_match(tested_date, quote["date"])]
    else:
        # A quote tagged both "date" and `tag` only shows up at its date
        candidates = [quote for quote in candidates if "date" not in quote]
    if not candidates:
        return None
    return {k: v for k, v in random.choice(candidates).items() if k != "tag"}


def pick_quote(date: datetime.date=None, tags: list[str] | str=(), to_avoid: list[str]=(), date_freq: float=0.25) -> dict:
    """
    A random quote having every tag of `tags` (AND) and none of `to_avoid` (OR), or None if there is none.
    "date" is only a flag: with probability `date_freq`, try a quote dated today first,
    and if there is none, pick without it.
    """
    tags = [tags] if isinstance(tags, str) else list(tags)
    if set(tags).intersection(to_avoid):
        return None
    other_tags = [tag for tag in tags if tag != "date"]
    # Decide if we check on date related quote before reading a file for nothing
    if "date" in tags and random.random() < date_freq:
        quote = _pick_tagged(other_tags + ["date"], to_avoid, date)
        if quote is not None:
            return quote
    if other_tags:
        return _pick_tagged(other_tags, to_avoid)

    path = Path(current_app.static_folder)/'data/quotes.json'
    with open(path, 'r') as file:
        quote_array = json.loads(file.read()) + load_inbox()
    # dated quote should only appear at the defined date
    excluded = {"date", *to_avoid}
    candidates = [quote for quote in quote_array if not excluded.intersection(quote_tags(quote))]
    return random.choice(candidates) if candidates else None

@bp.route("/get_quote", methods=["GET"])
@bp.route("/get_quote/<tag>", methods=["GET"])
def quote_giver(tag: str=None):
    """/get_quote[/<tag>][?tag=a&tag=b][&avoid=c&avoid=d]: every tag required, any avoided tag excluded."""
    tags = ([tag] if tag else []) + request.args.getlist("tag", type=str)
    to_avoid = request.args.getlist("avoid", type=str)
    _json = pick_quote(tags=tags, to_avoid=to_avoid)
    if _json is None:
        return "Wrong tag", 404
    response = jsonify(_json)
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response