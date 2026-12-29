import socket

import pytest

from app import server
from app.config import settings


@pytest.fixture
def served(monkeypatch):
    """O que seria aberto, sem abrir nada."""
    calls = []
    monkeypatch.setattr(server.uvicorn, "run", lambda app, **options: calls.append((app, options)))
    return calls


@pytest.fixture
def listener():
    """Outro programa, numa porta livre. Só neste computador, para o firewall do Windows não perguntar nada."""
    with socket.create_server(("127.0.0.1", 0)) as other:
        yield other


def test_serves_only_this_computer_on_the_chosen_port(monkeypatch, served):
    monkeypatch.setattr(server, "port_is_taken", lambda port: False)
    monkeypatch.setattr(settings, "port", 8001)
    server.main()
    assert served == [("app.main:app", dict(host="127.0.0.1", port=8001))]


def test_a_taken_port_is_explained_and_not_served(monkeypatch, served, listener):
    port = listener.getsockname()[1]
    monkeypatch.setattr(settings, "port", port)
    with pytest.raises(SystemExit, match=f"A porta {port} já está em uso.*PORT="):
        server.main()
    assert served == []


def test_a_port_is_free_again_when_the_other_program_closes(listener):
    port = listener.getsockname()[1]
    assert server.port_is_taken(port)
    listener.close()
    assert not server.port_is_taken(port)
