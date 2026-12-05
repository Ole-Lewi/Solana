import imaplib
import re
from contextlib import contextmanager
from dataclasses import dataclass
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Iterator

from solana_ai import config
from solana_ai.registry import Risk, registry

@dataclass(frozen=True)
class MailSummary:
    uid: str
    sender: str
    subject: str
    date: str
    unread: bool = False
    bulk: bool = False           #newsletter or mass-mailing list
    authenticated: bool = False  #Gmail's own check says the sender is who they claim to be. Not a guarantee, but better than nothing.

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

_HEADERS = "FROM SUBJECT DATE LIST-UNSUBSCRIBE PRECEDENCE AUTHENTICATION-RESULTS"

def _is_bulk(msg) -> bool:
    return msg.get("List-Unsubscribe") is not None or str(msg.get("Precedence", "")).lower() in {"bulk", "list", "junk"}

def _is_authenticated(msg) -> bool:
    #Trust only the verdict written by Gmail itself, not the sender's own claim. The header looks like:
    #A hostile sender can add a fake Authentication-Results header of their own, so this is a 
    #reasonable filter and not a guarantee. Treat it as one signal among several.
    for header in msg.get_all("Authentication-Results", []):
        text = str(header).strip().lower()
        if text.startswith("mx.google.com;") and "dmarc=pass" in text:
            return True
    return False

def _flags(parts) -> bytes:
    #The server's own metadata lives in the non-literal pieces of the  reply. Never search
    #the email text itself: a hostile header could fake a flag. The flags are in the first non-literal part.
    meta = b" ".join(p[0] if isinstance(p, tuple) else p for p in parts if p)
    found = re.search(rb"FLAGS \(([^)]*)\)", meta)
    return found.group(1) if found else b""

#A PURE PYTHON -> THAT BUILDS THE REPLY
def build_reply(original, body: str, my_address: str) -> EmailMessage:
    """Build a reply message, 'original' only needs the headers of the email being answered."""
    _name, to_addr = parseaddr(str(original.get("From", "")))
    if not to_addr:
        raise ValueError("The original email has no usable sender address.")
    subject = _clean(original.get("Subject", ""))
    if not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"

    draft = EmailMessage()
    #EmailMessage refuses newlines inside header values (it raises ValueError), which
    #blocks header injection. _clean() already removed them from anything we copy.
    draft["From"] = my_address
    #Always From, never reply-To: a forged Reply-To is a classic phishing trick.
    draft["To"] = to_addr
    draft["Subject"] = subject
    message_id = _clean(original.get("Message-ID", ""))
    if message_id:
        #These 2 headers are what makes Gmail show the draft inside the conversation.
        draft["In-Reply-To"] = message_id
        draft["References"] = f"{_clean(original.get('References', ''), 500)} {message_id}".strip()
    draft.set_content(body)
    return draft

class GmailMailbox:
    """A thin wrapper around IMAP. Tools talk to this class, so tests can swap in a fake."""

    HOST = "imap.gmail.com"
    def __init__(self, address: str, password: str):
        self._address = address
        self._password = password

    @contextmanager
    def _session(self) -> Iterator[imaplib.IMAP4_SSL]:
        #timeout makes a stalled connection raise TimeoutError instead of hanging forever. The context manager logs in, yields the session, then logs out.
        #TimeoutError is an OSError, which list_emails and read_email catch and report as "Could not reach Gmail".
        with imaplib.IMAP4_SSL(self.HOST, timeout=20) as imap:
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
                        unread=b"\\Seen" not in _flags(parts),
                        bulk=_is_bulk(msg),
                        authenticated=_is_authenticated(msg),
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
    @staticmethod
    def _drafts_folder(imap: imaplib.IMAP4_SSL) -> str:
        #Folder names depend on the account language, so look for the one Gmail itself
        #labels as Drafts. A line that looks like: (\HasNoChildren \Drafts) "/" "[Gmail]/Drafts"
        _status, folders = imap.list()
        for raw in folders or []:
            line = raw.decode(errors="replace") if isinstance(raw, bytes) else str(raw)
            if "\\Drafts" in line:
                return line.rsplit(' "/" ', 1)[-1].strip().strip('""')
        return "[Gmail]/Drafts" #Gmail's usual name, if the flag was not found
    
    def create_draft(self, uid: str, body:str) -> tuple[str, str]:
        with self._session() as imap:
            _status, parts = imap.uid(
                "FETCH", uid,
                "(BODY.PEEK[HEADER.FIELDS (FROM REPLY-TO SUBJECT MESSAGE-ID REFERENCES)])",
            )
            if not parts or not isinstance(parts[0], tuple):
                raise LookupError("no email with that id.")
            original = message_from_bytes(parts[0][1], policy=policy.default)
            draft = build_reply(original, body, self._address)
            folder = self._drafts_folder(imap)
            #The quotes matter: folder names contain brackets and sometimes spaces.
            status, _data = imap.append(f'"{folder}"', "\\Draft", None, draft.as_bytes())
            #imaplib does NOT raise on a "NO" answer, so check it sometimes spaces.
            if status != "OK":
                raise RuntimeError("Gmail refused to save the draft.")
            return str(draft["To"]), str(draft["Subject"])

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
def read_email(email_id: str, max_chars: int = 1000) -> str:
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

#AUTO is acceptable because a draft never leaves your account. The result contains
#text taken from the original email (subject, address), so it is marked untrusted.
@registry.register(risk=Risk.AUTO, untrusted_output=True)
def draft_reply(email_id: str, body: str) -> str:
    """Save a reply to an email as a DRAFT in Gmail. It is never sent; the user reviews and sends it from Gmail.
    email_id comes from list_emails. body is the full text of the reply."""
    email_id = str(email_id).strip()
    if not email_id.isdigit():
        return "Invalid email id. Use an id from list_emails."
    body = str(body).strip()
    if not body:
        return "The reply is empty, so nothing was saved."
    if len(body) > 3000:
        return "The reply is too long. Please keep it under 3000 characters."
    try:
        to_addr, subject = get_mailbox().create_draft(email_id, body)
    except (RuntimeError, ValueError, LookupError) as err:
        return str(err)
    except (imaplib.IMAP4.error, OSError) as err:
        return f"Could not reach Gmail ({type(err).__name__})."
    return (
        f"Draft saved to Gmail Drafts, addressed to {to_addr} with subject {subject!r}."
        "It has NOT been sent; the user must review and send it from Gmail."
    )