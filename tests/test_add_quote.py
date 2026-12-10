import json
import datetime
import re
import shutil
import subprocess
from pathlib import Path
import jinja2
import pytest
from flask_app.app import create_app
from flask_app import quote_store
from flask_app.routes_api import pick_quote
from flask_app.routes_admin import smart_quotes, all_quotes, tag_counts


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    path = tmp_path / "quotes_inbox.json"
    monkeypatch.setenv("QUOTES_INBOX", str(path))
    return path


@pytest.fixture
def client(inbox):
    app = create_app('dev')
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client


def test_page_renders(client):
    response = client.get('/quotes/add')
    assert response.status_code == 200
    assert b'<form' in response.data
    assert b'mass_effect' in response.data  # tag suggestions


def test_add_quote(client, inbox):
    response = client.post('/quotes/add', data={
        'quote': ['Line one\r\nline two'], 'author': [' Someone '], 'tag': 'Basic', 'date': '',
    })
    assert response.status_code == 303
    saved = json.loads(inbox.read_text())
    assert saved == [{"lines": [{"author": "Someone", "quote": "Line one\\nline two"}], "tag": "basic"}]

    response = client.get(response.headers['Location'])
    assert b'Quote added' in response.data
    assert b'Line one' in response.data


def test_add_dialogue_skips_empty_lines(client, inbox):
    client.post('/quotes/add', data={
        'quote': ['Hi', 'Hello', '  '], 'author': ['A', 'B', 'C'], 'tag': 'movie',
    })
    assert [l["author"] for l in json.loads(inbox.read_text())[0]["lines"]] == ["A", "B"]


@pytest.mark.parametrize("data", [
    {'quote': [' '], 'author': [''], 'tag': 'basic'},
    {'quote': ['x'], 'author': [''], 'tag': 'bad tag!'},
    {'quote': ['x'], 'author': [''], 'tag': 'date', 'date': '25/12'},
    {'quote': ['x'], 'author': [''], 'tag': 'basic', 'date': '* 25/12/*'},
])
def test_invalid_quote(client, inbox, data):
    response = client.post('/quotes/add', data=data)
    assert response.status_code == 400
    assert b'role="alert"' in response.data
    assert not inbox.exists()


@pytest.mark.parametrize("raw, expected", [
    ('"Hello," she said.', '“Hello,” she said.'),
    ("It's John's 'thing'.", "It’s John’s ‘thing’."),
    ("Back in the '90s", "Back in the ’90s"),
    ('He said: "it\'s (\'fine\')"', 'He said: “it’s (‘fine’)”'),
    ('Line one\n"Line two"', 'Line one\n“Line two”'),
    ('<a href="https://x.y">"link"</a> \'ok\'', '<a href="https://x.y">“link”</a> ‘ok’'),
    ('3 < 4 "ok"', '3 < 4 “ok”'),
    ("already “curly” it’s", "already “curly” it’s"),
])
def test_smart_quotes(raw, expected):
    assert smart_quotes(raw) == expected


def test_saved_quote_is_typeset(client, inbox):
    client.post('/quotes/add', data={
        'quote': ['"Don\'t panic"\r\n\'ok\''], 'author': ["D'Artagnan"], 'tag': 'basic',
    })
    line = json.loads(inbox.read_text())[0]["lines"][0]
    assert line == {"author": "D’Artagnan", "quote": "“Don’t panic”\\n‘ok’"}


def test_tags_suggested_most_used_first(client):
    with client.application.app_context():
        tags = [tag for tag, _ in tag_counts(all_quotes())]
    assert tags[0] == "mass_effect"
    assert "" not in tags
    response = client.get('/quotes/add')
    assert re.search(rb'name="tag"\s+value="lyric"', response.data)  # checkbox


def test_add_quote_with_several_tags(client, inbox):
    response = client.post('/quotes/add', data={
        'quote': ['x'], 'author': [''], 'tag': ['movie', 'meme'], 'new_tags': 'Brand_New, meme  other',
    })
    assert response.status_code == 303
    assert json.loads(inbox.read_text())[0]["tag"] == ["movie", "meme", "brand_new", "other"]


