"""A página num navegador de verdade, usada como uma pessoa usaria.

Só roda com `pytest --page`, e precisa do Playwright (`pip install -e ".[dev,page]"`) e do
Chrome ou do Edge instalado. O app sobe aqui mesmo, com um banco temporário e três pistas: Spa
tem a volta da pole, Monza tem só os setores oficiais, e Norisring não tem nenhum dos dois.

Todo teste também falha se a página der erro no console ou se um pedido ao servidor falhar.
"""
import json
import re
import shutil
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import models, seed, services, track_data
from app.db import get_db
from app.main import app
from app.schemas import ControlPoint

try:
    from playwright.sync_api import Error, expect, sync_playwright
except ImportError:
    sync_playwright = None
else:
    expect.set_options(timeout=15_000)

TRACKS = ("monza", "norisring", "spa")
SCREENSHOTS = Path("test-results")
LAP_TIME = re.compile(r"^\d+:\d\d\.\d\d$")


@pytest.fixture(scope="module")
def app_url(request, tmp_path_factory):
    if not request.config.getoption("--page"):
        pytest.skip("precisa de um navegador: rode com --page")
    if sync_playwright is None:
        pytest.fail('falta o Playwright: pip install -e ".[dev,page]"')
    folder = tmp_path_factory.mktemp("page")
    engine = create_engine(f"sqlite:///{folder / 'app.db'}")
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    (folder / "tracks").mkdir()
    (folder / "poles").mkdir()
    for name in TRACKS:
        shutil.copy(seed.DATA_DIR / f"{name}.csv", folder / "tracks")

    def override():
        with factory() as db:
            yield db

    with pytest.MonkeyPatch.context() as patch:
        # O seed de verdade, só que noutro banco e com menos pistas. O SQLite nasce atualizado.
        for name, value in dict(engine=engine, SessionLocal=factory, DATA_DIR=folder / "tracks", migrate=lambda: None).items():
            patch.setattr(seed, name, value)
        patch.setattr(track_data, "POLE_LAPS_DIR", folder / "poles")
        services._track_cache.clear()
        seed.seed()
        write_pole_lap(factory, folder / "poles" / "spa.json")
        app.dependency_overrides[get_db] = override
        server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 20.0
        while not server.started:
            assert thread.is_alive() and time.monotonic() < deadline, "o servidor não subiu"
            time.sleep(0.05)
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
        server.should_exit = True
        thread.join(10.0)
        app.dependency_overrides.clear()
        services._track_cache.clear()
        engine.dispose()


def write_pole_lap(factory, path):
    """No lugar da volta real, que não está no repositório, uma calculada na linha central."""
    with factory() as db:
        row = db.scalar(select(models.Track).where(models.Track.name == "Spa"))
        vehicle = db.scalar(select(models.Vehicle).where(models.Vehicle.name == "Fórmula 1 2025"))
        track = services.get_engine_track(row)
        points = [ControlPoint(s=track.length * k / 24, alpha=0.0) for k in range(24)]
        lap = services.lap_response(*services.compute_lap(track, services.vehicle_from_row(vehicle), points))
    path.write_text(json.dumps(dict(lap.model_dump(exclude={"v_grip"}), season=2025)), encoding="utf-8")


@pytest.fixture(scope="module")
def browser(app_url):
    with sync_playwright() as playwright:
        for channel in ("chrome", "msedge"):
            try:
                # Sem placa de vídeo, o WebGL roda no processador.
                browser = playwright.chromium.launch(channel=channel, args=["--enable-unsafe-swiftshader"])
                break
            except Error:
                continue
        else:
            pytest.fail("não achei o Chrome nem o Edge neste computador")
        yield browser
        browser.close()


@pytest.fixture
def errors():
    """Erros da página. Um teste que provoca um erro de propósito o tira daqui."""
    return []


@pytest.fixture
def device():
    """A tela e o tipo de aparelho, como opções do navegador. `on_device` troca."""
    return dict(viewport=dict(width=1500, height=1200))


def on_device(width, height):
    return pytest.mark.parametrize("device", [dict(viewport=dict(width=width, height=height), has_touch=True, is_mobile=True)],
                                   ids=[f"{width}x{height}"])


@pytest.fixture
def page(request, browser, app_url, errors, device):
    # Com menos movimento, o carro começa parado: nada muda na tela sozinho.
    context = browser.new_context(**device, reduced_motion="reduce")
    context.set_default_timeout(15_000)
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(f"erro na página: {error}"))
    page.on("console", lambda message: message.type == "error" and errors.append(f"console: {message.text}"))
    # Recarregar ou fechar a página interrompe os pedidos em andamento: isso não é erro dela.
    page.on("requestfailed", lambda failed: failed.failure != "net::ERR_ABORTED"
            and errors.append(f"pedido sem resposta: {failed.url} ({failed.failure})"))

    def take_screenshot():
        SCREENSHOTS.mkdir(exist_ok=True)
        page.screenshot(path=SCREENSHOTS / f"{request.node.name}.png", full_page=True)

    page.goto(app_url)
    try:
        wait_for_lap(page)
    except AssertionError as failure:
        take_screenshot()
        raise AssertionError(f"a página abriu sem mostrar a volta; erros: {errors}") from failure
    yield page
    if errors or request.node.stash.get("failed", False):
        take_screenshot()
    context.close()
    assert not errors


def wait_for_lap(page):
    expect(page.locator("#lap-time")).to_have_text(LAP_TIME)
    page.wait_for_function("!computing && !pendingCompute")


def text(page, selector):
    return page.locator(selector).inner_text()


def hundredths(shown):
    """"1:41.99" e "−0.42 s" em centésimos de segundo."""
    minutes, seconds = re.search(r"(?:(\d+):)?([−+]?\d+(?:\.\d+)?)", shown).groups()
    return round(100 * (60 * int(minutes or 0) + float(seconds.replace("−", "-"))))


def choose(page, selector, label):
    """Escolhe a opção que contém `label` e espera a volta nova."""
    option = page.locator(f"{selector} option", has_text=label).first
    # Toda escolha recalcula a volta. Antes da resposta, a tela ainda mostra a anterior.
    with page.expect_response(lambda response: "/api/laptime" in response.url):
        page.select_option(selector, value=option.get_attribute("value"))
    wait_for_lap(page)


def optimize(page):
    page.get_by_role("button", name="Otimizar traçado").click()
    expect(page.locator("#status")).to_contain_text("traçado otimizado")
    wait_for_lap(page)


def sector_column(page, position):
    return [hundredths(cell) for cell in page.locator(f"#sectors button > :nth-child({position})").all_inner_texts()]


def control_point(page, index):
    """Posição de um ponto de controle na janela."""
    x, y = page.evaluate("(i) => toScreen(...controlPointXY(state.controlPoints[i]))", index)
    box = page.locator("#track-canvas").bounding_box()
    return box["x"] + x, box["y"] + y


def test_opens_with_the_lap_and_the_car(page):
    assert page.locator("#track-select option").count() == len(TRACKS)
    assert page.locator("#vehicle-select option").count() == len(seed.VEHICLES)
    expect(page.locator("#drive-hud")).to_be_visible()
    expect(page.locator("#drive-message")).to_be_hidden()
    # Uma tela vazia ou de uma cor só viraria uma imagem de poucos KB.
    assert len(page.locator("#drive-canvas").screenshot()) > 60_000
    assert len(page.locator("#track-canvas").screenshot()) > 10_000
    assert sum(sector_column(page, 2)) == hundredths(text(page, "#lap-time"))
    # Em Monza a linha de chegada fica a poucos metros do início do mapa: o rótulo não caberia.
    expect(page.locator("#sector-rest")).to_be_hidden()


def test_optimizing_beats_the_line_before(page):
    before = hundredths(text(page, "#lap-time"))
    optimize(page)
    after = hundredths(text(page, "#lap-time"))
    assert after < before
    assert page.locator("#reference-select").input_value() == "previous"
    gap = hundredths(text(page, "#lap-delta"))
    assert abs(gap - (after - before)) <= 1
    assert sum(sector_column(page, 2)) == after and sum(sector_column(page, 3)) == gap
    assert page.locator("#delta-canvas").is_visible()


