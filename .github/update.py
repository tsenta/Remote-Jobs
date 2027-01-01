"""Fetches this list's pages from Tsenta and writes the ones that changed. Run by .github/workflows/update.yml.

Only README.md and the Markdown pages in the folder "jobs" are ever written, and only pages that carry our mark are ever
removed.
"""
import gzip
import http.client
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request
import zlib

ADDRESS = "https://api.tsenta.com/api/v1/public/job-lists/remote-jobs"
PAGE = re.compile(r"README\.md|jobs/[a-z0-9-]{1,60}\.md")
MARK = "<!-- Written by Tsenta."
TRIES = 4


def fetch():
    """The pages by path, or None when there is nothing to publish right now."""
    headers = {"User-Agent": "tsenta-remote-jobs", "Accept": "application/json", "Accept-Encoding": "gzip"}
    request = urllib.request.Request(ADDRESS, headers=headers)
    problem = None
    for attempt in range(TRIES):
        if attempt:
            time.sleep(15 * attempt)
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                body = answer.read()
                if answer.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return json.loads(body)["files"]
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            problem = error
        except (OSError, EOFError, ValueError, KeyError, TypeError, http.client.HTTPException, zlib.error) as error:
            problem = error
    if isinstance(problem, urllib.error.HTTPError) and problem.code == 503:
        return None
    sys.exit(f"Tsenta did not answer: {problem!r}")


def main():
    pages = fetch()
    if pages is None:
        print("Nothing to publish right now.")
        return
    odd = [name for name, text in pages.items() if not (PAGE.fullmatch(name) and isinstance(text, str) and text.startswith(MARK))]
    if odd or "README.md" not in pages:
        sys.exit(f"Refused pages we do not expect: {odd or 'no README.md'}")
    written = {name: text.encode("utf-8", "replace") for name, text in pages.items()}

    here = pathlib.Path(".")
    ours = [path for path in [*here.glob("*.md"), *here.glob("jobs/*.md")] if path.is_file() and path.read_bytes().startswith(MARK.encode())]
    before = sum(path.stat().st_size for path in ours)
    after = sum(len(body) for body in written.values())
    if after * 2 < before and os.environ.get("ALLOW_SHORTER") != "true":
        sys.exit(f"Refused a list of {after} bytes, less than half of the {before} here now.")

    for path in ours:
        if path.as_posix() not in written:
            path.unlink()
    pathlib.Path("jobs").mkdir(exist_ok=True)
    for name, body in written.items():
        pathlib.Path(name).write_bytes(body)


main()
