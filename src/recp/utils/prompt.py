import os
import sys
import contextlib
from datetime import datetime, timedelta
from platformdirs import PlatformDirs
from prompt_toolkit import prompt
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings, KeyPressEvent
from .display import print_warning
from .io import read_json, write_json


def is_interactive() -> bool:
    """Checks if there is a terminal where values can be edited.

    Returns:
        (bool): `True` if both the input and the output are a terminal.
    """
    return sys.stdin.isatty() and sys.stdout.isatty()


def read_line(
        message: str,
        text: str = "",
        history: list[str] | None = None
) -> str | None:
    """Reads a line from the user. In a terminal, the line can be edited, the
    up arrow recalls previous answers and shift+tab goes back.

    Args:
        message (str): Message displayed to the user.
        text (str): Initial text, that the user can edit.
        history (list[str] | None): Previous answers, from oldest to newest.

    Returns:
        (str | None): User response without leading and trailing spaces, or
            `None` if the user wants to go back to the previous prompt.
    """
    if not is_interactive():
        return input(message).strip()

    keys = KeyBindings()

    @keys.add("s-tab")
    def go_back(event: KeyPressEvent) -> None:
        event.app.exit(result=None)

    response = prompt(
        message,
        default=text,
        history=InMemoryHistory(history or []),
        key_bindings=keys
    )
    return None if response is None else response.strip()


def get_history_file() -> str:
    """Returns the file where the answers to prompts are stored.

    Returns:
        (str): Path to the `.json` file, shared by all recipes.
    """
    platform = PlatformDirs(appname="recp", appauthor="Esteban Gómez")
    return os.path.join(platform.user_state_dir, "prompts.json")


def clear_history() -> None:
    """Deletes all stored answers."""
    with contextlib.suppress(FileNotFoundError):
        os.remove(get_history_file())


class PromptHistory:
    """Stores the answers given to the prompts of a recipe, so that they can
    be recalled when the recipe is run again. Answers of all recipes that were
    not run recently, or that no longer exist, are deleted.

    Args:
        recipe_file (str): Recipe `.yaml` file being run.
        keep (int): Number of answers kept per variable. If `0`, answers are
            not stored.
    """
    MAX_DAYS = 30

    def __init__(self, recipe_file: str, keep: int = 5) -> None:
        super().__init__()

        self.recipe_file = os.path.abspath(recipe_file)
        self.keep = keep
        self._data = self._load()

    def _load(self) -> dict:
        """Loads the stored answers, deleting the old ones.

        Returns:
            (dict): Date of the last run and answers of each recipe.
        """
        data = read_json(get_history_file()) or {}
        oldest = datetime.now() - timedelta(days=self.MAX_DAYS)
        recent_data = {
            file: recipe
            for file, recipe in data.items()
            if os.path.isfile(file)
            and datetime.fromisoformat(recipe["last_run"]) >= oldest
        }

        if recent_data != data:
            self._save(recent_data)

        return recent_data

    def _save(self, data: dict) -> None:
        """Saves the answers of all recipes.

        Args:
            data (dict): Date of the last run and answers of each recipe.
        """
        file = get_history_file()

        try:
            if len(data) == 0:
                clear_history()
                return

            os.makedirs(os.path.dirname(file), exist_ok=True)

            # Answers may be private, so only the user can read them
            write_json(file, data, mode=0o600)

        except OSError as e:
            print_warning(f"Prompt answers could not be updated: {e}")

    def get(self, var: str) -> list[str]:
        """Returns the previous answers of a variable.

        Args:
            var (str): Name of the variable.

        Returns:
            (list[str]): Answers from oldest to newest.
        """
        recipe = self._data.get(self.recipe_file, {"answers": {}})
        return recipe["answers"].get(var, [])

    def update(self, answers: dict[str, str | None]) -> None:
        """Saves the answers of a run. Repeated answers are only kept once.

        Args:
            answers (dict[str, str | None]): Answer of each variable. If
                `None`, the stored answers of that variable are deleted.
        """
        if self.keep == 0:
            return

        # Load again in case another recipe finished in the meantime
        self._data = self._load()
        recipe = self._data.pop(self.recipe_file, {"answers": {}})
        stored = recipe["answers"]

        for var, answer in answers.items():
            if answer is None:
                stored.pop(var, None)

            elif answer != "":
                previous = [a for a in stored.get(var, []) if a != answer]
                stored[var] = [*previous, answer][-self.keep:]

        if stored:
            self._data[self.recipe_file] = {
                "last_run": datetime.now().isoformat(timespec="seconds"),
                "answers": stored
            }

        self._save(self._data)
