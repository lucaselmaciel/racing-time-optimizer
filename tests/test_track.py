from pathlib import Path

import numpy as np
import pytest

from engine import build_track, load_track_csv


def test_circle_length(circle_track):
    expected = 2.0 * np.pi * 100.0
    assert abs(circle_track.length - expected) / expected < 0.01


def test_circle_normals_point_outward(circle_track):
    radial_x = circle_track.x / np.hypot(circle_track.x, circle_track.y)
    radial_y = circle_track.y / np.hypot(circle_track.x, circle_track.y)
    dot = circle_track.normal_x * radial_x + circle_track.normal_y * radial_y
    assert np.all(dot > 0.95)


def test_position_at_alpha_offset(circle_track):
    x0, y0 = circle_track.position_at(50.0, 0.0)
    x1, y1 = circle_track.position_at(50.0, 3.0)
    assert np.hypot(x1, y1) > np.hypot(x0, y0)


def test_load_silverstone():
    x, y, w_right, w_left = load_track_csv("data/tracks/silverstone.csv")
    assert len(x) > 100
    track = build_track(x, y, w_right, w_left)
    assert 5500 < track.length < 6300


def stadium_track(radius, half_width=5.0, straight=300.0):
    """Duas retas ligadas por meias-voltas para a esquerda."""
    turn = np.linspace(-0.5 * np.pi, 0.5 * np.pi, 60)
    along = np.linspace(0.0, straight, 60, endpoint=False)
    x = np.concatenate([along, straight + radius * np.cos(turn), straight - along, -radius * np.cos(turn)])
    y = np.concatenate([np.zeros(60), radius + radius * np.sin(turn), np.full(60, 2.0 * radius), radius - radius * np.sin(turn)])
    keep = np.hypot(np.diff(x, append=x[0]), np.diff(y, append=y[0])) > 1e-6
    width = np.full(keep.sum(), half_width)
    return build_track(x[keep], y[keep], width, width)


def test_kerbs_are_inside_the_corner_and_at_its_exit():
    track = stadium_track(radius=60.0)
    turn_length = 60.0 * np.pi
    at = lambda s, kerb: float(np.interp(s, track.s, kerb))
    middle_of_turn, exit_of_turn = 300.0 + 0.5 * turn_length, 300.0 + turn_length + 25.0
    assert at(middle_of_turn, track.kerb_left) == 1.0
    assert at(exit_of_turn, track.kerb_right) == 1.0
    assert at(exit_of_turn, track.kerb_left) == 0.0
    assert at(200.0, track.kerb_left) == at(200.0, track.kerb_right) == 0.0
    for kerb in (track.kerb_left, track.kerb_right):
        assert kerb.min() == 0.0 and kerb.max() == 1.0
        assert np.abs(np.diff(kerb)).max() < 0.5  # rampa nas pontas, sem degrau


def test_no_kerb_where_the_edge_is_too_tight_for_one():
    # Borda de dentro com 2 m de raio: uma zebra não caberia.
    track = stadium_track(radius=7.0)
    in_turn = track.kappa > 0.13
    assert in_turn.sum() > 10
    assert track.kerb_left[in_turn].max() == 0.0
    assert track.kerb_right.max() == 1.0


def test_sector_boundary_leaves_the_corner():
    track = stadium_track(radius=60.0)
    assert 300.0 < track.length / 3 < 300.0 + 60.0 * np.pi  # um terço da volta cai na curva
    first, second, third = track.sector_starts
    assert first == 0.0
    assert abs(second - 250.0) < 10.0  # recua para a reta, a 50 m da curva
    assert abs(third - 2 * track.length / 3) < 2.0  # já está numa reta


def test_track_without_straights_has_equal_sectors(circle_track):
    thirds = circle_track.length * np.array([0.0, 1.0, 2.0]) / 3
    assert np.abs(circle_track.sector_starts - thirds).max() < 1.0


@pytest.mark.parametrize("name", sorted(path.stem for path in Path("data/tracks").glob("*.csv")))
def test_sectors_of_real_tracks(name):
    track = build_track(*load_track_csv(f"data/tracks/{name}.csv"))
    share = np.diff(track.sector_starts, append=track.length) / track.length
    assert track.sector_starts[0] == 0.0
    assert share.min() > 0.2 and share.max() < 0.45
    for start in track.sector_starts[1:]:
        # De 50 m antes a 50 m depois da divisa a pista quase não vira.
        x, y = track.position_at(start + np.array([-50.0, -40.0, 40.0, 50.0]))
        before, _, after = np.arctan2(np.diff(y), np.diff(x))
        assert abs(np.angle(np.exp(1j * (after - before)))) < np.radians(20.0)
