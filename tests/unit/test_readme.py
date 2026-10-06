"""README'deki her komut gerçekten var (adım 14.4)."""
import re
import shlex

import pytest

from haberajansi import cli
from haberajansi.bot import commands
from tests.conftest import REPO

README = (REPO / "README.md").read_text(encoding="utf-8")


def test_every_cli_command_in_readme_parses():
    lines = sorted(set(re.findall(r"uv run haberajansi ([^`\n|>]*)", README)))
    assert len(lines) >= 15
    parser = cli.build_parser()
    for line in lines:
        args = parser.parse_args(shlex.split(line.strip()))            # bilinmeyen komut ya da bayrak SystemExit verir
        assert args.func is not cli._not_yet, line
    used = {line.split()[0] for line in lines if line.strip()}
    top = {name for action in parser._subparsers._group_actions for name in action.choices}
    assert used == top                                                  # her üst komut belgede geçiyor


def test_no_cli_command_is_left_unimplemented():
    parser = cli.build_parser()

    def leaves(p):
        actions = [a for a in p._actions if hasattr(a, "choices") and isinstance(a.choices, dict)]
        if not actions:
            return [p]
        return [leaf for a in actions for child in a.choices.values() for leaf in leaves(child)]

    assert all(leaf.get_default("func") is not cli._not_yet for leaf in leaves(parser))


def test_every_telegram_command_in_readme_is_registered():
    mentioned = set(re.findall(r"(?<![\w/.)])/([a-z_]+)\b(?![./])", README)) - {"newbot", "deletebot"}
    registered = set(commands.COMMANDS)
    assert mentioned <= registered, mentioned - registered
    assert registered <= mentioned, registered - mentioned              # her komut belgede anlatılıyor


@pytest.mark.parametrize("path", ["scripts/install_launchd.sh", "scripts/uninstall_launchd.sh", ".env.example",
                                  "config/settings.yaml", "config/sources.yaml", "config/models.yaml",
                                  "config/tags.yaml", "config/profile.md", "prompts/_abarti.txt"])
def test_files_named_in_readme_exist(path):
    assert path in README and (REPO / path).exists()