def test_changing_track_and_vehicle_changes_the_lap(page):
    seen = set()
    for track in ("Spa", "Norisring", "Monza"):
        choose(page, "#track-select", track)
        for vehicle in ("Kart", "Fórmula 1 2025"):
            choose(page, "#vehicle-select", vehicle)
            seen.add(text(page, "#lap-time"))
    assert len(seen) == 6
    assert text(page, "#stat-altitude") == "189 m" and text(page, "#stat-air") == "−2%"
    assert re.fullmatch(r"[−+]\d+%", text(page, "#stat-grip"))
    choose(page, "#track-select", "Norisring")
    assert text(page, "#stat-grip") == "não medida"


def test_new_track_never_shows_the_lap_of_the_old_one(page):
    # Segura a volta nova no caminho: enquanto ela não chega, não há volta para mostrar.
    held = []
    page.route("**/api/laptime", held.append)
    page.select_option("#track-select", label=page.locator("#track-select option", has_text="Spa").inner_text())
    expect(page.locator("#lap-time")).to_have_text("—")
    expect(page.locator("#drive-hud")).to_be_hidden()
    held[0].continue_()
    page.unroute("**/api/laptime")
    wait_for_lap(page)
    expect(page.locator("#drive-hud")).to_be_visible()


def test_shows_what_improves_the_lap_most(page):
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    rows = page.locator("#gains-list li")
    expect(rows.first).to_contain_text("Grip lateral +0.4 m/s²")
    shown = [hundredths(gain) for gain in page.locator("#gains-list b").all_inner_texts()]
    assert shown == sorted(shown) and shown[0] < 0
    expect(page.locator("#gains-note")).to_contain_text("velocidade máxima")

    # Fazer no formulário o que a lista sugere dá o ganho prometido.
    before, grip = hundredths(text(page, "#lap-time")), page.locator('[data-param="a_lat_max"]')
    grip.fill(str(round(float(grip.input_value()) + 0.4, 2)))
    expect(page.locator("#lap-time")).not_to_have_text(f"{before // 6000}:{before % 6000 / 100:05.2f}")
    assert abs(hundredths(text(page, "#lap-time")) - before - shown[0]) <= 1

    # Outro carro, outra resposta.
    choose(page, "#vehicle-select", "Kart")
    expect(rows.first).to_contain_text(re.compile("Potência|Arrasto"))


def test_ideal_wing(page):
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    result, summary = page.locator("#wing-result"), page.locator("#wing-summary")
    test, use = page.get_by_role("button", name="Testar asas"), page.get_by_role("button", name="Usar esta asa")
    expect(result).to_be_hidden()
    optimize(page)
    before = hundredths(text(page, "#lap-time"))

    # Em Monza, menos asa; e a volta com ela ganha perto do prometido.
    test.click()
    expect(summary).to_contain_text(re.compile(r"A ideal tem \d+% menos downforce"))
    promised = hundredths(re.search(r"vale (\S+) s", summary.inner_text())[1])
    use.click()
    expect(page.locator("#status")).to_contain_text("asa ideal no carro")
    wait_for_lap(page)
    gained = before - hundredths(text(page, "#lap-time"))
    assert gained > 0 and abs(gained - promised) < 15
    assert float(page.locator('[data-param="cl_a"]').input_value()) < 4.1
    expect(summary).to_contain_text("já é a ideal")
    expect(use).to_be_hidden()

    # Testar de novo não muda a resposta: as asas continuam contadas a partir da original.
    test.click()
    expect(test).to_be_enabled()
    expect(summary).to_contain_text("já é a ideal")
    page.locator("#wing-canvas").hover()
    expect(page.locator("#wing-tooltip")).to_contain_text("arrasto")

    # O resultado é deste carro nesta pista: some quando um dos dois muda.
    page.locator('[data-param="mass"]').fill("900")
    expect(result).to_be_hidden()
    choose(page, "#vehicle-select", "Kart")
    expect(page.locator("#wing")).to_be_hidden()


def test_editing_a_parameter_recalculates_and_explains_errors(page, errors):
    before = text(page, "#lap-time")
    mass = page.locator('[data-param="mass"]')
    mass.fill(str(1.5 * float(mass.input_value())))
    expect(page.locator("#lap-time")).not_to_have_text(before)
    wait_for_lap(page)
    # O pedido recusado aparece no console, e é o esperado.
    with page.expect_console_message(lambda message: "422" in message.text):
        mass.fill("0")
    expect(page.locator("#status")).to_have_class(re.compile("error"))
    assert "Massa" in text(page, "#status")
    assert all("422" in error for error in errors)
    errors.clear()


def test_points_can_be_added_dragged_and_removed(page):
    choose(page, "#track-select", "Norisring")
    points = page.locator("#stat-points")
    expect(points).to_have_text("24")

    before = text(page, "#lap-time")
    x, y = control_point(page, 6)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 6, y + 6, steps=4)
    page.mouse.up()
    expect(page.locator("#lap-time")).not_to_have_text(before)
    expect(points).to_have_text("24")

    x, y = control_point(page, 6)
    page.mouse.dblclick(x, y)
    expect(points).to_have_text("23")
    page.mouse.click(x, y)
    expect(points).to_have_text("24")
    page.mouse.wheel(0, -600)
    page.locator("#zoom-reset").click()
    wait_for_lap(page)


def shown_line(page):
    """O que o desfazer precisa trazer de volta: pontos, traçado, asa e comparação."""
    wait_for_lap(page)
    return page.evaluate("""() => ({
        points: state.controlPoints, lap: state.lap && state.lap.lap_time, line: state.trajectoryId,
        chosen: $("trajectory-select").value, name: $("trajectory-name").value,
        wing: [state.vehicle.cl_a, state.vehicle.cd_a, state.wingBase], car: $("vehicle-name").value,
        reference: $("reference-select").value, delta: $("lap-delta").textContent,
    })""")


def test_undo_and_redo_go_through_every_step(page):
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    undo, redo, status = page.locator("#undo"), page.locator("#redo"), page.locator("#status")
    expect(undo).to_be_disabled()
    steps, seen = [], [shown_line(page)]

    def step(name):
        steps.append(name)
        expect(undo).to_have_attribute("title", f"Desfazer: {name} (Ctrl+Z)")
        seen.append(shown_line(page))

    # Um arraste inteiro é um passo só, e um clique que não muda nada não é passo.
    x, y = control_point(page, 6)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.up()
    expect(undo).to_be_disabled()
    page.mouse.down()
    page.mouse.move(x + 5, y + 5, steps=5)
    page.mouse.up()
    step("mover ponto")
    removed = control_point(page, 12)
    page.mouse.dblclick(*removed)
    expect(page.locator("#stat-points")).to_have_text("23")
    step("remover ponto")
    page.mouse.click(*removed)
    expect(page.locator("#stat-points")).to_have_text("24")
    step("criar ponto")
    optimize(page)
    step("otimizar traçado")
    page.get_by_role("button", name="Testar asas").click()
    page.get_by_role("button", name="Usar esta asa").click()
    expect(status).to_contain_text("asa ideal no carro")
    step("usar a asa ideal")
    assert len({json.dumps(state) for state in seen}) == len(seen)

    for name, state in zip(reversed(steps), reversed(seen[:-1])):
        page.keyboard.press("Control+z")
        expect(status).to_have_text(f"desfeito: {name}")
        assert shown_line(page) == state, name
    expect(undo).to_be_disabled()
    for name, state in zip(steps, seen[1:]):
        page.keyboard.press("Control+y") if name != "criar ponto" else page.keyboard.press("Control+Shift+z")
        expect(status).to_have_text(f"refeito: {name}")
        assert shown_line(page) == state, name
    expect(redo).to_be_disabled()

    # Um passo novo depois de desfazer apaga o que havia para refazer.
    undo.click()
    expect(status).to_have_text("desfeito: usar a asa ideal")
    redo.click()
    expect(status).to_have_text("refeito: usar a asa ideal")
    undo.click()
    expect(redo).to_be_enabled()
    page.mouse.dblclick(*control_point(page, 3))
    expect(redo).to_be_disabled()


