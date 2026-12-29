"""Abre o app neste computador: `python -m app.server`. A porta é a `PORT` do .env.

Para os outros aparelhos da rede, `python -m app.lan`.
"""
import socket

import uvicorn

from app.config import settings


def port_is_taken(port: int) -> bool:
    """Se alguém já atende na porta. No Windows, dois servidores podem abrir a mesma sem erro, um
    em 0.0.0.0 e o outro em 127.0.0.1, e os pedidos de um passam a cair no outro."""
    try:
        # Um programa deste computador responde na hora; o Windows leva 2 s para dizer que não há nenhum.
        with socket.create_connection(("localhost", port), timeout=0.3):
            return True
    except OSError:
        return False


def check_port() -> None:
    if port_is_taken(settings.port):
        raise SystemExit(
            f"A porta {settings.port} já está em uso, por outro programa ou por este app já aberto. "
            f"Feche-o ou escolha outra no arquivo .env, como PORT={settings.port + 1}."
        )


def main() -> None:
    check_port()
    uvicorn.run("app.main:app", host="127.0.0.1", port=settings.port)


if __name__ == "__main__":
    main()
