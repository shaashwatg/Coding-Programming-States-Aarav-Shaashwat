"""
Email through the computer's own mail app.

ServeSync works offline and never sends mail itself. Instead it writes the
message (recipients, subject, and a friendly body in the current language)
and opens it in the person's mail app (Outlook, Apple Mail, Gmail in the
browser, ...) as a ``mailto:`` link, so they can read and change it before
pressing Send. Volunteers are always put in **Bcc**, so nobody sees anyone
else's address. If no mail app is set up, the addresses and message are
copied to the clipboard instead.
"""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import quote

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

from servesync.core.i18n import tr

#: Mail apps accept links up to roughly this long; longer ones are cut off by some.
MAX_LINK = 1900


def unique_addresses(addresses: Iterable[str]) -> list[str]:
    """Addresses in their first order, without blanks or repeats (ignoring case)."""
    seen: set[str] = set()
    result: list[str] = []
    for address in addresses:
        clean = address.strip()
        if clean and clean.casefold() not in seen:
            seen.add(clean.casefold())
            result.append(clean)
    return result


def mailto_link(bcc: Iterable[str], subject: str, body: str) -> str:
    """A mailto: link with everyone in Bcc (the To line is left for the sender)."""
    recipients = ",".join(quote(address, safe="@.-_") for address in unique_addresses(bcc))
    return f"mailto:?bcc={recipients}&subject={quote(subject)}&body={quote(body)}"


def compose(bcc: Iterable[str], subject: str, body: str) -> str:
    """
    Open the message in the mail app. Returns a sentence saying what happened, for a toast.
    Long recipient lists (or no mail app) fall back to the clipboard.
    """
    addresses = unique_addresses(bcc)
    if not addresses:
        return tr("Nobody here has an email address to write to.")
    link = mailto_link(addresses, subject, body)
    if len(link) <= MAX_LINK and QDesktopServices.openUrl(QUrl(link, QUrl.ParsingMode.StrictMode)):
        return tr("Opened a new email in your mail app. Volunteers are in Bcc, so they can't see each other.")
    clipboard = QGuiApplication.clipboard()
    if clipboard is not None:
        clipboard.setText(f"{', '.join(addresses)}\n\n{subject}\n\n{body}")
    return tr(
        "Copied {count} addresses and the message. Paste them into a new email, with the addresses in Bcc.",
        count=len(addresses),
    )


def thank_you_message(*, organization: str, program: str, when: str) -> tuple[str, str]:
    """Subject and body of a thank-you email after a shift, in the current language."""
    subject = tr("Thank you for volunteering at {program}", program=program)
    body = tr(
        "Hello,\n\nThank you for volunteering at {program} on {when}. Your time makes a real "
        "difference, and we couldn't do this work without you.\n\nWe hope to see you again soon. "
        "You can find your next shift in ServeSync any time.\n\nWith gratitude,\n{organization}",
        program=program,
        when=when,
        organization=organization,
    )
    return subject, body


def invitation_message(*, organization: str, program: str, when: str, location: str) -> tuple[str, str]:
    """Subject and body of an email inviting someone to a shift."""
    subject = tr("Can you help at {program}?", program=program)
    body = tr(
        "Hello,\n\nWe still need volunteers for {program} on {when} at {location}, and we thought of "
        "you because it fits your skills and availability.\n\nIf you can come, sign up in ServeSync "
        "(Find a shift) or reply to this email and we'll add you.\n\nThank you,\n{organization}",
        program=program,
        when=when,
        location=location,
        organization=organization,
    )
    return subject, body


def roster_message(*, organization: str, program: str, when: str, location: str) -> tuple[str, str]:
    """Subject and body of an email to everyone on a shift's roster."""
    subject = tr("About {program} on {when}", program=program, when=when)
    body = tr(
        "Hello,\n\nThis is a note for everyone signed up for {program} on {when} at {location}.\n\n\n\n"
        "Thank you,\n{organization}",
        program=program,
        when=when,
        location=location,
        organization=organization,
    )
    return subject, body