def test_undo_respects_what_changed_in_between(page):
    undo, status = page.locator("#undo"), page.locator("#status")
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    page.get_by_role("button", name="Testar asas").click()
    page.get_by_role("button", name="Usar esta asa").click()
    expect(status).to_contain_text("asa ideal no carro")
    wait_for_lap(page)

    # Outro carro foi escolhido: desfazer traz a linha de antes, e não a asa do primeiro.
    choose(page, "#vehicle-select", "GT (grip moderado)")
    page.keyboard.press("Control+z")
    expect(status).to_have_text("desfeito: usar a asa ideal")
    expect(page.locator("#stat-points")).to_have_text("24")
    assert page.locator('[data-param="cl_a"]').input_value() == "1.2"

    # Num campo de texto, Ctrl+Z é do campo.
    optimize(page)
    page.locator("#trajectory-name").press("Control+z")
    expect(page.locator("#stat-points")).not_to_have_text("24")
    expect(undo).to_be_enabled()

    # Outro traçado e outra pista começam sem histórico.
    page.select_option("#trajectory-select", "")
    expect(undo).to_be_disabled()
    choose(page, "#track-select", "Norisring")
    optimize(page)
    expect(undo).to_be_enabled()
    choose(page, "#track-select", "Spa")
    expect(undo).to_be_disabled()


def test_reload_brings_the_screen_back(page):
    choose(page, "#track-select", "Norisring")
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    page.locator('[data-param="mass"]').fill("790.5")
    optimize(page)
    page.mouse.dblclick(*control_point(page, 5))
    expect(page.locator("#lap-delta")).to_contain_text("vs referência")

    def screen():
        shown = shown_line(page)
        return shown, page.evaluate("[state.track.name, state.vehicle, driveView.camera, $('vehicle-unsaved').innerText]")

    # Primeiro com a linha de antes de otimizar como referência; depois com outro carro e o fantasma.
    before = screen()
    page.reload()
    assert screen() == before
    expect(page.locator("#undo")).to_be_disabled()
    choose(page, "#reference-select", "GT (grip moderado)")
    for _ in range(2):
        page.locator("#drive-camera").click()
    before = screen()
    assert before[1][2] == "ghost" and "Massa" in before[1][3]
    page.reload()
    wait_for_lap(page)
    page.wait_for_function("driveView.camera === 'ghost'")
    assert screen() == before


def test_a_new_map_forgets_the_points_of_the_old_one(page):
    page.mouse.dblclick(*control_point(page, 5))
    expect(page.locator("#stat-points")).to_have_text("23")
    page.evaluate("saveScreen()")
    page.reload()
    wait_for_lap(page)
    expect(page.locator("#stat-points")).to_have_text("23")
    # A pista mudou de comprimento desde então: vale o traçado salvo.
    page.evaluate("""() => {
        const screen = readScreen();
        screen.line.trackLength += 15;
        localStorage.setItem(SCREEN_KEY, JSON.stringify(screen));
        screenIsReady = false;
        clearTimeout(screenTimer);
    }""")
    page.reload()
    wait_for_lap(page)
    expect(page.locator("#stat-points")).to_have_text("24")


def test_never_remembers_a_track_that_is_still_loading(page):
    held = []
    page.route("**/api/trajectories*", held.append)
    page.select_option("#track-select", page.locator("#track-select option", has_text="Norisring").get_attribute("value"))
    # A pista já é a nova, e os pontos ainda são os da antiga.
    page.wait_for_function("state.track.name === 'Norisring'")
    page.evaluate("saveScreen()")
    assert page.evaluate("(readScreen() || {}).track") in ("Monza", None)
    held[0].continue_()
    page.unroute("**/api/trajectories*")
    page.wait_for_function("screenIsReady")
    page.evaluate("saveScreen()")
    assert page.evaluate("readScreen().track") == "Norisring"


def test_opens_normally_when_what_it_remembers_is_gone(page, app_url):
    def chosen():
        return [page.locator(f"{selector} option:checked").text_content() for selector in ("#track-select", "#vehicle-select")]

    default = chosen()
    assert "Monza" in default[0] and default[1] in {vehicle["name"] for vehicle in seed.VEHICLES}
    line_name = page.locator("#trajectory-name").input_value()
    page.fill("#vehicle-name", "carro que some")
    page.click("#save-vehicle")
    expect(page.locator("#status")).to_contain_text("salvo")
    page.fill("#trajectory-name", "linha que some")
    page.click("#save-trajectory")
    expect(page.locator("#status")).to_contain_text("salvo")
    choose(page, "#reference-select", "carro que some")
    page.mouse.dblclick(*control_point(page, 5))
    expect(page.locator("#stat-points")).to_have_text("23")
    vehicle, line = page.evaluate("[state.vehicle.id, state.trajectoryId]")
    # Excluídos em outra aba.
    assert page.request.delete(f"{app_url}/api/vehicles/{vehicle}").ok
    assert page.request.delete(f"{app_url}/api/trajectories/{line}").ok

    def opens_with_the_default():
        page.reload()
        wait_for_lap(page)
        assert chosen() == default
        assert page.locator("#trajectory-name").input_value() == line_name and text(page, "#stat-points") == "24"
        assert page.locator("#reference-select").input_value() == ""

    opens_with_the_default()
    # A página grava ao sair: o que está guardado é trocado na hora em que ela abre de novo.
    for broken in ("{", "null", '{"version": 1}', '{"version": 1, "track": "Monza", "vehicle": {}, "line": {}}', '{"version": 0}'):
        page.evaluate("(text) => { localStorage.setItem(SCREEN_KEY, text); screenIsReady = false; clearTimeout(screenTimer); }", broken)
        opens_with_the_default()


def test_says_what_is_not_saved_and_discards_it(page):
    vehicle, line = page.locator("#vehicle-unsaved"), page.locator("#line-unsaved")
    # Todo veículo e todo traçado, recém-escolhido, está como foi salvo.
    for name in ("Turismo (TCR)", "Kart", "Fórmula 1 2025"):
        choose(page, "#vehicle-select", name)
        expect(vehicle).to_be_hidden()
    expect(line).to_be_hidden()
    lap = text(page, "#lap-time")

    page.locator('[data-param="mass"]').fill("900")
    page.locator('[data-param="a_brake_cap"]').fill("")
    expect(vehicle).to_contain_text("Não salvo: Massa, Teto de freada.")
    vehicle.get_by_role("button").click()
    expect(vehicle).to_be_hidden()
    wait_for_lap(page)
    assert text(page, "#lap-time") == lap

    page.mouse.dblclick(*control_point(page, 5))
    expect(line).to_be_visible()
    line.get_by_role("button").click()
    expect(line).to_be_hidden()
    expect(page.locator("#stat-points")).to_have_text("24")
    page.keyboard.press("Control+z")
    expect(page.locator("#stat-points")).to_have_text("23")


def test_restarts_the_lap(page):
    choose(page, "#reference-select", "Kart")
    clock, since = page.locator("#drive-time"), page.locator("#drive-gap-since")
    page.locator("#speed-canvas").click(position=dict(x=400, y=80))
    expect(clock).not_to_have_text("0:00.00")
    expect(since).to_contain_text("desde o km")
    page.get_by_role("button", name="Reiniciar").click()
    expect(clock).to_have_text("0:00.00")
    expect(since).to_have_text("desde a largada")
    # Andando, ele recomeça e segue.
    page.locator("#drive-play").click()
    page.wait_for_function("driveView.clock > 1.5")
    page.get_by_role("button", name="Reiniciar").click()
    page.wait_for_function("driveView.clock > 0 && driveView.clock < 1")
    expect(page.locator("#drive-play")).to_contain_text("Pausar")
    page.locator("#drive-play").click()


def test_lines_are_saved_renamed_and_deleted(page):
    status, saved = page.locator("#status"), page.locator("#trajectory-select option")
    answers = []
    page.on("dialog", lambda dialog: dialog.accept() if answers.pop(0) else dialog.dismiss())
    before = saved.count()
    page.fill("#trajectory-name", "linha do teste")
    page.click("#save-trajectory")
    expect(status).to_have_text('traçado "linha do teste" salvo')
    expect(saved).to_have_count(before + 1)

    page.reload()
    wait_for_lap(page)
    choose(page, "#trajectory-select", "linha do teste")
    answers.append(False)  # mesmo nome: pergunta antes de substituir
    page.click("#save-trajectory")
    assert answers == [] and "salvo" not in text(page, "#status")

    page.fill("#trajectory-name", "outro nome")
    page.click("#rename-trajectory")
    expect(status).to_contain_text('renomeado para "outro nome"')
    answers.append(True)
    page.click("#delete-trajectory")
    expect(status).to_have_text('traçado "outro nome" excluído')
    expect(saved).to_have_count(before)


