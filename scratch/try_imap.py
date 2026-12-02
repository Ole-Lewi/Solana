import imaplib
import os
from email import message_from_bytes
from email.header import decode_header, make_header

from dotenv import load_dotenv

load_dotenv()

HOST = "imap.gmail.com"  # Gmail's IMAP server; IMAP4_SSL uses port 993 by default

def main() -> None:
    #KeyError here means a line is missing from .env
    address = os.environ["GMAIL_ADDRESS"]
    password = os.environ["GMAIL_APP_PASSWORD"]
    try:
        with imaplib.IMAP4_SSL(HOST) as imap:
            imap.login(address, password)
            #readonly=True: the server itself refuses changes, so even a bug in this
            #code cannot mark mail as read or delete anything.
            imap.select("INBOX", readonly=True)
            _status, data = imap.search(None, "ALL")
            newest_ten = data[0].split()[-10:]
            for msg_id in reversed(newest_ten):
                # Only headers: PPEK fetches without touching the "read" flag.
                _status, parts = imap.fetch(msg_id, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                msg = message_from_bytes(parts[0][1])
                #Subjects can be encoded (emoji, non-English); this decodes them.
                subject = str(make_header(decode_header(msg.get("Subject", ""))))
                print(msg.get("Date"), " | ", msg.get("From"), " | ", subject)
    except imaplib.IMAP4.error as err:
        print("Login or IMAP failed:", err)

main()
