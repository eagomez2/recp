import os
import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from recp.utils.config import PackageConfig
from recp.utils.io import read_json, write_json
from recp.utils.prompt import PromptHistory, get_history_file
from recp.utils.recipe import Recipe
from .test_cli import run_cli

UP = "\x1b[A"
SHIFT_TAB = "\x1b[Z"
CLEAR = "\x15"
RECIPE = (
    "env:\n"
    "  A: !prompt {message: A}\n"
    "  B: !prompt {message: B, history: false}\n"
    "recipe:\n"
    "  step:\n"
    "    env:\n"
    "      C: !prompt {message: C, default: c}\n"
    "    run: ['echo \"[$A][$B][$C]\"']\n"
)


@pytest.fixture
def type_keys(monkeypatch):
    """Runs a recipe in a simulated terminal where some keys are typed."""
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("recp.utils.prompt.is_interactive", lambda: True)
    monkeypatch.setattr("recp.utils.recipe.is_interactive", lambda: True)

    def _type_keys(file: str, keys: str, **kwargs) -> int:
        with (
            create_pipe_input() as pipe,
            create_app_session(input=pipe, output=DummyOutput())
        ):
            pipe.send_text(keys)
            return Recipe(file=file, **kwargs).run(output="grouped")

    return _type_keys


def test_go_back(write_recipe, capfd, type_keys):
    file = write_recipe(RECIPE)

    # Go back from C to A, edit A, and then fix C in the confirmation
    keys = f"a\rb\r{SHIFT_TAB}{SHIFT_TAB}2\r\r\r{SHIFT_TAB}d\r\r"
    assert type_keys(file, keys) == 0
    assert "[a2][b][d]\n" in capfd.readouterr().out


def test_go_back_in_first_prompt(write_recipe, capfd, type_keys):
    file = write_recipe(RECIPE)

    assert type_keys(file, f"{SHIFT_TAB}a\rb\r\r\r") == 0
    assert "[a][b][c]\n" in capfd.readouterr().out


def test_recall_answers(write_recipe, capfd, type_keys):
    file = write_recipe(RECIPE)
    assert type_keys(file, "first\rb\r\r\r") == 0
    assert type_keys(file, "second\rb\r\r\r") == 0
    capfd.readouterr()

    # Answers of B are not saved
    assert type_keys(file, f"{UP}{UP}\r{UP}\r\r\r") == 0
    assert "[first][][c]\n" in capfd.readouterr().out

    history = PromptHistory(file)
    assert history.get("A") == ["second", "first"]
    assert history.get("B") == [] and history.get("C") == []

    if os.name != "nt":
        assert os.stat(get_history_file()).st_mode & 0o077 == 0


def test_fix_invalid_path(write_recipe, tmp_path, capfd, type_keys):
    (tmp_path / "a.wav").touch()
    file = write_recipe(
        "env:\n"
        "  F: !prompt {message: F, type: file, ext: wav}\n"
        "recipe:\n"
        "  step:\n"
        "    run: ['echo \"[$F]\"']\n"
    )

    # A single prompt has no confirmation
    assert type_keys(file, f"b.wav\r{CLEAR}a.wav\r") == 0
    captured = capfd.readouterr()
    assert f"[{tmp_path}/a.wav]\n" in captured.out
    assert "b.wav' not found" in captured.err

    # Answers are saved as they were typed
    assert PromptHistory(file).get("F") == ["a.wav"]


def test_history_is_limited(write_recipe):
    history = PromptHistory(write_recipe(RECIPE), keep=2)

    for answer in ("a", "b", "a", "c"):
        history.update({"A": answer})

    assert history.get("A") == ["a", "c"]


def test_history_is_cleaned(write_recipe):
    for name in ("old", "deleted", "recent"):
        PromptHistory(write_recipe(RECIPE, name=name)).update({"A": name})

    data = read_json(get_history_file())
    old, deleted, recent = data
    data[old]["last_run"] = "2020-01-01T00:00:00"
    write_json(get_history_file(), data)
    os.remove(deleted)

    # Loading the history of any recipe cleans all of them
    PromptHistory(recent)
    assert list(read_json(get_history_file())) == [recent]

    # The file is deleted if there are no answers left
    PromptHistory(recent).update({"A": None})
    assert not os.path.exists(get_history_file())


def test_history_can_be_disabled(write_recipe, type_keys, monkeypatch):
    file = write_recipe(RECIPE)
    assert type_keys(file, "a\rb\r\r\r") == 0
    assert os.path.exists(get_history_file())

    assert run_cli(monkeypatch, "config", "--set", "prompts.keep", "-1") == 1
    assert run_cli(monkeypatch, "config", "--set", "prompts.keep", "0") == 0
    assert PackageConfig(app_name="recp").prompts_keep == 0
    assert not os.path.exists(get_history_file())

    assert type_keys(file, "a\rb\r\r\r", keep_prompts=0) == 0
    assert not os.path.exists(get_history_file())