def test_vehicles_are_saved_renamed_and_deleted(page):
    status, name = page.locator("#status"), page.locator("#vehicle-name")
    mine = page.locator('#vehicle-select optgroup[label="Meus veículos"] option')
    param = lambda field: page.locator(f'[data-param="{field}"]')
    answers = []
    page.on("dialog", lambda dialog: dialog.accept() if answers.pop(0) else dialog.dismiss())
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    for button in ("#rename-vehicle", "#delete-vehicle"):
        expect(page.locator(button)).to_be_disabled()

    # Um original não é alterado: sem nome, ou com o nome dele, nada é salvo.
    param("mass").fill("790.5")
    param("power_kw").fill("483.4")
    page.click("#save-vehicle")
    expect(status).to_contain_text("digite um nome")
    name.fill("Fórmula 1 2025")
    page.click("#save-vehicle")
    expect(status).to_contain_text("é um veículo original")
    expect(mine).to_have_count(0)

    wait_for_lap(page)
    lap = text(page, "#lap-time")
    name.fill("F1 leve")
    page.click("#save-vehicle")
    expect(status).to_have_text('veículo "F1 leve" salvo')
    expect(mine).to_have_text(["F1 leve"])
    choose(page, "#vehicle-select", "Kart")
    page.reload()
    wait_for_lap(page)
    choose(page, "#vehicle-select", "F1 leve")
    assert text(page, "#lap-time") == lap
    assert (param("mass").input_value(), param("power_kw").input_value()) == ("790.5", "483.4")

    # Mesmo nome: pergunta antes de substituir.
    param("mass").fill("780")
    answers.append(False)
    page.click("#save-vehicle")
    assert answers == [] and "salvo" not in text(page, "#status")

    # Renomear não salva o que está em edição, nem o tira da tela.
    name.fill("F1 de teste")
    page.click("#rename-vehicle")
    expect(status).to_have_text('veículo "F1 leve" renomeado para "F1 de teste"')
    expect(mine).to_have_text(["F1 de teste"])
    assert param("mass").input_value() == "780"
    choose(page, "#vehicle-select", "Kart")
    choose(page, "#vehicle-select", "F1 de teste")
    assert param("mass").input_value() == "790.5"

    answers.append(True)
    page.click("#delete-vehicle")
    expect(status).to_have_text('veículo "F1 de teste" excluído')
    expect(mine).to_have_count(0)
    expect(name).to_have_value("")


def test_message_survives_a_lap_that_was_still_being_computed(page):
    page.fill("#vehicle-name", "carro do teste")
    held = []
    page.route("**/api/laptime", held.append)
    page.locator('[data-param="mass"]').fill("1234")  # um cálculo em andamento quando o carro é salvo
    page.wait_for_function("computing")
    page.click("#save-vehicle")
    expect(page.locator('#vehicle-select optgroup[label="Meus veículos"] option')).to_have_count(1)
    page.wait_for_function("pendingCompute")
    held[0].continue_()
    page.unroute("**/api/laptime")
    wait_for_lap(page)
    expect(page.locator("#status")).to_have_text('veículo "carro do teste" salvo')
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#delete-vehicle")
    expect(page.locator("#status")).to_contain_text("excluído")


def warn_while_computing(page, *changes):
    """Faz as mudanças com o servidor parado, pede para salvar sem dar um nome e só então solta as respostas."""
    held = []
    page.route("**/api/laptime", held.append)
    for change in changes:
        change()
    page.wait_for_function("(queued) => computing && pendingCompute === queued", arg=len(changes) > 1)
    page.click("#save-vehicle")
    expect(page.locator("#status")).to_contain_text("digite um nome")
    for route in held:
        route.continue_()
    page.unroute("**/api/laptime")
    wait_for_lap(page)
    page.wait_for_timeout(100)  # quem esperava a volta escreve depois dela
    return text(page, "#status")


def test_warning_survives_the_laps_asked_before_it(page):
    mass, power = page.locator('[data-param="mass"]'), page.locator('[data-param="power_kw"]')
    assert "digite um nome" in warn_while_computing(page, lambda: mass.fill("1234"))
    # A mudança seguinte já é outro assunto.
    mass.fill("1235")
    expect(page.locator("#status")).to_contain_text("recalculado em")
    assert "digite um nome" in warn_while_computing(page, lambda: mass.fill("1236"), lambda: power.fill("321"))


def test_warning_survives_the_messages_of_other_changes(page):
    lap, car = text(page, "#lap-time"), page.locator("#reference-select option", has_text="Kart").first.get_attribute("value")
    assert "digite um nome" in warn_while_computing(page, lambda: page.select_option("#surface-select", "wet"))
    assert text(page, "#lap-time") != lap
    mass = page.locator('[data-param="mass"]')
    assert "digite um nome" in warn_while_computing(page, lambda: mass.fill("1234"), lambda: page.select_option("#reference-select", car))
    expect(page.locator("#lap-delta")).to_contain_text("Kart")
    optimize(page)
    assert "digite um nome" in warn_while_computing(page, lambda: page.click("#undo"))


def test_error_of_a_value_already_corrected_is_not_shown(page, errors):
    mass = page.locator('[data-param="mass"]')
    assert "digite um nome" in warn_while_computing(page, lambda: mass.fill("0"), lambda: mass.fill("1234"))
    assert len(errors) == 1 and "422" in errors.pop()  # a massa zero, recusada pelo servidor


def test_saved_car_remembers_the_wing_it_came_from(page):
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    test, summary = page.get_by_role("button", name="Testar asas"), page.locator("#wing-summary")
    test.click()
    page.get_by_role("button", name="Usar esta asa").click()
    expect(page.locator("#status")).to_contain_text("asa ideal no carro")
    wait_for_lap(page)
    expect(page.locator("#vehicle-name")).to_have_value("Fórmula 1 2025 — Monza")
    page.click("#save-vehicle")
    expect(page.locator("#status")).to_contain_text("salvo")
    # Salvar não muda o carro: o resultado continua na tela.
    expect(summary).to_contain_text("já é a ideal")

    page.reload()
    wait_for_lap(page)
    choose(page, "#vehicle-select", "Fórmula 1 2025 — Monza")
    test.click()
    expect(summary).to_contain_text("já é a ideal")
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#delete-vehicle")
    expect(page.locator("#status")).to_contain_text("excluído")


def test_compares_with_the_pole(page):
    pole = page.locator("#reference-select option", has_text="pole de 2025")
    choose(page, "#track-select", "Norisring")
    assert pole.count() == 0
    choose(page, "#track-select", "Monza")
    assert pole.is_disabled() and "make poles" in pole.inner_text()

    choose(page, "#track-select", "Spa")
    choose(page, "#vehicle-select", "Kart")
    choose(page, "#reference-select", "pole de 2025")
    expect(page.locator("#lap-delta")).to_contain_text("vs pole de 2025")
    assert page.locator("#pole-hint").is_visible() and page.locator("#delta-canvas").is_visible()
    assert sum(sector_column(page, 3)) == hundredths(text(page, "#lap-delta")) > 0
    # O fantasma da pole é um Fórmula 1, e não o kart escolhido.
    assert page.evaluate("driveView.ghost.car.body !== driveView.driver.car.body")

    choose(page, "#track-select", "Norisring")
    assert text(page, "#lap-delta") == "" and not page.locator("#delta-canvas").is_visible()


