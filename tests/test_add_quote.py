import json
import pytest
from flask_app.app import create_app
from flask_app import quote_store
from flask_app.routes_api import pick_quote
from flask_app.routes_admin import smart_quotes, known_tags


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
        tags = known_tags()
    assert tags[0] == "mass_effect"
    assert "" not in tags
    response = client.get('/quotes/add')
    assert b'data-tag="lyric"' in response.data
    assert b'value="basic"' in response.data  # datalist option


def test_date_quote(client, inbox):
    response = client.post('/quotes/add', data={
        'quote': ['Merry'], 'author': [''], 'tag': 'date', 'date': '* 25/12/*',
    })
    assert response.status_code == 303
    assert json.loads(inbox.read_text())[0]["date"] == "* 25/12/*"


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
        seen = {pick_quote(to_avoid=["basic", "political", "mass_effect", "lyric", "meme", "movie"])["tag"]
                for _ in range(300)}
    assert "brand_new_tag" in seen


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
