import email
import poplib
from datetime import date
from email.message import Message
from email.utils import parsedate_to_datetime
from typing import List, Optional

from ..config import ServerConfig
from .base import MailClient

# POP3 does not support server-side search; all filtering is done locally.


class POP3Client(MailClient):
    def __init__(self, config: ServerConfig) -> None:
        self.config = config
        self._conn: Optional[poplib.POP3] = None

    def connect(self) -> None:
        if self.config.ssl:
            self._conn = poplib.POP3_SSL(self.config.host, self.config.port)
        else:
            self._conn = poplib.POP3(self.config.host, self.config.port)
        self._conn.user(self.config.username)
        self._conn.pass_(self.config.password)

    def disconnect(self) -> None:
        if self._conn:
            try:
                self._conn.quit()
            except Exception:
                pass
            self._conn = None

    def fetch_emails(
        self,
        since: Optional[date] = None,
        before: Optional[date] = None,
        sender: Optional[str] = None,
        receiver: Optional[str] = None,
        mailbox: str = "INBOX",  # ignored by POP3
        limit: Optional[int] = 1000,
    ) -> List[Message]:
        assert self._conn is not None, "Not connected."

        num_messages = len(self._conn.list()[1])
        messages: List[Message] = []

        # POP3 numbers messages 1..N oldest-first; scan only the newest `limit` ones.
        start = (max(1, num_messages - limit + 1) if limit is not None else 1)
        for i in range(start, num_messages + 1):
            # Fetch headers only (TOP n 0 = header + 0 body lines) to filter cheaply.
            # Only download the full message body when the headers pass all filters.
            header_lines = self._conn.top(i, 0)[1]
            header_msg = email.message_from_bytes(b"\r\n".join(header_lines))

            if not self._matches(header_msg, since, before, sender, receiver):
                continue

            raw_lines = self._conn.retr(i)[1]
            raw = b"\r\n".join(raw_lines)
            messages.append(email.message_from_bytes(raw))

        return messages

    def _matches(
        self,
        msg: Message,
        since: Optional[date],
        before: Optional[date],
        sender: Optional[str],
        receiver: Optional[str],
    ) -> bool:
        if since or before:
            date_str = msg.get("Date")
            if date_str:
                try:
                    msg_date = parsedate_to_datetime(date_str).date()
                    if since and msg_date < since:
                        return False
                    if before and msg_date >= before:
                        return False
                except Exception:
                    pass

        if sender:
            from_header = msg.get("From", "").lower()
            if sender.lower() not in from_header:
                return False

        if receiver:
            to_header = msg.get("To", "").lower()
            cc_header = msg.get("Cc", "").lower()
            if receiver.lower() not in to_header and receiver.lower() not in cc_header:
                return False

        return True