def test_compares_with_another_car(page):
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    optimize(page)
    own = hundredths(text(page, "#lap-time"))
    choose(page, "#reference-select", "GT (grip moderado)")
    expect(page.locator("#lap-delta")).to_contain_text("vs GT (grip moderado)")
    gap = hundredths(text(page, "#lap-delta"))
    assert gap < 0 and sum(sector_column(page, 3)) == gap
    summary = page.locator("#delta-summary")
    expect(summary).to_contain_text(re.compile(r"Velocidade máxima: 3\d\d km/h, contra 2\d\d"))
    expect(summary).not_to_contain_text("melhor traçado")  # os dois já estão otimizados
    assert page.evaluate("driveView.ghost.car.body !== driveView.driver.car.body")

    # É o tempo que o GT faz quando é ele o carro da tela. Contra si mesmo, a diferença é zero.
    choose(page, "#vehicle-select", "GT (grip moderado)")
    expect(summary).to_contain_text("usa o melhor traçado para ele")
    optimize(page)
    assert hundredths(text(page, "#lap-time")) == own - gap
    assert text(page, "#lap-delta").startswith("0 s vs GT (grip moderado) (salvo)")
    # Editado no painel, ele é comparado com o que está salvo.
    page.locator('[data-param="mass"]').fill("1400")
    expect(page.locator("#lap-delta")).to_contain_text(re.compile(r"^\+\d"))

    # O carro continua como referência na pista seguinte, no traçado dela.
    choose(page, "#track-select", "Norisring")
    expect(page.locator("#lap-delta")).to_contain_text("vs GT (grip moderado)")
    assert abs(hundredths(text(page, "#lap-delta"))) < 1500


def test_rain_changes_everything_that_depends_on_grip(page):
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    optimize(page)
    page.locator("#compute-ranking").click()
    page.locator("#ranking-rows tr:not(.missing)").first.wait_for()
    page.get_by_role("button", name="Testar asas").click()
    expect(page.locator("#wing-result")).to_be_visible()
    dry, grip = hundredths(text(page, "#lap-time")), text(page, "#stat-grip")
    note, reference = page.locator("#surface-note"), page.locator("#reference-select")
    expect(note).to_be_hidden()
    assert "pista seca" not in reference.inner_text()

    choose(page, "#surface-select", "Molhada")
    expect(page.locator("#status")).to_contain_text("otimize de novo")
    expect(note).to_contain_text("de grip")
    assert text(page, "#stat-grip") != grip
    assert page.evaluate("driveView.renderer.wetness") == 1
    # A tabela e a asa eram da pista seca.
    expect(page.locator("#ranking-result")).to_be_hidden()
    expect(page.locator("#wing-result")).to_be_hidden()
    expect(page.locator("#sectors")).to_contain_text("pole seca")
    old_line = hundredths(text(page, "#lap-time"))
    assert old_line > 1.1 * dry
    optimize(page)
    wet = hundredths(text(page, "#lap-time"))
    assert wet < old_line
    expect(page.locator("#trajectory-name")).to_have_value("Monza — Fórmula 1 2025 (molhada)")

    # O mesmo carro na pista seca: a diferença é o que a chuva custa.
    choose(page, "#reference-select", "este carro na pista seca")
    expect(page.locator("#lap-delta")).to_contain_text("vs pista seca")
    assert abs(hundredths(text(page, "#lap-delta")) - (wet - dry)) <= 1
    summary = page.locator("#delta-summary")
    expect(summary).to_contain_text("Na curva mais lenta")
    expect(summary).not_to_contain_text("melhor traçado")
    # A referência acompanha o carro do painel.
    page.locator('[data-param="mass"]').fill("900")
    page.wait_for_function("(lap) => state.reference.lap && state.reference.lap.lap_time > lap", arg=dry / 100 + 0.5)
    expect(summary).to_contain_text("Na pista seca, o carro usa o melhor traçado para ela")
    page.locator("#discard-vehicle").click()

    choose(page, "#surface-select", "Úmida")
    damp = hundredths(text(page, "#lap-time"))
    assert dry < damp < wet
    wait_for_lap(page)
    page.evaluate("saveScreen()")
    page.reload()
    wait_for_lap(page)
    assert page.locator("#surface-select").input_value() == "damp"
    assert hundredths(text(page, "#lap-time")) == damp
    expect(page.locator("#lap-delta")).to_contain_text("vs pista seca")

    # De volta ao seco, a opção some, e a volta é a de antes.
    choose(page, "#surface-select", "Seca")
    assert "pista seca" not in reference.inner_text() and reference.input_value() == ""
    expect(note).to_be_hidden()
    assert text(page, "#stat-grip") == grip


def test_a_line_for_another_condition_is_not_used(page):
    held = []
    page.route("**/api/optimize", held.append)
    before = page.evaluate("state.controlPoints")
    page.get_by_role("button", name="Otimizar traçado").click()
    page.wait_for_function("$('optimize').disabled")
    choose(page, "#surface-select", "Molhada")
    lap = text(page, "#lap-time")
    held[0].continue_()
    page.unroute("**/api/optimize")
    expect(page.locator("#status")).to_contain_text("mudou durante a otimização")
    expect(page.locator("#optimize")).to_be_enabled()
    assert page.evaluate("state.controlPoints") == before and text(page, "#lap-time") == lap
    expect(page.locator("#undo")).to_be_disabled()


def hold_first(page, path):
    """Prende só o primeiro pedido, para a resposta dele chegar depois das outras."""
    held = []
    page.route(path, lambda route: route.continue_() if held else held.append(route))
    return held


def let_go(page, held):
    held[0].continue_()
    page.wait_for_function("!computing && !pendingCompute")


def test_a_late_lap_does_not_replace_the_optimized_one(page):
    # Outro carro é escolhido para comparar durante a otimização: a volta pedida aí ainda é a da linha antiga.
    optimizing, late = hold_first(page, "**/api/optimize"), hold_first(page, "**/api/laptime")
    page.get_by_role("button", name="Otimizar traçado").click()
    page.wait_for_function("$('optimize').disabled")
    page.select_option("#reference-select", page.locator("#reference-select option", has_text="Kart").first.get_attribute("value"))
    page.wait_for_function("computing")
    optimizing[0].continue_()
    expect(page.locator("#status")).to_contain_text("traçado otimizado")
    optimized = text(page, "#lap-time")
    let_go(page, late)
    assert text(page, "#lap-time") == optimized and optimized in text(page, "#status")
    expect(page.locator("#lap-delta")).to_contain_text("Kart")


def test_the_gain_of_optimizing_is_for_the_car_on_screen(page):
    late = hold_first(page, "**/api/laptime")
    page.locator('[data-param="mass"]').fill("900")
    page.wait_for_function("computing")
    page.get_by_role("button", name="Otimizar traçado").click()
    let_go(page, late)
    expect(page.locator("#status")).to_contain_text("traçado otimizado")
    wait_for_lap(page)
    # A comparação refaz a linha anterior com o carro de agora: as duas contas são a mesma.
    gain = text(page, "#lap-delta").removesuffix(" vs referência")
    assert gain.startswith("−") and f"({gain} vs linha anterior)" in text(page, "#status")


def test_a_late_lap_does_not_appear_without_a_line(page):
    late = hold_first(page, "**/api/laptime")
    page.locator('[data-param="mass"]').fill("900")
    page.wait_for_function("computing")
    page.select_option("#trajectory-select", "")
    expect(page.locator("#lap-time")).to_have_text("—")
    let_go(page, late)
    page.wait_for_timeout(100)
    assert text(page, "#lap-time") == "—"


def test_the_time_follows_a_point_that_is_still_moving(page):
    before, held = text(page, "#lap-time"), []
    page.route("**/api/laptime", held.append)
    x, y = control_point(page, 6)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 6, y + 6)
    page.wait_for_function("computing")
    page.wait_for_timeout(60)  # a página espera 50 ms entre um pedido e outro
    page.mouse.move(x + 9, y + 9)
    page.wait_for_function("pendingCompute")
    # A primeira resposta já é de um lugar antigo, mas é a mais nova que existe.
    held[0].continue_()
    expect(page.locator("#lap-time")).not_to_have_text(before)
    page.unroute("**/api/laptime")
    page.mouse.up()
    wait_for_lap(page)


@pytest.mark.parametrize("path", [re.compile(r"/api/tracks/\d+$"), re.compile(r"/api/trajectories\?track_id=")], ids=["track", "lines"])
def test_the_last_track_chosen_is_the_one_on_screen(page, path):
    shown = lambda: page.evaluate("[state.track.name, state.trajectories, state.controlPoints, $('lap-time').textContent]")
    spa = page.locator("#track-select option", has_text="Spa").get_attribute("value")
    late = hold_first(page, path)
    with page.expect_request(path):
        page.select_option("#track-select", spa)
    choose(page, "#track-select", "Norisring")
    before = shown()
    assert before[0] == "Norisring" and len(before[2]) == 24
    with page.expect_response(path):
        late[0].continue_()
    page.wait_for_timeout(200)  # o que a resposta atrasada ainda pediria
    page.wait_for_function("!computing && !pendingCompute")
    assert shown() == before


