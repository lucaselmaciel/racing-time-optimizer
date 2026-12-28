import numpy as np
import pytest
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles

from engine import build_track


def pytest_addoption(parser):
    parser.addoption("--postgres", action="store_true", help="roda também os testes que precisam de um Postgres")
    parser.addoption("--page", action="store_true", help="roda também os testes da página, num navegador")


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
