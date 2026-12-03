import imaplib
from email.utils import parseaddr

from solana_ai import config
from solana_ai.registry import Risk, registry
from solana_ai.tools import mail
from solana_ai.tools.mail import MailSummary

URGENT_WORDS = ("urgent", "deadline", "asap", "immediate", "important", "action required",
                "invoice", "payment", "security alert","meeting", "reminder", "offer")
NO_REPLY_HINTS = ("noreply", "no-reply", "donotreply", "do-not-reply")

def _is_vip(address: str, vips: set[str]) -> bool:
    return address in vips or any(v.startswith("@") and address.endswith(v) for v in vips)

def score_email(item: MailSummary, vips: set[str]) -> tuple[int, list[str]]:
    """Return (score, reasons).Pure function: no network, easy to test."""
    score, why = 0, []
    address = parseaddr(item.sender)[1].lower()

    if item.unread:
        score += 3
        why.append("unread")

    if _is_vip(address, vips):
        if item.authenticated:
            score += 5
            why.append("VIP sender")
        else:
            #Looks like a VIP but failed Gmail's authentication check. Could be a phishing attempt.
            #Push it DOWN and say so, instead of rewarding the impersonator.
            score -= 3
            why.append("claims to be a VIP but failed authentication")

    if any(word in item.subject.lower() for word in URGENT_WORDS):
        #capped at +2 however many words match: keywords are easy to fake.
        score += 2
        why.append("urgent-sounding subject")

    if item.bulk:
        score -= 4
        why.append("newsletter / bulk mail")

    if any(hint in address for hint in NO_REPLY_HINTS):
        score -= 1
        why.append("automated sender")

    return score, why

@registry.register(risk=Risk.AUTO, untrusted_output=True)
def triage_inbox(count: int = 10) -> str:
    """Rank the most recent emails by importance, most important first, with the reasons. Use read_email on the top ones to read them."""
    count = max(1, min(count, 20))
    try:
        mails = mail.get_mailbox().recent(count)
    except RuntimeError as err:
        return str(err)
    except (imaplib.IMAP4.error, OSError) as err:
        return f"Could not reach Gmail ({type(err).__name__})."
    if not mails:
        return "The inbox is empty."

    vips = config.vip_senders()
    scored = [(*score_email(m, vips), m) for m in mails]
    #sorted/sort is stable, so equal score keep the newest-first order
    scored.sort(key=lambda row: -row[0])
    return "\n".join(
        f"[{m.uid}] {m.date} | {m.sender} | {m.subject} | why: {', '.join(why) or 'no signals'}"
        for s, why, m in scored
    )