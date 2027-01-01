"""Fetches this list's pages from Tsenta and writes the ones that changed. Run by .github/workflows/update.yml.

Only README.md and the Markdown pages in the folders named below are ever written, and only pages that carry our mark are
ever removed.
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
FOLDERS = ("regions", "categories", "collections", "jobs")
NAME = "[a-z0-9-]{1,60}"
PAGE = re.compile(rf"README\.md|(?:{'|'.join(FOLDERS)})/(?:{NAME}/){{0,2}}(?:README|{NAME})\.md")
MARK = "<!-- Written by Tsenta."
# A posting's address in a row, and not one of our own links.
POSTING = re.compile(rb"\]\((https?://(?!openjobs\.sh/|github\.com/tsenta/|[a-z.]*tsenta\.com/)[^)\s]+)\)")
TRIES = 4


def fetch():
    """The pages by path and how many jobs are on them, or None when there is nothing to publish right now."""
    headers = {"User-Agent": "tsenta-remote-jobs", "Accept": "application/json", "Accept-Encoding": "gzip"}
    request = urllib.request.Request(ADDRESS, headers=headers)
    problem = None
    for attempt in range(TRIES):
        if attempt:
            time.sleep(15 * attempt)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                answer = json.loads(body)
                return answer["files"], answer.get("counts") or {}
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            problem = error
        except (OSError, EOFError, ValueError, KeyError, TypeError, http.client.HTTPException, zlib.error) as error:
            problem = error
    if isinstance(problem, urllib.error.HTTPError) and problem.code == 503:
        return None
    sys.exit(f"Tsenta did not answer: {problem!r}")


def say(counts):
    """What the commit says, for the workflow's next step."""
    jobs, new = counts.get("jobs"), counts.get("newToday")
    message = f"{jobs:,} open jobs, {new:,} new today" if type(jobs) is int and type(new) is int else "Update jobs"
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as output:
        output.write(f"message={message}\n")


def postings(pages):
    """How many different jobs these pages link, however they are laid out."""
    return len({address for page in pages for address in POSTING.findall(page)})


def main():
    found = fetch()
    if found is None:
        print("Nothing to publish right now.")
        return
    pages, counts = found
    odd = [name for name, text in pages.items() if not (PAGE.fullmatch(name) and isinstance(text, str) and text.startswith(MARK))]
    if odd or "README.md" not in pages:
        sys.exit(f"Refused pages we do not expect: {odd or 'no README.md'}")
    written = {name: text.encode("utf-8", "replace") for name, text in pages.items()}

    here = pathlib.Path(".")
    inside = [path for folder in FOLDERS for path in here.glob(f"{folder}/**/*.md")]
    ours = [path for path in [*here.glob("*.md"), *inside] if path.is_file() and path.read_bytes().startswith(MARK.encode())]
    before = postings(path.read_bytes() for path in ours)
    after = postings(written.values())
    if after * 2 < before and os.environ.get("ALLOW_SHORTER") != "true":
        sys.exit(f"Refused a list of {after} jobs, less than half of the {before} here now.")

    for path in ours:
        if path.as_posix() not in written:
            path.unlink()
    for name, body in written.items():
        path = pathlib.Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    say(counts)


main()