def test_no_lap_until_the_lines_of_the_new_track_arrive(page):
    path, held = re.compile(r"/api/trajectories\?track_id="), []
    page.route(path, held.append)
    for name in ("Spa", "Norisring"):
        with page.expect_request(path):
            page.select_option("#track-select", page.locator("#track-select option", has_text=name).get_attribute("value"))
    # Só chegam os traçados da primeira: os pontos que estão na página são de outra pista.
    with page.expect_response(path):
        held[0].continue_()
    page.wait_for_timeout(200)
    assert text(page, "#lap-time") == "—" and not page.evaluate("screenIsReady || computing")
    held[1].continue_()
    page.unroute(path)
    wait_for_lap(page)
    expect(page.locator("#stat-points")).to_have_text("24")


def test_track_can_change_while_the_other_car_is_optimized(page):
    def held(path):
        requests = []
        page.route(path, requests.append)
        return requests

    option = lambda selector, label: page.locator(f"{selector} option", has_text=label).first.get_attribute("value")
    optimizing = held("**/api/optimize")
    page.select_option("#reference-select", option("#reference-select", "GT (grip moderado)"))
    expect(page.locator("#status")).to_contain_text("otimizando o traçado de")
    page.select_option("#track-select", option("#track-select", "Norisring"))
    expect(page.locator("#lap-time")).to_have_text("—")
    laps = held("**/api/laptime")
    page.unroute("**/api/optimize")
    with page.expect_request("**/api/laptime"):
        optimizing[0].continue_()
    # A volta que chegou é a da pista anterior: ela não aparece nem por um instante.
    assert text(page, "#lap-time") == "—"
    laps[0].continue_()
    page.unroute("**/api/laptime")
    wait_for_lap(page)
    expect(page.locator("#lap-delta")).to_contain_text("vs GT (grip moderado)")
    assert page.evaluate("[state.lap, state.reference.lap].every((lap) => Math.abs(lap.length - state.track.length) < 60)")


def test_a_saved_car_as_reference_follows_what_happens_to_it(page):
    page.on("dialog", lambda dialog: dialog.accept())
    status, delta = page.locator("#status"), page.locator("#lap-delta")
    choose(page, "#vehicle-select", "Kart")
    page.fill("#vehicle-name", "kart <b>leve</b> & bom")
    page.click("#save-vehicle")
    expect(status).to_contain_text("salvo")
    choose(page, "#reference-select", "kart <b>leve")
    expect(delta).to_contain_text("vs kart <b>leve</b> & bom")
    page.locator("#speed-canvas").hover(position=dict(x=400, y=80))
    expect(page.locator("#chart-tooltip")).to_contain_text("kart <b>leve</b> & bom")
    before = delta.inner_text()

    page.locator('[data-param="mass"]').fill("300")
    expect(delta).not_to_have_text(before)
    page.click("#save-vehicle")
    expect(status).to_contain_text("salvo")
    # Salvo mais pesado, ele volta a ser a própria referência: só o traçado difere.
    slower = hundredths(delta.inner_text())
    page.fill("#vehicle-name", "kart pesado")
    page.click("#rename-vehicle")
    expect(delta).to_contain_text("vs kart pesado")
    assert hundredths(delta.inner_text()) == slower
    page.click("#delete-vehicle")
    expect(status).to_contain_text("excluído")
    expect(delta).to_have_text("")
    assert page.locator("#reference-select").input_value() == ""


def test_race_strategy_follows_the_wear(page):
    rows, summary, wear = page.locator("#strategy-rows tr"), page.locator("#strategy-summary"), page.locator("#race-wear")
    best = lambda: text(page, "#strategy-rows .best td:first-child")
    assert page.locator("#race-laps").input_value() == "53"  # Monza
    lap = page.evaluate("state.lap.lap_time")

    # Um ano medido põe o desgaste dele.
    page.locator("#wear-measured button", has_text="2025").click()
    assert float(wear.input_value()) == page.evaluate("state.track.race.wear['2025']")
    assert best() == "1"
    expect(rows.first).to_contain_text("27")
    page.evaluate("(value) => { $('race-wear').value = value; $('race-wear').dispatchEvent(new Event('input')); }", "0.2")
    assert best() == "2" and "chosen" in page.locator("#wear-ranges span").nth(1).get_attribute("class")
    expect(summary).to_contain_text("O mais rápido é fazer 2 paradas")
    # 53 voltas mais o tempo das paradas e do pneu.
    hours, minutes, seconds = map(int, text(page, "#strategy-rows .best td:nth-child(3)").split(":"))
    assert 3600 * hours + 60 * minutes + seconds == pytest.approx(53 * lap + 2 * 25.4 + 0.2 * (2 * 153 + 136), abs=1)

    # Um valor inválido no meio da digitação não estraga nada; sem parada obrigatória e sem desgaste, não se para.
    page.locator("#race-laps").fill("")
    page.locator("#race-laps").fill("1")
    assert best() == "2"
    page.locator("#race-stops").fill("0")
    page.evaluate("(value) => { $('race-wear').value = value; $('race-wear').dispatchEvent(new Event('input')); }", "0")
    expect(summary).to_contain_text("Não parar é o mais rápido")
    page.locator("#race-laps").fill("40")

    # A página lembra; outra pista começa com os números dela.
    page.reload()
    wait_for_lap(page)
    assert [page.locator(f"#race-{name}").input_value() for name in ("laps", "stops", "wear")] == ["40", "0", "0"]
    choose(page, "#track-select", "Norisring")
    expect(page.locator("#wear-measured")).to_contain_text("não foi medido")
    assert page.locator("#race-stops").input_value() == "1" and int(page.locator("#race-laps").input_value()) > 100
    page.locator("#race-laps").fill("5")
    page.locator("#race-stops").fill("7")
    expect(summary).to_contain_text("Não cabem tantas paradas")
    page.locator("#trajectory-select").select_option("")
    expect(page.locator("#strategy")).to_be_hidden()


def test_ranks_every_car_on_the_track(page):
    page.on("dialog", lambda dialog: dialog.accept())
    rows, button = page.locator("#ranking-rows tr"), page.locator("#compute-ranking")
    cells = lambda column: page.locator(f"#ranking-rows td:nth-child({column})").all_inner_texts()
    choose(page, "#track-select", "Norisring")
    expect(page.locator("#ranking-result")).to_be_hidden()
    requests = []
    page.on("request", lambda request: "/api/optimize" in request.url and requests.append(request))
    button.click()
    expect(button).to_contain_text(re.compile(r"Calculando \d+ de 13"))
    expect(rows).to_have_count(13)
    expect(button).to_be_hidden(timeout=60_000)

    # Em ordem, e com a diferença para o primeiro.
    times = [hundredths(lap) for lap in cells(3)]
    assert times == sorted(times) and cells(1) == [str(k) for k in range(1, 14)]
    assert cells(4)[0] == "—" and all(abs(hundredths(gap) - (lap - times[0])) <= 1 for gap, lap in zip(cells(4)[1:], times[1:]))
    assert "Kart" in cells(2)[-1] or "Hatch" in cells(2)[-1]
    assert len(requests) == 13

    # O tempo é o mesmo que o carro faz ao ser otimizado, e clicar nele o põe na comparação.
    choose(page, "#vehicle-select", "IndyCar")
    optimize(page)
    row = rows.filter(has_text="IndyCar")
    assert row.locator("td").nth(2).inner_text() == text(page, "#lap-time")
    expect(row).to_contain_text("no painel")
    second = rows.nth(1)
    second.click()
    expect(second).to_contain_text("em comparação")
    expect(page.locator("#lap-delta")).to_contain_text("vs " + second.get_by_role("button").inner_text())
    assert len(requests) == 14  # só a do IndyCar: a da comparação já estava pronta

    # Um carro salvo depois entra na tabela; alterado, perde o tempo antigo.
    page.locator('[data-param="mass"]').fill("500")
    page.fill("#vehicle-name", "Indy leve")
    page.click("#save-vehicle")
    expect(rows).to_have_count(14)
    mine = rows.filter(has_text="Indy leve")
    expect(mine).to_contain_text("—")
    button.click()
    expect(button).to_be_hidden()
    assert hundredths(mine.locator("td").nth(2).inner_text()) < hundredths(row.locator("td").nth(2).inner_text())
    page.click("#delete-vehicle")
    expect(rows).to_have_count(13)


