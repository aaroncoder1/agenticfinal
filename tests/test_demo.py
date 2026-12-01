import asyncio
from pathlib import Path

import pytest
from textual.widgets import DataTable

import sheet.__main__ as cli
from sheet.__main__ import main, prepare_demo
from sheet.tui import SheetApp

EXAMPLE = Path(cli.__file__).resolve().parents[2] / "examples" / "grades.csv"


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "examples").mkdir()
    (tmp_path / "examples" / "grades.csv").write_text("a,b\n1,=A2+1\n", encoding="utf-8")
    return tmp_path


def test_prepare_demo_creates_demo_dir_and_copies_the_example(repo):
    assert not (repo / "demo").exists()
    target = prepare_demo(repo)
    assert target == repo / "demo" / "grades.csv"
    assert target.read_bytes() == (repo / "examples" / "grades.csv").read_bytes()


def test_prepare_demo_overwrites_a_previous_copy_each_run(repo):
    target = prepare_demo(repo)
    target.write_text("scribbled,over\n", encoding="utf-8")
    again = prepare_demo(repo)
    assert again == target
    assert target.read_bytes() == (repo / "examples" / "grades.csv").read_bytes()


def test_prepare_demo_never_alters_the_example(repo):
    before = (repo / "examples" / "grades.csv").read_bytes()
    prepare_demo(repo).write_text("changed\n", encoding="utf-8")
    prepare_demo(repo)
    assert (repo / "examples" / "grades.csv").read_bytes() == before


def test_saving_in_the_tui_changes_the_copy_not_the_example(repo):
    example = repo / "examples" / "grades.csv"
    before = example.read_bytes()
    demo = prepare_demo(repo)

    async def scenario():
        app = SheetApp(demo)
        async with app.run_test(size=(80, 20)) as pilot:
            await pilot.press("9", "9", "enter", "ctrl+s")
            await pilot.pause()
            assert app.sheet.get_text("A1") == "99"

    asyncio.run(scenario())
    assert demo.read_text(encoding="utf-8").startswith("99,b")
    assert example.read_bytes() == before


def test_demo_flag_opens_a_fresh_copy_in_the_tui(repo, monkeypatch):
    opened = []
    monkeypatch.setattr(cli, "prepare_demo", lambda root=repo: prepare_demo(root))
    monkeypatch.setattr(SheetApp, "run", lambda self: opened.append(self.path))

    assert main(["--demo"]) == 0
    assert opened == [repo / "demo" / "grades.csv"]
    assert (repo / "demo" / "grades.csv").exists()


def test_demo_with_print_shows_the_copy(repo, monkeypatch, capsys):
    monkeypatch.setattr(cli, "prepare_demo", lambda root=repo: prepare_demo(root))
    assert main(["--demo", "--print"]) == 0
    assert "2" in capsys.readouterr().out
    assert (repo / "demo" / "grades.csv").exists()


def test_demo_rejects_an_extra_file_and_a_missing_file_is_an_error(capsys):
    with pytest.raises(SystemExit) as extra:
        main(["--demo", "x.csv"])
    assert extra.value.code == 2
    with pytest.raises(SystemExit) as missing:
        main([])
    assert missing.value.code == 2
    assert "required unless --demo" in capsys.readouterr().err


def test_the_real_example_exists_for_the_demo_to_copy():
    assert EXAMPLE.is_file()
