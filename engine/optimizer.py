from __future__ import annotations

import numpy as np

from engine.geometry import minimize_bending
from engine.track import Track


def optimize_min_curvature(
    track: Track,
    n_ctrl: int = 96,
    margin: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Linha de menor curvatura da pista inteira, amostrada em `n_ctrl` pontos de controle."""
    n = track.n_points
    offset = minimize_bending(
        track,
        start=np.zeros(n),
        pinned=np.zeros(n, dtype=bool),
        margin=margin,
        rel_tol=1e-6,
    )
    nodes = np.linspace(0, n, min(n_ctrl, n), endpoint=False).astype(int)
    return track.s[nodes], offset[nodes]