def test_a_lap_asked_twice_is_computed_once(page):
    held = []
    page.route("**/api/optimize", held.append)
    asked = lambda: [route.request.post_data_json["vehicle"]["name"] for route in held]
    page.locator("#compute-ranking").click()
    page.wait_for_function("lapRequests.size === 1")
    # A comparação quer o mesmo carro que a tabela está calculando.
    name = page.evaluate("state.vehicles[0].name")
    page.locator("#reference-select").select_option(label=name)
    expect(page.locator("#status")).to_contain_text("otimizando o traçado de")
    assert asked() == [name]
    held[0].continue_()
    expect(page.locator("#lap-delta")).to_contain_text(f"vs {name}")
    page.wait_for_function("lapRequests.size === 1")
    assert asked().count(name) == 1


def test_ranking_stops_with_the_track_and_survives_an_error(page, errors):
    rows, button = page.locator("#ranking-rows tr"), page.locator("#compute-ranking")
    held = []
    page.route("**/api/optimize", held.append)
    button.click()
    page.wait_for_function("lapRequests.size === 1")
    choose(page, "#track-select", "Norisring")
    expect(page.locator("#ranking-result")).to_be_hidden()
    expect(button).to_be_enabled()
    held[0].continue_()
    page.wait_for_function("lapRequests.size === 0")
    page.unroute("**/api/optimize")
    assert len(held) == 1  # os outros 12 nem foram pedidos

    # Um carro que o servidor recusa não impede os outros.
    refused = []
    def refuse_the_kart(route):
        if "Kart" in route.request.post_data_json["vehicle"]["name"]:
            refused.append(route)
            route.fulfill(status=422, json={"detail": "carro impossível"})
        else:
            route.continue_()
    page.route("**/api/optimize", refuse_the_kart)
    button.click()
    expect(button).to_have_text("Calcular tempos", timeout=60_000)
    kart = rows.filter(has_text="Kart")
    expect(kart).to_contain_text("erro")
    expect(kart).to_have_attribute("title", "carro impossível")
    assert page.locator("#ranking-rows tr:not(.missing)").count() == 12 and len(refused) == 1
    page.unroute("**/api/optimize")
    button.click()
    expect(button).to_be_hidden()
    expect(rows.locator("td:first-child").last).to_have_text("13")
    errors.clear()


def test_charts_and_sectors_move_the_car(page):
    clock = page.locator("#drive-time")
    expect(clock).to_have_text("0:00.00")
    chart = page.locator("#speed-canvas")
    chart.hover(position=dict(x=400, y=80))
    expect(page.locator("#chart-tooltip")).to_contain_text("km/h")
    chart.click(position=dict(x=400, y=80))
    expect(clock).not_to_have_text("0:00.00")

    first_sector = sector_column(page, 2)[0]
    page.locator("#sectors button").nth(1).click()
    # O painel só muda no quadro seguinte.
    page.wait_for_function("""driveView.together === state.track.sector_starts[1]
        && $("drive-time").textContent === formatLapTime(driveView.clock)""")
    # A linha de chegada fica um pouco antes do início do mapa, onde o relógio começa.
    assert 0 <= first_sector - hundredths(clock.inner_text()) < 100

    camera = page.locator("#drive-camera")
    before = camera.inner_text()
    camera.click()
    expect(camera).not_to_have_text(before)
    stopped = clock.inner_text()
    page.locator("#drive-play").click()
    expect(clock).not_to_have_text(stopped)
    page.locator("#drive-play").click()


class Fingers:
    """Dedos na tela, com a rolagem e os gestos do próprio navegador. O Playwright só dá toques."""

    def __init__(self, page):
        self.page = page
        self.session = page.context.new_cdp_session(page)

    def send(self, kind, *spots):
        touches = [dict(x=x, y=y, id=finger) for finger, (x, y) in enumerate(spots)]
        self.session.send("Input.dispatchTouchEvent", dict(type=kind, touchPoints=touches))

    def slide(self, start, end, hold=0):
        """De `start` a `end`, um lugar por dedo, depois de `hold` ms parado."""
        for count in range(1, len(start) + 1):
            self.send("touchStart", *start[:count])
        self.page.wait_for_timeout(hold)
        for step in range(1, 9):
            self.send("touchMove", *[(a + (c - a) * step / 8, b + (d - b) * step / 8) for (a, b), (c, d) in zip(start, end)])
            self.page.wait_for_timeout(16)
        self.send("touchEnd")

    def tap(self, spot):
        self.page.touchscreen.tap(*spot)


def points_of(page):
    return page.evaluate("state.controlPoints")


def between_points(page, index):
    """O meio da pista entre um ponto de controle e o seguinte."""
    x, y = page.evaluate("""(i) => {
        const t = state.track, [a, b] = [state.controlPoints[i], state.controlPoints[i + 1]];
        const k = trackIndexAtS((a.s + b.s) / 2);
        return toScreen(t.x[k], t.y[k]);
    }""", index)
    box = page.locator("#track-canvas").bounding_box()
    return box["x"] + x, box["y"] + y


@on_device(390, 844)
def test_swiping_over_the_map_scrolls_the_page(page):
    fingers, before = Fingers(page), points_of(page)
    x, y = control_point(page, 5)
    fingers.slide([(x, y)], [(x, y - 150)])
    page.wait_for_function("scrollY > 60")
    assert points_of(page) == before
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#picked-point")).to_be_hidden()


@on_device(390, 844)
def test_points_move_with_a_finger(page):
    fingers, before = Fingers(page), points_of(page)
    first = text(page, "#lap-time")
    x, y = control_point(page, 5)
    fingers.slide([(x, y)], [(x + 20, y + 25)], hold=350)
    expect(page.locator("#undo")).to_be_enabled()
    wait_for_lap(page)
    moved = points_of(page)
    assert [i for i, (a, b) in enumerate(zip(before, moved)) if a != b] == [5]
    assert page.evaluate("scrollY") == 0
    assert text(page, "#lap-time") != first

    # O ponto continua escolhido e agora sai com o dedo, sem esperar.
    expect(page.locator("#picked-point")).to_be_visible()
    x, y = control_point(page, 5)
    fingers.slide([(x, y)], [(x - 20, y - 25)])
    page.wait_for_function("state.done.length === 2")
    assert points_of(page)[5] != moved[5]
    assert page.evaluate("scrollY") == 0
    page.locator("#undo").tap()
    page.wait_for_function("state.done.length === 1")
    page.locator("#undo").tap()
    wait_for_lap(page)
    assert points_of(page) == before
    expect(page.locator("#picked-point")).to_be_hidden()


@on_device(390, 844)
def test_a_tap_creates_picks_and_removes_points(page):
    fingers, points, picked = Fingers(page), page.locator("#stat-points"), page.locator("#picked-point")
    expect(points).to_have_text("24")
    page.locator("#zoom-in").tap()
    x, y = between_points(page, 12)
    fingers.tap((x, y))
    expect(points).to_have_text("25")
    expect(picked).to_be_visible()
    # Tocar de novo larga o ponto. O toque não vira clique do mouse: dois seguidos o removeriam.
    page.evaluate("window.clicks = 0; trackCanvas.addEventListener('click', () => { clicks += 1; })")
    fingers.tap((x, y))
    expect(picked).to_be_hidden()
    fingers.tap((x, y))
    expect(picked).to_be_visible()
    expect(points).to_have_text("25")
    assert page.evaluate("clicks") == 0
    # Segurar um ponto e soltar sem arrastar também o escolhe, e não muda nada.
    x, y = control_point(page, 14)
    fingers.send("touchStart", (x, y))
    page.wait_for_function("state.drag === 14")
    fingers.send("touchEnd")
    page.wait_for_function("state.drag === null && pickedIndex() === 14")
    assert page.evaluate("state.done.length") == 1
    page.locator("#remove-point").tap()
    expect(points).to_have_text("24")
    expect(picked).to_be_hidden()
    assert page.evaluate("state.done.map((step) => step.name)") == ["criar ponto", "remover ponto"]
    wait_for_lap(page)


