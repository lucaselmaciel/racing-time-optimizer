"""Abre o app para os outros aparelhos da rede: `python -m app.lan`.

É um comando à parte porque o app não tem senha: quem estiver na rede pode ver, mudar e excluir o
que está salvo. O `make run` e o `make dev` atendem só este computador.
"""
import socket

import uvicorn

from app.config import settings
from app.server import check_port


def lan_address() -> str | None:
    """O endereço deste computador na rede, ou None sem rede. Nada é enviado: conectar um socket
    UDP só faz o sistema escolher por onde ele sairia. O destino é reservado para documentação."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
        except OSError:
            return None
        return probe.getsockname()[0]


def main() -> None:
    address = lan_address()
    if address is None:
        raise SystemExit("Este computador está sem rede.")
    check_port()
    print(f"No tablet ou no celular, na mesma rede, abra: http://{address}:{settings.port}")
    print("Quem estiver nela pode ver, mudar e excluir o que está salvo. Ctrl+C fecha.")
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.port)


if __name__ == "__main__":
    main()
