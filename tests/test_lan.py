from pathlib import Path

import pytest

from app import lan
from app.config import settings


@pytest.fixture
def served(monkeypatch):
    """O que seria aberto, sem abrir nada na rede."""
    calls = []
    monkeypatch.setattr(settings, "port", 8001)
    monkeypatch.setattr(lan, "check_port", lambda: None)
    monkeypatch.setattr(lan.uvicorn, "run", lambda app, **options: calls.append((app, options)))
    return calls


def test_shows_the_address_to_open_and_serves_the_network(monkeypatch, served, capsys):
    monkeypatch.setattr(lan, "lan_address", lambda: "192.168.0.7")
    lan.main()
    assert served == [("app.main:app", dict(host="0.0.0.0", port=8001))]
    assert "http://192.168.0.7:8001" in capsys.readouterr().out


def test_without_a_network_nothing_is_served(monkeypatch, served):
    monkeypatch.setattr(lan, "lan_address", lambda: None)
    with pytest.raises(SystemExit, match="sem rede"):
        lan.main()
    assert served == []


def test_address_is_none_without_a_route(monkeypatch):
    def refuse(self, address):
        raise OSError("sem rota")

    monkeypatch.setattr(lan.socket, "socket", type("Offline", (lan.socket.socket,), dict(connect=refuse)))
    assert lan.lan_address() is None


def test_a_taken_port_is_not_served(monkeypatch, served):
    def refuse():
        raise SystemExit("em uso")

    monkeypatch.setattr(lan, "lan_address", lambda: "192.168.0.7")
    monkeypatch.setattr(lan, "check_port", refuse)
    with pytest.raises(SystemExit, match="em uso"):
        lan.main()
    assert served == []


def test_only_this_command_opens_the_network():
    # O app não tem senha: os outros comandos atendem só este computador.
    makefile = (Path(__file__).parent.parent / "Makefile").read_text(encoding="utf-8")
    assert "uvicorn" not in makefile and "0.0.0.0" not in makefile and "--host" not in makefile
