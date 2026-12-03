from solana_ai import config
from solana_ai.tools import mail
from solana_ai.tools.mail import MailSummary
from solana_ai.tools.triage import score_email, triage_inbox

def item(**kw):
    base = dict(uid="1", sender="Someone <someone@x.test>", subject="Hello", date="Tue")
    base.update(kw)
    return MailSummary(**base)

def test_unread_scores_higher_than_read():
    assert score_email(item(unread=True), set())[0] > score_email(item(unread=False), set())[0]


def test_authenticated_vip_gets_the_boost():
    score, why = score_email(item(sender="Boss <boss@work.test>", authenticated=True), {"boss@work.test"})
    assert score == 5 and "VIP sender" in why


def test_domain_vip_matches_by_suffix():
    score, _ = score_email(item(sender="a@school.test", authenticated=True), {"@school.test"})
    assert score == 5


def test_forged_vip_is_pushed_down_and_flagged():
    score, why = score_email(item(sender="Boss <boss@work.test>", authenticated=False), {"boss@work.test"})
    assert score < 0 and any("failed authentication" in w for w in why)


def test_newsletters_score_low():
    assert score_email(item(bulk=True), set())[0] < 0


def test_urgent_keywords_are_capped():
    one = score_email(item(subject="urgent"), set())[0]
    many = score_email(item(subject="urgent deadline invoice payment"), set())[0]
    assert one == many == 2


def test_vip_list_parsing(monkeypatch):
    monkeypatch.setenv("SOLANA_VIP_SENDERS", " Boss@Work.test, @school.test ,")
    assert config.vip_senders() == {"boss@work.test", "@school.test"}


def test_triage_inbox_puts_the_important_mail_first(monkeypatch):
    class FakeMailbox:
        def recent(self, count):
            return [item(uid="1", bulk=True), item(uid="2", unread=True)]

    monkeypatch.setattr(mail, "get_mailbox", lambda: FakeMailbox())
    lines = triage_inbox().splitlines()
    assert lines[0].startswith("[2]") and "unread" in lines[0]