from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routers import gains, laptime, optimize, tracks, trajectories, vehicles, wing

app = FastAPI(title="Racing Line Optimizer")

app.include_router(tracks.router)
app.include_router(vehicles.router)
app.include_router(laptime.router)
app.include_router(gains.router)
app.include_router(wing.router)
app.include_router(optimize.router)
app.include_router(trajectories.router)


class UiFiles(StaticFiles):
    """Arquivos da tela. O navegador confere a cada carregamento se eles mudaram: sem isso, ele
    pode juntar arquivos novos com cópias antigas depois de uma atualização."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


_ui_dir = Path(__file__).resolve().parent.parent / "ui"
app.mount("/", UiFiles(directory=_ui_dir, html=True), name="ui")
