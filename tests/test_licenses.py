from pathlib import Path

DATA_DIR = Path("data")


def test_every_data_file_states_where_it_comes_from():
    credits = (DATA_DIR / "README.md").read_text(encoding="utf-8")
    assert "`tracks/*.csv`" in credits
    unknown = [path.name for path in DATA_DIR.glob("*.json") if f"`{path.name}`" not in credits]
    assert not unknown, f"diga em data/README.md a origem e a licença de {unknown}"


def test_the_licenses_of_the_tracks_go_with_them():
    for name, title in (("LGPL-3.0.txt", "GNU LESSER GENERAL PUBLIC LICENSE"), ("GPL-3.0.txt", "GNU GENERAL PUBLIC LICENSE")):
        assert title in (DATA_DIR / "tracks" / name).read_text(encoding="utf-8")
