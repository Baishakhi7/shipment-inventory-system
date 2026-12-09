import os
import pathlib
import sys

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_notifications.db")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import socket  # noqa: E402

import pytest  # noqa: E402
from aiosmtpd.controller import Controller  # noqa: E402

from app import mailer  # noqa: E402
from app.database import Base, engine  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


class Inbox:
    """A real SMTP server on localhost that keeps every email it receives."""

    def __init__(self):
        self.messages = []

    async def handle_DATA(self, server, session, envelope):
        self.messages.append(envelope)
        return "250 OK"


@pytest.fixture
def inbox(monkeypatch):
    with socket.socket() as probe:          # ask the OS for a free port
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    handler = Inbox()
    controller = Controller(handler, hostname="127.0.0.1", port=port)
    controller.start()
    monkeypatch.setattr(mailer, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(mailer, "SMTP_PORT", port)
    yield handler
    controller.stop()
