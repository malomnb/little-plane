from abc import ABC, abstractmethod
from datetime import date
from email.message import Message
from typing import List, Optional


class MailClient(ABC):
    @abstractmethod
    def connect(self) -> None:
        pass

    @abstractmethod
    def disconnect(self) -> None:
        pass

    @abstractmethod
    def fetch_emails(
        self,
        since: Optional[date] = None,
        before: Optional[date] = None,
        sender: Optional[str] = None,
        receiver: Optional[str] = None,
        mailbox: str = "INBOX",
        limit: Optional[int] = 1000,
    ) -> List[Message]:
        pass

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.disconnect()
