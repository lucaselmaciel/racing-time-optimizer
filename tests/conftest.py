import numpy as np
import pytest
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles

from engine import build_track


def pytest_addoption(parser):
    parser.addoption("--postgres", action="store_true", help="roda também os testes que precisam de um Postgres")
    parser.addoption("--page", action="store_true", help="roda também os testes da página, num navegador")
    parser.addoption("--part", type=parse_part, metavar="N/TOTAL", help="roda só uma parte dos testes, por exemplo 1/2")


def parse_part(text):
    part, total = (int(number) for number in text.split("/"))
    if not 1 <= part <= total:
        raise ValueError(text)
    return part, total


def pytest_collection_modifyitems(config, items):
    # Alternados: testes vizinhos costumam demorar parecido, e um teste novo entra sozinho numa das partes.
    if config.getoption("--part"):
        part, total = config.getoption("--part")
        items[:] = items[part - 1::total]


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    # Para o teste da página guardar uma imagem quando falha.
    report = yield
    if report.when == "call":
        item.stash["failed"] = report.failed
    return report


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kwargs):
    # Fora os testes de banco, tudo usa SQLite, para não depender do Docker.
    return "JSON"


@pytest.fixture
def circle_track():
    theta = np.linspace(0.0, 2.0 * np.pi, 200, endpoint=False)
    radius = 100.0
    x = radius * np.cos(theta)
    y = radius * np.sin(theta)
    w = np.full_like(x, 5.0)
    return build_track(x, y, w, w, n_samples=500)