@pytest.mark.parametrize("data, error", [
    ({'quote': ['x'], 'author': ['']}, b'at least one tag'),
    ({'quote': ['x'], 'author': [''], 'tag': ['movie'], 'new_tags': 'ok, bad-tag'}, b'bad-tag'),
])
def test_invalid_tags(client, inbox, data, error):
    response = client.post('/quotes/add', data=data)
    assert response.status_code == 400
    assert error in response.data
    assert not inbox.exists()


def test_tags_kept_when_form_redisplayed(client, inbox):
    response = client.post('/quotes/add', data={'quote': [' '], 'author': [''], 'tag': ['movie'], 'new_tags': 'fresh'})
    assert response.status_code == 400
    assert re.search(rb'value="movie"\s+class="sr-only"\s+checked', response.data)
    assert not re.search(rb'value="lyric"\s+class="sr-only"\s+checked', response.data)
    assert b'value="fresh"' in response.data


def test_date_quote(client, inbox):
    response = client.post('/quotes/add', data={
        'quote': ['Merry'], 'author': [''], 'tag': 'date', 'date': '* 25/12/*',
    })
    assert response.status_code == 303
    assert json.loads(inbox.read_text())[0]["date"] == "* 25/12/*"


def test_dated_quote_with_other_tag(client, inbox):
    response = client.post('/quotes/add', data={
        'quote': ['Merry'], 'author': [''], 'tag': ['date', 'movie'], 'date': '* 25/12/*',
    })
    assert response.status_code == 303
    assert json.loads(inbox.read_text())[0]["tag"] == ["date", "movie"]


def test_cross_site_post_refused(client, inbox):
    response = client.post('/quotes/add', headers={'Sec-Fetch-Site': 'cross-site'},
                           data={'quote': ['x'], 'author': [''], 'tag': 'basic'})
    assert response.status_code == 403
    assert not inbox.exists()


def test_inbox_quotes_are_served(client, inbox):
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "inbox only"}], "tag": "brand_new_tag"})
    response = client.get('/get_quote/brand_new_tag')
    assert response.status_code == 200
    assert response.json == {"lines": [{"author": "", "quote": "inbox only"}]}

    with client.application.app_context():
        avoid = ["basic", "political", "mass_effect", "lyric", "meme", "movie"]
        seen = {tag for _ in range(300) for tag in quote_store.quote_tags(pick_quote(to_avoid=avoid))}
    assert "brand_new_tag" in seen


def test_multi_tag_quotes_are_served_under_each_tag(client, inbox):
    quote = {"lines": [{"author": "", "quote": "twice"}], "tag": ["tag_one", "tag_two"]}
    quote_store.add_to_inbox(quote)
    for tag in quote["tag"]:
        assert client.get(f'/get_quote/{tag}').json == {"lines": quote["lines"]}
    response = client.get('/quotes/add')
    assert b'tag_one, tag_two' in response.data  # pending list
    assert b'value="tag_two"' in response.data  # known tags


def test_avoided_tag_skipped_within_a_tag(client, inbox):
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "hidden"}], "tag": ["only_here", "political"]})
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "shown"}], "tag": "only_here"})
    with client.application.app_context():
        picked = {pick_quote(tags="only_here", to_avoid=["political"])["lines"][0]["quote"] for _ in range(50)}
    assert picked == {"shown"}
    assert client.get('/get_quote/only_here?avoid=political').json == {"lines": [{"author": "", "quote": "shown"}]}


def test_several_tags_are_all_required(client, inbox):
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "both"}], "tag": ["tag_and_a", "tag_and_b"]})
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "a only"}], "tag": "tag_and_a"})
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "b and c"}], "tag": ["tag_and_b", "tag_and_c"]})
    both = {"lines": [{"author": "", "quote": "both"}]}
    for _ in range(20):
        assert client.get('/get_quote?tag=tag_and_a&tag=tag_and_b').json == both
        assert client.get('/get_quote/tag_and_b?tag=tag_and_a').json == both
    assert client.get('/get_quote?tag=tag_and_a&tag=unknown_tag').status_code == 404
    assert client.get('/get_quote?tag=tag_and_a&tag=tag_and_b&avoid=tag_and_a').status_code == 404


