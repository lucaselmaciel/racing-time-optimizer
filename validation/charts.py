"""Gráficos do relatório em SVG, sem dependência de biblioteca de gráficos."""
from __future__ import annotations

import numpy as np

# Cada veículo mantém a sua cor nos dois gráficos; a volta real é neutra.
_REAL, _CALIBRATED, _GENERIC = "#666666", "#257de0", "#f47230"
_TEXT, _MUTED, _GRID, _SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"


def _text(x: float, y: float, text: str, anchor: str = "start", color: str = _MUTED, size: int = 12, extra: str = "") -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" fill="{color}" font-size="{size}" {extra}>{text}</text>'


def _svg(width: int, height: int, title: str, body: list[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-label="{title}" font-family="system-ui, sans-serif">\n'
        f'<rect width="{width}" height="{height}" fill="{_SURFACE}"/>\n'
        + _text(16, 26, title, color=_TEXT, size=15, extra='font-weight="600"')
        + "\n" + "\n".join(body) + "\n</svg>\n"
    )


def _legend(entries: list[tuple[str, str]], y: float) -> list[str]:
    body, x = [], 16.0
    for color, label in entries:
        body.append(f'<path d="M{x:.0f} {y:.0f}h16" stroke="{color}" stroke-width="3"/>')
        body.append(_text(x + 22, y + 4, label))
        x += 48 + 6.6 * len(label)
    return body


def corner_chart(real: np.ndarray, models: dict[str, np.ndarray]) -> str:
    """Um ponto por curva e veículo; na diagonal, o modelo acerta. Velocidades em km/h."""
    width, height, left, right, top, bottom = 560, 540, 56, 24, 68, 48
    low, high = 50.0, 290.0
    colors = dict(zip(models, (_GENERIC, _CALIBRATED)))

    def x(value):
        return left + (value - low) / (high - low) * (width - left - right)

    def y(value):
        return height - bottom - (value - low) / (high - low) * (height - top - bottom)

    body = _legend([(colors[name], name) for name in models], 46)
    for tick in range(50, 251, 50):
        body.append(f'<path d="M{x(tick):.1f} {y(low):.1f}V{y(high):.1f}M{x(low):.1f} {y(tick):.1f}H{x(high):.1f}" stroke="{_GRID}"/>')
        body += [_text(x(tick), y(low) + 18, str(tick), "middle"), _text(x(low) - 8, y(tick) + 4, str(tick), "end")]
    body.append(f'<path d="M{x(low):.1f} {y(low):.1f}L{x(high):.1f} {y(high):.1f}" stroke="{_MUTED}" stroke-width="1.5" stroke-dasharray="6 4"/>')
    body.append(_text(x(287), y(234), "modelo = real", "end"))
    body += [
        f'<circle cx="{x(r):.1f}" cy="{y(m):.1f}" r="4.5" fill="{colors[name]}" stroke="{_SURFACE}" stroke-width="1.5"/>'
        for name, model in models.items()
        for r, m in zip(real, model)
    ]
    body.append(_text((x(low) + x(high)) / 2, height - 10, "Velocidade mínima real (km/h)", "middle"))
    middle = (y(low) + y(high)) / 2
    body.append(_text(16, middle, "Velocidade mínima do modelo (km/h)", "middle", extra=f'transform="rotate(-90 16 {middle:.1f})"'))
    return _svg(width, height, "Velocidade mínima em cada curva: real e modelo", body)


def speed_chart(station: np.ndarray, real: np.ndarray, model: np.ndarray, track: str, vehicle: str) -> str:
    """Velocidade real e do modelo ao longo da volta, em km/h."""
    width, height, left, right, top, bottom = 900, 340, 48, 20, 64, 44
    length = station[-1] + station[1]

    def x(value):
        return left + value / length * (width - left - right)

    def y(value):
        return height - bottom - value / 350.0 * (height - top - bottom)

    body = []
    for tick in range(0, 351, 50):
        body.append(f'<path d="M{left} {y(tick):.1f}H{width - right}" stroke="{_GRID}"/>')
        body.append(_text(left - 8, y(tick) + 4, str(tick), "end"))
    for km in range(int(length // 1000) + 1):
        body.append(_text(x(1000 * km), height - bottom + 18, str(km), "middle"))
    for values, color in ((real, _REAL), (model, _CALIBRATED)):
        points = " ".join(f"{x(s):.1f},{y(v):.1f}" for s, v in zip(station[::2], values[::2]))
        body.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
    body += _legend([(_REAL, "Pole real"), (_CALIBRATED, vehicle)], 44)
    body.append(_text(width - right, 48, "km/h", "end"))
    body.append(_text((left + width - right) / 2, height - 8, "Posição na pista (km)", "middle"))
    return _svg(width, height, f"Velocidade ao longo da volta em {track}", body)
