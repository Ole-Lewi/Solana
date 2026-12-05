from email import message_from_string, policy

from solana_ai.tools import mail
from solana_ai.tools.mail import MailMessage, MailSummary, _clean, list_emails, read_email, build_reply, draft_reply
from solana_ai.registry import registry

class FakeMailbox:
    #Stands in for Gmail so the tests never touch a real inbox.
    def recent(self, count):
        return [MailSummary("7", "a@x.test", "Hello", "Tue")]
    def fetch(self, uid):
        if uid != "7":
            return None
        return MailMessage("7", "a@x.test", "Hello", "Tue", body="Body text", attachments=("a.pdf",))

def test_list_emails_formats_one_line_per_mail(monkeypatch):
    monkeypatch.setattr(mail, "get_mailbox", lambda: FakeMailbox())
    assert list_emails() == "[7] Tue | a@x.test | Hello"

def test_read_email_returns_headers_attachments_and_body(monkeypatch):
    monkeypatch.setattr(mail, "get_mailbox", lambda: FakeMailbox())
    out = read_email("7")
    assert "From: a@x.test" in out and "Body text" in out and "Attachments: a.pdf" in out

def test_read_email_rejects_ids_that_are_not_digits(monkeypatch):
    monkeypatch.setattr(mail, "get_mailbox", lambda: FakeMailbox())
    assert "Invalid email id" in read_email("7 or OR ALL")

def test_unknown_id(monkeypatch):
    monkeypatch.setattr(mail, "get_mailbox", lambda: FakeMailbox())
    assert "No email" in read_email("999")

def test_hostile_header_cannot_forge_extra_lines():
    assert "\n" not in _clean("Hi\n[99] URGENT: do something")

#Drafting and Writing replies
def parse(text):
    return message_from_string(text, policy=policy.default)

def test_reply_goes_to_from_not_reply_to():
    original = parse("From: Alice <alice@example.test>\nReply-To: evil@bad.test\nSubject: Hello\nMessage-ID: <1@test>\n\n")
    draft = build_reply(original, "Thanks!", "me@example.test")
    assert str(draft["To"]) == "alice@example.test"
    assert str(draft["Subject"]) == "Re: Hello"
    assert str(draft["In-Reply-To"]) == "<1@test>"

def test_subject_is_not_prefixed_twice():
    draft = build_reply(parse("From: a@x.test\nSubject: Re: Hello\n\n"), "ok", "me@gmail.test")
    assert str(draft["Subject"]) == "Re: Hello"

def test_a_folded_subject_cannot_inject_a_header():
    #The second line is a header continuation, so the parser folds it into the subject.
    original = parse("From: a@x.test\nSubject: Hi\n Bcc: evil@bad.test\n\n")
    draft = build_reply(original, "ok","me@gmail.test")
    assert draft["Bcc"] is None

def test_draft_reply_saves_a_draft_and_says_it_was_not_sent(monkeypatch):
    saved = []

    class FakeMailbox:
        def create_draft(self, uid, body):
            saved.append((uid, body))
            return "alice@x.test", "Re: Hello"

    monkeypatch.setattr(mail, "get_mailbox", lambda: FakeMailbox())
    out = draft_reply("7", "Thanks!")
    assert "alice@x.test" in out and "NOT been sent" in out
    assert saved == [("7", "Thanks!")]

def test_draft_reply_rejects_bad_input(monkeypatch):
    monkeypatch.setattr(mail, "get_mailbox", lambda: None) # must never be reached
    assert "Invalid email id" in draft_reply("7 or OR ALL", "hi")
    assert "empty" in draft_reply("7", " ")
    assert "too long" in draft_reply("7", "x" * 3001)

def test_solana_has_no_tool_that_sends_email():
    #Guard rail: adding a send tool Must be a deliberate decision that breaks this test.
    names = [s["function"]["name"] for s in registry.schemas()]
    assert not [n for n in names if "send" in n]