def test_any_avoided_tag_excludes(client, inbox):
    for quote, tags in [("x", ["tag_or", "tag_or_x"]), ("y", ["tag_or", "tag_or_y"]), ("z", "tag_or")]:
        quote_store.add_to_inbox({"lines": [{"author": "", "quote": quote}], "tag": tags})
    for _ in range(20):
        response = client.get('/get_quote/tag_or?avoid=tag_or_x&avoid=tag_or_y')
        assert response.json == {"lines": [{"author": "", "quote": "z"}]}


def test_no_matching_quote_is_404(client, inbox):
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "a"}], "tag": "tag_none_a"})
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "b"}], "tag": "tag_none_b"})
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "ab"}], "tag": ["tag_none_a", "nsfw"]})
    assert client.get('/get_quote?tag=tag_none_a&tag=tag_none_b').status_code == 404  # no quote has both
    assert client.get('/get_quote/tag_none_b?avoid=tag_none_b').status_code == 404
    assert client.get('/get_quote/tag_none_a?tag=nsfw&avoid=nsfw').status_code == 404
    assert client.get('/get_quote/tag_none_b?tag=date').status_code == 200  # date is only a flag
    with client.application.app_context():
        everything = list({t for q in quote_store.load_inbox() + json.loads(
            (Path(client.application.static_folder) / 'data/quotes.json').read_text()) for t in quote_store.quote_tags(q)})
        assert pick_quote(to_avoid=everything) is None


def test_date_with_other_tag(client, inbox):
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "xmas"}], "tag": ["date", "tag_dated"], "date": "* 25/12/*"})
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "plain"}], "tag": "tag_dated"})
    with client.application.app_context():
        pick = lambda day: pick_quote(date=datetime.date(2024, 12, day), tags=["date", "tag_dated"], date_freq=1)["lines"][0]["quote"]
        assert pick(25) == "xmas"
        assert pick(24) == "plain"  # no dated quote that day: falls back on the other tag
        assert pick_quote(date=datetime.date(2024, 12, 24), tags="date", date_freq=1) is not None


def test_dated_quote_hidden_from_its_other_tags(client, inbox):
    dated = {"lines": [{"author": "", "quote": "dated"}], "tag": ["date", "only_dated"], "date": "* 31/02/*"}
    quote_store.add_to_inbox(dated)
    with client.application.app_context():
        assert all(pick_quote(tags="only_dated") is None for _ in range(50))  # its only quote is dated
        avoid = ["basic", "political", "mass_effect", "lyric", "meme", "movie"]
        assert all(pick_quote(to_avoid=avoid)["lines"][0]["quote"] != "dated" for _ in range(300))


def test_sort_script_files_quote_under_each_tag(tmp_path):
    from public.data.script_sort_quote import sort_quotes
    src, out = tmp_path / "q.json", tmp_path / "s.json"
    src.write_text(json.dumps([
        {"lines": [1], "tag": "a"},
        {"lines": [2], "tag": ["a", "b"], "date": "* */*/*"},
    ]))
    sort_quotes(src, out)
    assert json.loads(out.read_text()) == {
        "a": [{"lines": [1]}, {"lines": [2], "date": "* */*/*", "tag": ["a", "b"]}],
        "b": [{"lines": [2], "date": "* */*/*", "tag": ["a", "b"]}],
    }


