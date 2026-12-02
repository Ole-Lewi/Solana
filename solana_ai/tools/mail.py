import imaplib
import re
from contextlib import contextmanager
from dataclasses import dataclass
from email import message_from_bytes, policy
from typing import Iterator

from solana_ai import config
from solana_ai.registry import Risk, registry

@dataclass(frozen=True)
class MailSummary:
    uid: str
    sender: str
    subject: str
    date: str

@dataclass(frozen=True)
class MailMessage(MailSummary):
    body: str = ""
    attachments: tuple[str, ...] = ()

def _clean(text: object, limit: int = 200) -> str:
    #Headers are written by strangers. Collapsing whitespace puts each value on one
    #line, so a subject containing newlines cannot fake  extra entries in our listing.
    return " ".join(str(text).split())[:limit]

def _html_to_text(html: str) -> str:
    #Crude on purpose: drop scripts/styles, then all tags. Good enough for summaries.
    html = re.sub(r"(?is)<(script | style).*?>.*?</\1>", " ", html)
    return " ".join(re.sub(r"(?s)<[^>]+>", " ", html).split())

class GmailMailbox:
    """A thin wrapper around IMAP. Tools talk to this class, so tests can swap in a fake."""

    HOST = "imap.gmail.com"
    def __init__(self, address: str, password: str):
        self._address = address
        self._password = password

    @contextmanager
    def _session(self) -> Iterator[imaplib.IMAP4_SSL]:
        with imaplib.IMAP4_SSL(self.HOST) as imap:
            imap.login(self._address, self._password)
            #readonly=True: the server itself refuses any change to the mailbox.
            imap.select("INBOX", readonly=True)
            yield imap
    def recent(self, count: int) -> list[MailSummary]:
        with self._session() as imap:
            #UIDs, not sequence numbers: UIDs stay all the same when mail is deleted, so an id
            #the model got from list_emails still points at the same email in read_email.
            _status, data = imap.uid("SEARCH", None, "ALL")
            uids = data[0].split()[-count:]
            results = []
            for uid in reversed(uids):
                _status, parts = imap.uid("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                if not parts or not isinstance(parts[0], tuple):
                    continue
                msg = message_from_bytes(parts[0][1], policy=policy.default)
                results.append(
                    MailSummary(
                        uid=uid.decode(),
                        sender=_clean(msg.get("From", "")),
                        subject=_clean(msg.get("Subject", "")),
                        date=_clean(msg.get("Date", "")),
                    )
                )
            return results