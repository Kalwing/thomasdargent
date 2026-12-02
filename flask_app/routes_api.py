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

def pick_quote(date: datetime.date=None, tag: str=None, to_avoid: list[str]=[], date_freq: float=0.25) -> dict:
    if tag is not None:
        if tag in to_avoid:
            return None
        # Decide if we have a tag or if we check on date related quote before reading a file for nothing
        test_date = tag == "date"  and random.random() < date_freq
        if test_date or tag != "date":
            try:  # Try if the tag is correct
                path = Path(current_app.static_folder)/'data/quotes_sorted.json'
                with open(path, 'r') as file:
                    quotes = json.loads(file.read())
                for quote in load_inbox():
                    for quote_tag in quote_tags(quote):
                        quotes.setdefault(quote_tag, []).append(quote)

                # Quotes with several tags keep them in the sorted file: skip those with an avoided tag
                candidates = [quote for quote in quotes[tag] if not set(to_avoid).intersection(quote_tags(quote))]
                if test_date:
                    tested_date = date if date is not None else datetime.date.today()
                    candidates = [quote for quote in candidates if date_match(tested_date, quote["date"])]
                else:
                    # A quote tagged both "date" and `tag` only shows up at its date
                    candidates = [quote for quote in candidates if "date" not in quote]
                if candidates:
                    return {k: v for k, v in random.choice(candidates).items() if k != "tag"}
                # Nothing was selected, return an unsorted quote
            except KeyError as e:  # tag incorrect
                return None
    path = Path(current_app.static_folder)/'data/quotes.json'
    with open(path, 'r') as file:
        quote_array = json.loads(file.read()) + load_inbox()
        r = random.choice(quote_array)
        # dated quote should only appear at the defined date
        excluded = {"date", *to_avoid}
        while excluded.intersection(quote_tags(r)):
            # Do not pop the quote that failed, as pop is O(N),
            # and the list of quote is quite big, the odds are that it would be
            # more costly.
            r = random.choice(quote_array)
        return r

@bp.route("/get_quote", methods=["GET"])
@bp.route("/get_quote/<tag>", methods=["GET"])
def quote_giver(tag: str=None):
    to_avoid = request.args.getlist("avoid", type=str)
    _json = pick_quote(tag=tag, to_avoid=to_avoid)
    if _json is None:
        return "Wrong tag", 404
    response = jsonify(_json)
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response