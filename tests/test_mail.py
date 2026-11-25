"""Emails are written for the person's own mail app, with volunteers in Bcc."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from servesync.ui.mail import invitation_message, mailto_link, thank_you_message, unique_addresses


def test_addresses_are_deduplicated_and_blanks_dropped() -> None:
    assert unique_addresses(["a@x.org", " ", "A@X.org", "b@x.org"]) == ["a@x.org", "b@x.org"]


def test_volunteers_go_in_bcc_and_text_is_encoded() -> None:
    link = mailto_link(["ana@example.org", "ben+help@example.org"], "Shift & thanks", "Line one\nLine two")
    parts = urlsplit(link)
    assert parts.scheme == "mailto" and parts.path == ""  # nobody on the To line
    query = parse_qs(parts.query)
    assert query["bcc"] == ["ana@example.org,ben+help@example.org"]
    assert query["subject"] == ["Shift & thanks"]
    assert query["body"] == ["Line one\nLine two"]


def test_messages_name_the_program_and_organization() -> None:
    subject, body = thank_you_message(organization="Riverbend", program="Food Pantry", when="Sat, Nov 7")
    assert "Food Pantry" in subject and "Riverbend" in body and "Sat, Nov 7" in body
    subject, body = invitation_message(organization="Riverbend", program="Park Cleanup", when="Sun", location="Dock")
    assert "Park Cleanup" in subject and "Dock" in body
