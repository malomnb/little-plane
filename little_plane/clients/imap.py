import email
import imaplib
from datetime import date
from email.message import Message
from typing import List, Optional

from ..config import ServerConfig
from .base import MailClient

_IMAP_DATE_FMT = "%d-%b-%Y"


class IMAPClient(MailClient):
    def __init__(self, config: ServerConfig) -> None:
        self.config = config
        self._conn: Optional[imaplib.IMAP4] = None

    def connect(self) -> None:
        if self.config.ssl:
            self._conn = imaplib.IMAP4_SSL(self.config.host, self.config.port)
        else:
            self._conn = imaplib.IMAP4(self.config.host, self.config.port)
        self._conn.login(self.config.username, self.config.password)

    def disconnect(self) -> None:
        if self._conn:
            try:
                self._conn.logout()
            except Exception:
                pass
            self._conn = None

    def fetch_emails(
        self,
        since: Optional[date] = None,
        before: Optional[date] = None,
        sender: Optional[str] = None,
        receiver: Optional[str] = None,
        mailbox: str = "INBOX",
        limit: Optional[int] = 1000,
    ) -> List[Message]:
        assert self._conn is not None, "Not connected."
        self._conn.select(mailbox, readonly=True)

        criteria: List[str] = []
        if since:
            criteria += ["SINCE", since.strftime(_IMAP_DATE_FMT)]
        if before:
            criteria += ["BEFORE", before.strftime(_IMAP_DATE_FMT)]
        if sender:
            criteria += ["FROM", f'"{sender}"']
        if receiver:
            criteria += ["TO", f'"{receiver}"']

        search_args = criteria if criteria else ["ALL"]
        typ, data = self._conn.search(None, *search_args)
        if typ != "OK" or not data[0]:
            return []

        message_ids = data[0].split()
        if not message_ids:
            return []

        # IMAP returns IDs in ascending order; keep only the last `limit` (newest).
        if limit is not None:
            message_ids = message_ids[-limit:]

        messages: List[Message] = []
        # Fetch all matching messages in chunks with a single FETCH command per chunk
        # to avoid N round trips. 500 IDs per batch stays well within server limits.
        chunk_size = 500
        for i in range(0, len(message_ids), chunk_size):
            chunk = message_ids[i : i + chunk_size]
            ids_str = b",".join(chunk)
            typ, msg_data = self._conn.fetch(ids_str, "(RFC822)")
            if typ != "OK" or not msg_data:
                continue
            for item in msg_data:
                if isinstance(item, tuple) and len(item) >= 2:
                    messages.append(email.message_from_bytes(item[1]))  # type: ignore[arg-type]

        return messages
