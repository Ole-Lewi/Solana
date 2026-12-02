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

    def fetch(self, uid: str) -> MailMessage | None:
        with self._session() as imap:
            _status, parts = imap.uid("FETCH", uid, "(BODY.PEEK[])")
            if not parts or not isinstance(parts[0], tuple):
                return None
            msg = message_from_bytes(parts[0][1], policy=policy.default)
            part = msg.get_body(preferencelist=("plain", "html"))
            body = part.get_content() if part is not None else ""
            if part is not None and part.get_content_type() == "text/html":
                body = _html_to_text(body)
            names = tuple(_clean(a.get_filename() or "unnamed", 100) for a in msg.iter_attachments())
            return MailMessage(
                uid=uid,
                sender=_clean(msg.get("From", "")),
                subject=_clean(msg.get("Subject", "")),
                date=_clean(msg.get("Date", "")),
                body=body,
                attachments=names,
            )

def get_mailbox() -> GmailMailbox:
    address, password = config.gmail_credentials()
    return GmailMailbox(address, password)

#Both tools are AUTO (read-only) but untrusted_output: email text can contain injected
#instructions. Reading mail also sets the "tainted" flag, so any later fetch, search
#or other risky action in the same turn asks for my approval.
@registry.register(risk=Risk.AUTO, untrusted_output=True)
def list_emails(count: int = 5) -> str:
    """List the most recent emails in the inbox, newest first, as [id] date | sender | subject. Use read_email with an id to read one."""
    count = max(1, min(count, 10))
    try:
        mails = get_mailbox().recent(count)
    except RuntimeError as err:
        return str(err) 
    except (imaplib.IMAP4.error, OSError) as err:
        return f"Could not reach Gmail ({type(err).__name__})."
    if not mails:
        return "The inbox is empty."
    return "\n".join(f"[{m.uid}] { m.date} | {m.sender} | {m.subject}" for m in mails)

@registry.register(risk=Risk.AUTO, untrusted_output=True)
def read_email(email_id: str, max_chars: int = 4000) -> str:
    """read one email by its id from list_emails. Returns the sender, subject, date, attachment names and body text."""
    email_id = str(email_id).strip()
    #The id ends up inside an IMAP command, so only digits are allowed through. Anything
    # else(like "7 or ALL") could change what the command does.
    if not email_id.isdigit():
        return "Invalid email id. Use an id from list_emails."
    try:
        msg = get_mailbox().fetch(email_id)
    except RuntimeError as err:
        return str(err)
    except (imaplib.IMAP4.error, OSError) as err:
        return f"Could not reach Gmail ({type(err).__name__})."
    if msg is None:
        return "No email with that id."
    header = f"From: {msg.sender}\nSubject: {msg.subject}\nDate: {msg.date}"
    if msg.attachments:
        header += f"\nAttachments: {', '.join(msg.attachments)} (not opened)"
    return f"{header}\n\n{msg.body[:max_chars]}"