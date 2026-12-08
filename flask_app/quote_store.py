"""
Quote inbox: quotes added remotely through the /quotes/add page.

The inbox lives outside dist/ so deploys don't wipe it. Flask reads it on top
of quotes.json. `npm run pullQuotes` merges it into public/data/quotes.json,
and the deploy script prunes the entries that made it into the deployed file.

Stdlib only, so the CLI runs on the server without the venv:
    python3 -m flask_app.quote_store merge <inbox.json> <quotes.json>
    python3 -m flask_app.quote_store prune <inbox.json> <quotes.json>
"""
import json
import os
import sys
import tempfile
from pathlib import Path

# Not resolve(): on the server flask_app/ is a symlink into releases/<name>/, and the inbox
# must stay next to the symlink, shared by all releases (scripts/receive-release.sh).
DEFAULT_INBOX = Path(os.path.abspath(__file__)).parent.parent / "quotes_inbox.json"


def inbox_path() -> Path:
    return Path(os.environ.get("QUOTES_INBOX", DEFAULT_INBOX))


def read_json_list(path: Path) -> list[dict]:
    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return []


def write_json_list(path: Path, quotes: list[dict], indent="\t"):
    """Atomic write: a crash mid-write never leaves a half-written file."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        os.chmod(tmp, 0o664)  # mkstemp gives 0600: keep it readable by the web server user
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(quotes, file, indent=indent, ensure_ascii=False)
            file.write("\n")
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def quote_tags(quote: dict) -> list[str]:
    """A quote's "tag" is either one tag (string) or several (list of strings)."""
    tag = quote.get("tag")
    if isinstance(tag, list):
        return [t for t in tag if t]
    return [tag] if tag else []


def load_inbox() -> list[dict]:
    return read_json_list(inbox_path())


def add_to_inbox(quote: dict):
    path = inbox_path()
    write_json_list(path, read_json_list(path) + [quote])


def quote_key(quote: dict) -> str:
    return json.dumps(quote, sort_keys=True, ensure_ascii=False)


def merge(inbox_file: Path, quotes_file: Path) -> int:
    """Append inbox quotes missing from quotes_file. Returns how many were added."""
    quotes = read_json_list(quotes_file)
    known = {quote_key(q) for q in quotes}
    new = [q for q in read_json_list(inbox_file) if quote_key(q) not in known]
    if new:
        _append_to_json_array(Path(quotes_file), new)
    return len(new)


def _append_to_json_array(path: Path, items: list[dict]):
    """Append items as text, so hand formatting of existing entries is kept (small git diffs)."""
    text = path.read_text(encoding="utf-8").rstrip()
    assert text.endswith("]"), f"{path} is not a JSON array"
    body = text[:-1].rstrip()
    dumped = [json.dumps(q, indent="\t", ensure_ascii=False).replace("\n", "\n\t") for q in items]
    separator = "," if body != "[" else ""
    new_text = body + separator + "\n\t" + ",\n\t".join(dumped) + "\n]\n"
    json.loads(new_text)  # never write a broken file
    path.write_text(new_text, encoding="utf-8")


def prune(inbox_file: Path, quotes_file: Path) -> int:
    """Drop inbox quotes already present in quotes_file. Returns how many were dropped."""
    inbox = read_json_list(inbox_file)
    if not inbox:
        return 0
    known = {quote_key(q) for q in read_json_list(quotes_file)}
    kept = [q for q in inbox if quote_key(q) not in known]
    if len(kept) != len(inbox):
        write_json_list(inbox_file, kept)
    return len(inbox) - len(kept)


if __name__ == "__main__":  # pragma: no cover
    if len(sys.argv) != 4 or sys.argv[1] not in ("merge", "prune"):
        print(__doc__)
        sys.exit(2)
    command, inbox_file, quotes_file = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if command == "merge":
        print(f"{merge(inbox_file, quotes_file)} quote(s) merged into {quotes_file}")
    else:
        print(f"{prune(inbox_file, quotes_file)} quote(s) pruned from {inbox_file}")
