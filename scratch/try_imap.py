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