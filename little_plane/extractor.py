import re
from email.header import decode_header
from email.message import Message
from typing import List, NamedTuple


class TokenMatch(NamedTuple):
    token: str
    source: str       # 'subject' | 'body'
    email_from: str
    email_to: str
    email_subject: str
    email_date: str


def _decode_header(value: str) -> str:
    parts = []
    for raw, charset in decode_header(value):
        if isinstance(raw, bytes):
            parts.append(raw.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(raw)
    return "".join(parts)


def _get_body(msg: Message) -> str:
    plain_parts: List[str] = []
    html_parts: List[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            if "attachment" in str(part.get("Content-Disposition", "")):
                continue
            ct = part.get_content_type()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace")
            if ct == "text/plain":
                plain_parts.append(text)
            elif ct == "text/html":
                html_parts.append(text)
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace")
            if msg.get_content_type() == "text/html":
                html_parts.append(text)
            else:
                plain_parts.append(text)

    # Prefer plain text; fall back to HTML when there is no plain text part
    return "\n".join(plain_parts or html_parts)


def extract_tokens(msg: Message, pattern: str) -> List[TokenMatch]:
    compiled = re.compile(pattern)

    email_from = _decode_header(msg.get("From", ""))
    email_to = _decode_header(msg.get("To", ""))
    email_subject = _decode_header(msg.get("Subject", ""))
    email_date = msg.get("Date", "")

    matches: List[TokenMatch] = []

    for m in compiled.finditer(email_subject):
        matches.append(TokenMatch(
            token=m.group(),
            source="subject",
            email_from=email_from,
            email_to=email_to,
            email_subject=email_subject,
            email_date=email_date,
        ))

    body = _get_body(msg)
    for m in compiled.finditer(body):
        matches.append(TokenMatch(
            token=m.group(),
            source="body",
            email_from=email_from,
            email_to=email_to,
            email_subject=email_subject,
            email_date=email_date,
        ))

    return matches