def test_merge_and_prune(tmp_path):
    quotes = tmp_path / "quotes.json"
    quotes.write_text('[\n\t{ "lines": [{ "author": "", "quote": "old" }], "tag": "basic" }\n]\n')
    inbox = tmp_path / "inbox.json"
    old = {"lines": [{"author": "", "quote": "old"}], "tag": "basic"}
    new = {"lines": [{"author": "é", "quote": "new"}], "tag": "basic"}
    quote_store.write_json_list(inbox, [old, new])

    assert quote_store.merge(inbox, quotes) == 1
    text = quotes.read_text()
    assert text.startswith('[\n\t{ "lines": [{ "author": "", "quote": "old" }]')  # untouched formatting
    assert '"é"' in text
    assert json.loads(text) == [old, new]
    assert quote_store.merge(inbox, quotes) == 0  # idempotent

    assert quote_store.prune(inbox, quotes) == 2
    assert json.loads(inbox.read_text()) == []
    assert quote_store.prune(tmp_path / "missing.json", quotes) == 0


def test_browse_lists_all_quotes_newest_first(client, inbox):
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "fresh\\none"}], "tag": ["nsfw", "brand_new"]})
    with client.application.app_context():
        quotes = all_quotes()
    assert quotes[0] == {"lines": [{"author": "", "quote": "fresh\\none"}],
                         "tags": ["nsfw", "brand_new"], "date": None, "pending": True}
    assert not quotes[1]["pending"]

    html = client.get('/quotes/add?view=list').data.decode()
    assert f'Browse ({len(quotes)})' in html
    assert html.count('<li data-tags=') == len(quotes)
    assert 'data-tags="nsfw brand_new"' in html
    assert 'not yet in git' in html
    assert 'fresh<br/> one' in html
    assert '<textarea' not in html


def test_browse_lists_pulled_inbox_quote_once(client, inbox):
    with open("public/data/quotes.json", encoding="utf-8") as file:
        existing = json.load(file)
    quote_store.add_to_inbox(existing[0])
    with client.application.app_context():
        quotes = all_quotes()
    assert len(quotes) == len(existing)
    assert not any(q["pending"] for q in quotes)


def test_browse_hides_empty_author(client, inbox):
    quote_store.add_to_inbox({"lines": [{"author": "", "quote": "anonymous"}], "tag": "basic"})
    html = client.get('/quotes/add?view=list').data.decode()
    card = html.split('<li data-tags=')[1].split('</li>')[0]
    assert 'anonymous' in card and '\u2014' not in card


def test_add_tab_links_to_browse_without_listing(client):
    html = client.get('/quotes/add').data.decode()
    assert 'href="?view=list"' in html
    assert '<li data-tags=' not in html


@pytest.mark.skipif(not (shutil.which("npx") and Path("node_modules/.bin/parcel").exists()), reason="needs parcel")
def test_built_templates_work(client, tmp_path):
    """Parcel's HTML minifier can mangle Jinja tags written between attributes."""
    subprocess.run(["npx", "parcel", "build", "--target", "backend", "--no-source-maps",
                    "--dist-dir", str(tmp_path / "dist"), "--cache-dir", str(tmp_path / "cache")],
                   check=True, capture_output=True)
    templates = list((tmp_path / "dist").rglob("*.html"))
    assert templates
    for template in templates:
        jinja2.Environment().parse(template.read_text(encoding="utf-8"))

    client.application.jinja_loader = jinja2.FileSystemLoader(tmp_path / "dist/backend")
    html = client.get('/quotes/add?view=list').data.decode()
    assert 'data-tags=' in html and 'id=search' in html  # minifier drops attribute quotes


def test_wisdom_hides_nsfw_not_political(client, tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/quotes.json").write_text(json.dumps([
        {"lines": [{"author": "", "quote": "hidden"}], "tag": "nsfw"},
        {"lines": [{"author": "", "quote": "shown"}], "tag": "political"},
    ]))
    client.application.static_folder = str(tmp_path)
    page = client.get('/wisdom').data.decode()
    button_url = re.search(r'hx-get="([^"]+)"', page).group(1)
    for _ in range(30):
        assert 'hidden</' not in client.get('/wisdom').data.decode().replace('<br />', '')
        assert client.get(button_url).json["lines"][0]["quote"] == "shown"
