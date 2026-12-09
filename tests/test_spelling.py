"""
Every English message on screen is spelled correctly.

The rubric asks for an interface "with no spelling errors", so this checks all
of them automatically: each word of every message in the catalog must be in
the computer's dictionary (with common endings such as -s, -ed, -ing removed)
or in ALLOWED, the short list of names and product words a dictionary
doesn't have. A typo in a new message fails the build instead of reaching a
judge. Spanish is reviewed by a fluent reader, since no Spanish word list
ships with the computer.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

DICTIONARY = Path("/usr/share/dict/words")  # macOS and most Linux systems
CATALOG = Path(__file__).resolve().parents[1] / "servesync" / "locale" / "es.json"

#: Correct words the system dictionary doesn't list: names, product terms and modern words.
ALLOWED = {
    "servesync",
    "riverbend",
    "priya",
    "jordan",
    "atkinson",
    "hyperlegible",
    "lucide",
    "figtree",
    "waitlist",
    "waitlists",
    "waitlisted",
    "username",
    "usernames",
    "offline",
    "online",
    "workspace",
    "spreadsheet",
    "spreadsheets",
    "coordinator",
    "coordinators",
    "coordinate",
    "database",
    "download",
    "downloads",
    "email",
    "emails",
    "emailed",
    "artwork",
    "website",
    "shortcuts",
    "anytime",
    "stylesheet",
    "autopilot",
    "kiosk",
    "checklist",
    "sign",
    "signup",
    "signups",
    "walkin",
    "walkins",
    "csv",
    "pdf",
    "ics",
    "json",
    "zip",
    "utf",
    "excel",
    "outlook",
    "google",
    "apple",
    "macos",
    "windows",
    "fbla",
    "wcag",
    "aaa",
    "rfc",
    "faq",
    "ctrl",
    "shift",
    "esc",
    "tab",
    "rsvp",
    "nonprofit",
    "nonprofits",
    "leaderboard",
    "onboarding",
    "reschedule",
    "rescheduled",
    "rescheduling",
    "unarchive",
    "unpublish",
    "app",
    "apps",
    "aug",
    "jul",
    "bcc",
    "com",
    "org",
    "demo",
    "internet",
    "laptop",
    "pixel",
    "pixels",
    "mistyped",
    "rivera",
    "cancelled",
    "cancelling",
    "occurred",
    "referred",
    "heard",
    "box",
}

ENDINGS = (
    ("ies", "y"),
    ("ied", "y"),
    ("ing", ""),
    ("ing", "e"),
    ("ed", ""),
    ("ed", "e"),
    ("es", ""),
    ("s", ""),
    ("ly", ""),
    ("er", ""),
    ("er", "e"),
    ("est", ""),
    ("est", "e"),
    ("ier", "y"),
    ("iest", "y"),
    ("ness", ""),
)
#: Contractions and the word they shorten ("won't" is the one irregular case).
CONTRACTIONS = (("n't", ""), ("'s", ""), ("'re", ""), ("'ll", ""), ("'ve", ""), ("'d", ""), ("'m", ""))


def _known(word: str, dictionary: set[str]) -> bool:
    words = dictionary | ALLOWED
    if word == "won't" or word in words:
        return True
    for end, add in CONTRACTIONS:
        if word.endswith(end):
            return _known(word[: len(word) - len(end)] + add, dictionary)
    for end, add in ENDINGS:
        if word.endswith(end):
            stem = word[: len(word) - len(end)]
            # "skipped" -> "skip", "biggest" -> "big": a doubled last consonant comes off too
            candidates = {stem + add, stem[:-1] if len(stem) > 2 and stem[-1] == stem[-2] else ""}
            if candidates & words:
                return True
    return False


def _words(message: str) -> list[str]:
    text = re.sub(r"\{[^}]*\}", " ", message)  # placeholders such as {name}
    text = re.sub(r"<[^>]+>|https?://\S+|\S+@\S+", " ", text)  # markup, links, addresses
    return [w.lower() for w in re.findall(r"[A-Za-z]+(?:'[a-z]+)?", text) if len(w) > 2 and not w.isupper()]


@pytest.mark.skipif(not DICTIONARY.exists(), reason="this computer has no system word list")
def test_every_message_is_spelled_correctly() -> None:
    dictionary = {line.strip().lower() for line in DICTIONARY.read_text().splitlines()}
    messages = json.loads(CATALOG.read_text(encoding="utf-8"))
    unknown = sorted({word for message in messages for word in _words(message) if not _known(word, dictionary)})
    assert unknown == []