@on_device(390, 844)
def test_two_fingers_zoom_and_move_the_map(page):
    fingers, before = Fingers(page), points_of(page)
    # O primeiro dedo cai num ponto e chega a pegá-lo: com o segundo, o gesto vira pinça.
    x, y = control_point(page, 5)
    where = page.evaluate("([x, y]) => toWorld(x - trackCanvas.getBoundingClientRect().x, y - trackCanvas.getBoundingClientRect().y)", [x, y + 20])
    fingers.send("touchStart", (x, y))
    page.wait_for_function("state.drag === 5")
    fingers.send("touchMove", (x, y + 20))
    page.wait_for_function("state.controlPoints[5].s !== %r || state.controlPoints[5].alpha !== %r" % (before[5]["s"], before[5]["alpha"]))
    fingers.send("touchStart", (x, y + 20), (x + 40, y + 20))
    fingers.send("touchMove", (x - 20, y + 20), (x + 60, y + 20))
    fingers.send("touchEnd")
    assert page.evaluate("view.scale / view.fitScale") == pytest.approx(2.0, rel=0.02)
    assert points_of(page) == before
    # O meio dos dedos não saiu do lugar: o que estava em x + 20 continua lá.
    box = page.locator("#track-canvas").bounding_box()
    middle = page.evaluate("([x, y]) => toWorld(x, y)", [x + 20 - box["x"], y + 20 - box["y"]])
    scale = page.evaluate("view.fitScale")
    assert middle[0] == pytest.approx(where[0] + 20 / scale, abs=1 / scale)

    view = page.evaluate("({...view})")
    fingers.slide([(150, 300), (250, 300)], [(180, 260), (280, 260)])
    after = page.evaluate("({...view})")
    assert (after["ox"] - view["ox"], after["oy"] - view["oy"]) == pytest.approx((30, -40), abs=1)
    assert after["scale"] == pytest.approx(view["scale"], rel=0.01)
    assert page.evaluate("scrollY") == 0
    assert points_of(page) == before

    # A barra de endereço some, a janela muda de altura, e a aproximação continua.
    page.evaluate("window.dispatchEvent(new Event('resize'))")
    assert page.evaluate("view.scale") == after["scale"]
    page.set_viewport_size(dict(width=844, height=390))
    page.wait_for_function("view.width === trackCanvas.clientWidth && view.scale === view.fitScale")


@on_device(390, 844)
def test_a_finger_reads_the_chart(page):
    fingers, chart = Fingers(page), page.locator("#speed-canvas")
    chart.scroll_into_view_if_needed()
    box = chart.bounding_box()
    y = box["y"] + 80
    fingers.send("touchStart", (box["x"] + 100, y))
    fingers.send("touchMove", (box["x"] + 200, y))
    tooltip = page.locator("#chart-tooltip")
    expect(tooltip).to_contain_text("km/h")
    # Acima do dedo, e dentro da tela.
    shown = tooltip.bounding_box()
    assert shown["y"] + shown["height"] < y and shown["x"] >= 0 and shown["x"] + shown["width"] <= 390
    # Se o dedo sai em movimento, o navegador gasta o próximo toque para parar a rolagem.
    page.wait_for_timeout(250)
    fingers.send("touchEnd")
    expect(tooltip).to_be_hidden()
    clock = page.evaluate("driveView.clock")
    fingers.tap((box["x"] + 200, y))
    page.wait_for_function("(clock) => driveView.clock !== clock", arg=clock)


@on_device(390, 844)
def test_scrolling_from_the_wear_slider_keeps_its_value(page):
    fingers, slider = Fingers(page), page.locator("#race-wear")
    page.evaluate("$('race-wear').scrollIntoView({ block: 'center' })")
    shown = lambda: (slider.input_value(), page.evaluate("String(state.race.wear)"), text(page, "#strategy-summary"))
    before, top, box = shown(), page.evaluate("scrollY"), slider.bounding_box()
    # O navegador leva o controle para baixo do dedo no primeiro toque, antes de saber que é uma rolagem.
    x, y = box["x"] + 0.9 * box["width"], box["y"] + box["height"] / 2
    fingers.slide([(x, y)], [(x, y - 200)])
    page.wait_for_function("(top) => scrollY > top + 60", arg=top)
    assert shown() == before
    # De lado, o dedo muda o desgaste.
    page.evaluate("$('race-wear').scrollIntoView({ block: 'center' })")
    box = slider.bounding_box()
    y = box["y"] + box["height"] / 2
    fingers.slide([(box["x"] + 0.4 * box["width"], y)], [(box["x"] + 0.8 * box["width"], y)])
    assert float(slider.input_value()) == pytest.approx(0.16, abs=0.01)
    assert shown() != before


@on_device(390, 844)
def test_hints_speak_of_touching(page):
    expect(page.get_by_text("Toque", exact=True).first).to_be_visible()
    assert page.locator(".for-mouse >> visible=true").count() == 0
    # Também nas dicas que só aparecem depois, como a da tabela de tempos.
    hints = page.evaluate("""[...document.querySelectorAll("main p:not(.for-mouse)")].map((hint) => {
        const shown = hint.cloneNode(true);
        shown.querySelectorAll(".for-mouse").forEach((element) => element.remove());
        return shown.textContent;
    }).join(" ")""")
    assert "Toque em um veículo" in hints and "clique" not in hints.lower()


def test_fits_the_screen_of_phones_and_tablets(page):
    choose(page, "#vehicle-select", "Fórmula 1 2025")
    choose(page, "#reference-select", "Protótipo LMP")
    page.locator("#compute-ranking").click()
    page.wait_for_function("$('compute-ranking').hidden", timeout=60_000)
    # Cada sistema tem a sua letra. Com uma larga, cabe com as outras também.
    page.add_style_tag(content="body { font-family: Verdana, 'DejaVu Sans', sans-serif; }")
    for width in (340, 390, 800, 1024, 1280):
        page.set_viewport_size(dict(width=width, height=900))
        page.wait_for_function("view.width === trackCanvas.clientWidth")
        layout = page.evaluate("""() => {
            const box = (id) => $(id).getBoundingClientRect();
            const over = [...document.querySelectorAll("body *")].filter((e) => e.offsetParent && e.getBoundingClientRect().right > innerWidth + 0.5);
            return { page: document.documentElement.scrollWidth, over: over.map((e) => e.id || e.className || e.tagName), map: box("track-canvas").width,
                     tops: ["track-canvas", "drive-canvas", "track-select", "speed-canvas", "ranking"].map((id) => box(id).top) };
        }""")
        assert layout["over"] == [] and layout["page"] <= width, width
        if width <= 900:
            # O cabeçalho fica sempre à vista: não pode cobrir o mapa.
            assert page.locator("header").bounding_box()["height"] < 80
            assert layout["map"] > 0.9 * width
            assert layout["tops"] == sorted(layout["tops"])
        else:
            assert layout["map"] > 400


@on_device(390, 844)
def test_map_buttons_and_credit_never_cover_the_track(page):
    credit = page.get_by_role("link", name="© OpenStreetMap")
    expect(credit).to_have_attribute("href", "https://www.openstreetmap.org/copyright")
    for width, height in ((390, 844), (1280, 800)):
        page.set_viewport_size(dict(width=width, height=height))
        page.wait_for_function("view.width === trackCanvas.clientWidth")
        for track in ("Monza", "Norisring", "Spa"):
            choose(page, "#track-select", track)
            covered = page.evaluate("""() => {
                const map = trackCanvas.getBoundingClientRect();
                const boxes = [...document.querySelectorAll(".zoom-controls, .map-credit")].map((element) => element.getBoundingClientRect());
                return state.track.x.filter((x, i) => {
                    const [px, py] = toScreen(x, state.track.y[i]);
                    return boxes.some((box) => px + map.left > box.left && px + map.left < box.right && py + map.top > box.top && py + map.top < box.bottom);
                }).length;
            }""")
            assert covered == 0, (track, width)
        expect(credit).to_be_visible()
