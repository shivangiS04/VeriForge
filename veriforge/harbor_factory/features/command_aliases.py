"""Feature: first-class command aliases for groups."""

from __future__ import annotations

from typing import List

from ...models import PatchOp
from .base import TEST_PREAMBLE, FeatureRecipe, InstructionSpec, Mutant, register, replace

CORE = "src/click/core.py"


@register
class CommandAliases(FeatureRecipe):
    recipe_id = "command_aliases"
    slug = "command-aliases"
    title = "First-class command aliases for groups"
    category = "command-groups"
    difficulty = "hard"
    summary = ("Let a Click command declare alternative names (aliases=) that its parent "
               "group resolves, invokes under the primary name and lists in --help.")
    keywords = ["click", "cli", "group", "subcommand", "aliases", "command-resolution"]
    new_api = ["aliases"]
    integration_points = [
        "click.core.Command.__init__", "click.core.Group.__init__", "click.core.Group.add_command",
        "click.core.Group.get_command", "click.core.Group.resolve_command",
        "click.core.Group.format_commands",
    ]
    interaction_kinds = ["cli-invoke", "help-output", "registry-api", "usage-error",
                         "construction-error"]
    estimated_minutes = 90

    def patch(self) -> List[PatchOp]:
        return [
            replace(
                CORE,
                "        hidden: bool = False,\n"
                "        deprecated: bool | str = False,\n"
                "    ) -> None:\n"
                "        #: the name the command thinks it has.",
                "        hidden: bool = False,\n"
                "        deprecated: bool | str = False,\n"
                "        aliases: cabc.Sequence[str] | None = None,\n"
                "    ) -> None:\n"
                "        #: the name the command thinks it has.",
            ),
            replace(
                CORE,
                "        self.hidden = hidden\n"
                "        self.deprecated = deprecated\n"
                "\n"
                "    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:\n"
                "        return {\n"
                '            "name": self.name,\n',
                "        self.hidden = hidden\n"
                "        self.deprecated = deprecated\n"
                "\n"
                "        if isinstance(aliases, str):\n"
                "            raise TypeError(\n"
                "                \"'aliases' must be a sequence of names, not a single string.\"\n"
                "            )\n"
                "\n"
                "        #: Alternative names under which a parent group also accepts this\n"
                "        #: command. The command is still invoked and reported under the\n"
                "        #: name it is registered with.\n"
                "        self.aliases: list[str] = list(aliases or ())\n"
                "\n"
                "    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:\n"
                "        return {\n"
                '            "name": self.name,\n',
            ),
            replace(
                CORE,
                "        #: The registered subcommands by their exported names.\n"
                "        self.commands = commands\n",
                "        #: The registered subcommands by their exported names.\n"
                "        self.commands = commands\n"
                "        #: Maps every registered alias to the exported name of its command.\n"
                "        self._aliases: dict[str, str] = {}\n"
                "\n"
                "        for cmd_name, cmd in list(commands.items()):\n"
                "            self._register_aliases(cmd_name, cmd)\n",
            ),
            replace(
                CORE,
                "        _check_nested_chain(self, name, cmd, register=True)\n"
                "        self.commands[name] = cmd\n",
                "        _check_nested_chain(self, name, cmd, register=True)\n"
                "        owner = self._aliases.get(name)\n"
                "\n"
                "        if owner is not None and self.commands.get(owner) is not cmd:\n"
                "            raise ValueError(\n"
                "                f\"Command name {name!r} is already an alias of {owner!r}.\"\n"
                "            )\n"
                "\n"
                "        self._register_aliases(name, cmd)\n"
                "        self.commands[name] = cmd\n"
                "\n"
                "    def _register_aliases(self, name: str, cmd: Command) -> None:\n"
                "        \"\"\"Validate, then record, the aliases of ``cmd`` registered as\n"
                "        ``name``. Nothing is recorded if any alias conflicts.\"\"\"\n"
                "        aliases = [a for a in getattr(cmd, \"aliases\", None) or () if a != name]\n"
                "\n"
                "        for alias in aliases:\n"
                "            other = self.commands.get(alias)\n"
                "\n"
                "            if other is not None and other is not cmd:\n"
                "                raise ValueError(\n"
                "                    f\"Alias {alias!r} of command {name!r} is already the\"\n"
                "                    f\" name of another command.\"\n"
                "                )\n"
                "\n"
                "            owner = self._aliases.get(alias)\n"
                "\n"
                "            if owner is not None and owner != name:\n"
                "                if self.commands.get(owner) is not cmd:\n"
                "                    raise ValueError(\n"
                "                        f\"Alias {alias!r} of command {name!r} is already an\"\n"
                "                        f\" alias of {owner!r}.\"\n"
                "                    )\n"
                "\n"
                "        for alias in aliases:\n"
                "            self._aliases[alias] = name\n",
            ),
            replace(
                CORE,
                "        object if it exists or returns ``None``.\n"
                '        """\n'
                "        return self.commands.get(cmd_name)\n",
                "        object if it exists or returns ``None``. Aliases resolve to the\n"
                "        command they were declared on.\n"
                '        """\n'
                "        cmd = self.commands.get(cmd_name)\n"
                "\n"
                "        if cmd is None and cmd_name in self._aliases:\n"
                "            cmd = self.commands.get(self._aliases[cmd_name])\n"
                "\n"
                "        return cmd\n",
            ),
            replace(
                CORE,
                "            if cmd.hidden:\n"
                "                continue\n"
                "\n"
                "            commands.append((subcommand, cmd))\n",
                "            if cmd.hidden:\n"
                "                continue\n"
                "\n"
                "            aliases = [\n"
                "                a for a in getattr(cmd, \"aliases\", None) or () if a != subcommand\n"
                "            ]\n"
                "\n"
                "            if aliases:\n"
                "                subcommand = f\"{subcommand} ({', '.join(aliases)})\"\n"
                "\n"
                "            commands.append((subcommand, cmd))\n",
            ),
            replace(
                CORE,
                "            raise NoSuchCommand(cmd_name, possibilities=self.commands, ctx=ctx)\n"
                "        return cmd_name if cmd else None, cmd, args[1:]\n",
                "            raise NoSuchCommand(cmd_name, possibilities=self.commands, ctx=ctx)\n"
                "\n"
                "        if cmd is not None and cmd_name not in self.commands:\n"
                "            # Invoked through an alias: report the exported name.\n"
                "            cmd_name = self._aliases.get(cmd_name, cmd_name)\n"
                "\n"
                "        return cmd_name if cmd else None, cmd, args[1:]\n",
            ),
        ]

    def instruction(self) -> InstructionSpec:
        return InstructionSpec(
            objective=(
                "Add first-class **command aliases** to Click: a command can declare "
                "alternative names, and the group it is registered with accepts any of "
                "them on the command line."
            ),
            context=(
                "Click groups (`click.Group`) map exported subcommand names to "
                "`click.Command` objects through `Group.add_command`, `Group.get_command`, "
                "`Group.resolve_command` and `Group.list_commands`, and render the "
                "\"Commands\" section of `--help` in `Group.format_commands`. Click's "
                "documentation currently tells users to subclass `Group` and override "
                "`get_command` to get aliases (see \"Command Aliases\" in "
                "`docs/extending-click.md`); there is no built-in way for a command to "
                "declare its own alternative names. Tools such as `git` (`git ci`), `pip` "
                "and `kubectl` (`kubectl get po`) rely on short aliases for frequently used "
                "subcommands."
            ),
            current_behaviour=(
                "`click.Command`, `@click.command`, `@group.command`, `@click.group` and "
                "`@group.group` do not accept an `aliases` argument (passing one raises "
                "`TypeError`). A group only recognises the exact names commands are "
                "registered under."
            ),
            requirements=[
                "`click.Command.__init__` accepts a new keyword argument "
                "`aliases: Sequence[str] | None = None`. The value is stored on the command "
                "as `command.aliases`, a `list[str]` in declaration order (an empty list when "
                "no aliases are given). Because `click.Group` subclasses `click.Command`, "
                "groups accept it too, and so do the `@click.command`, `@click.group`, "
                "`@group.command` and `@group.group` decorators (which forward keyword "
                "arguments to the command class).",
                "Passing a single string as `aliases` (for example `aliases=\"ls\"`) raises "
                "`TypeError` when the command is constructed.",
                "When a command is registered with a group, whether through "
                "`Group.add_command(cmd, name=None)`, a decorator, or the `commands=` "
                "argument of the `Group` constructor (mapping or list form), each of its "
                "aliases is registered with that group as well.",
                "`Group.get_command(ctx, name)` returns the command when `name` is either "
                "the name the command was registered under or one of its aliases. Registered "
                "names always take precedence over aliases.",
                "Invoking a command through an alias runs exactly the same command. The "
                "group's context reports the *registered* name, not the alias, in "
                "`ctx.invoked_subcommand`, and the subcommand's context uses the registered "
                "name as its `info_name` (so usage lines and error messages show "
                "`Usage: cli list ...` even when the user typed `cli ls`).",
                "`Group.list_commands(ctx)` is unchanged: it returns registered names only, "
                "never aliases.",
                "In the group's `--help` output, the row of a command that has aliases shows "
                "the registered name followed by its aliases in parentheses, separated by "
                "a comma and a space, in declaration order, e.g. `list (ls, l)`. Rows of "
                "commands without aliases are unchanged and aliases never get rows of "
                "their own.",
                "Conflicts are rejected with `ValueError` at registration time and leave the "
                "group unchanged: an alias that is already the registered name of a "
                "*different* command, an alias that is already an alias of a *different* "
                "command, and registering a command under a name that is already an alias "
                "of a different command. Registering the same command object again is "
                "allowed.",
                "Aliases work for nested groups as well, e.g. `@cli.group(aliases=[\"r\"])` "
                "lets users run `cli r <subcommand>`.",
            ],
            expected_behaviour=(
                "```python\n"
                "import click\n\n"
                "@click.group()\n"
                "@click.pass_context\n"
                "def cli(ctx):\n"
                "    pass\n\n"
                "@cli.command(aliases=[\"ls\", \"l\"])\n"
                "def list():\n"
                "    \"\"\"List items.\"\"\"\n"
                "    click.echo(\"listing\")\n"
                "```\n\n"
                "`cli ls` and `cli l` both print `listing`; inside `cli`, "
                "`ctx.invoked_subcommand == \"list\"`. `cli --help` shows a single row "
                "`list (ls, l)  List items.` in the Commands section."
            ),
            acceptance_criteria=[
                "Commands can be invoked through every declared alias, with the same "
                "result as invoking them by their registered name.",
                "`ctx.invoked_subcommand` and the subcommand's usage line use the registered "
                "name when an alias was typed.",
                "`--help` lists each command once, formatted as `name (alias1, alias2)` when "
                "it has aliases.",
                "`Group.get_command` resolves aliases; `Group.list_commands` does not "
                "include them.",
                "Aliases of commands passed to `Group(commands=...)` and to `add_command` are "
                "registered.",
                "Conflicting aliases or names raise `ValueError`; `aliases=\"x\"` raises "
                "`TypeError`.",
                "All existing Click tests keep passing.",
            ],
            constraints=[
                "Implement the feature in Click's source under `src/click/`; only changes "
                "under `src/click/` are evaluated.",
                "Do not change the behaviour of commands and groups that do not use aliases.",
                "Keep the public signatures of existing methods compatible (new keyword "
                "arguments must be optional).",
            ],
            compatibility=[
                "Existing `Group` subclasses that override `get_command`/`list_commands` "
                "(for example lazily loaded groups) must keep working.",
                "`import click` must not start importing additional modules "
                "(`tests/test_imports.py` enforces an allowlist).",
                "`Command.to_info_dict()` must keep returning exactly the keys it returns "
                "today: `tests/test_info_dict.py` compares its output exactly.",
            ],
        )

    def test_source(self) -> str:
        return TEST_PREAMBLE.format(task="command-aliases") + _TESTS

    def mutants(self) -> List[Mutant]:
        return [
            Mutant(
                "help-hides-aliases",
                "aliases resolve but are not rendered in the group's --help rows",
                [replace(CORE,
                         "            if aliases:\n"
                         "                subcommand = f\"{subcommand} ({', '.join(aliases)})\"\n",
                         "            if False:\n"
                         "                subcommand = f\"{subcommand} ({', '.join(aliases)})\"\n")],
            ),
            Mutant(
                "reports-alias-name",
                "invocation through an alias reports the alias instead of the registered name",
                [replace(CORE,
                         "            cmd_name = self._aliases.get(cmd_name, cmd_name)\n",
                         "            pass\n")],
            ),
            Mutant(
                "no-conflict-detection",
                "an alias that collides with another command's name is silently accepted",
                [replace(CORE,
                         "            if other is not None and other is not cmd:\n",
                         "            if False:\n")],
            ),
            Mutant(
                "constructor-commands-ignored",
                "aliases of commands passed to Group(commands=...) are not registered",
                [replace(CORE,
                         "        for cmd_name, cmd in list(commands.items()):\n"
                         "            self._register_aliases(cmd_name, cmd)\n",
                         "        for cmd_name, cmd in []:\n"
                         "            self._register_aliases(cmd_name, cmd)\n")],
            ),
        ]


_TESTS = r'''import click
import pytest
from click.testing import CliRunner


def _make_cli(record=None):
    @click.group()
    @click.pass_context
    def cli(ctx):
        if record is not None:
            record["invoked"] = ctx.invoked_subcommand

    @cli.command(aliases=["ls", "l"])
    def list():
        """List items."""
        click.echo("listing")

    @cli.command()
    def push():
        """Push changes."""
        click.echo("pushing")

    @cli.command(aliases=["rm"])
    @click.argument("item")
    def remove(item):
        """Remove an item."""
        click.echo(f"removed {item}")

    return cli


@pytest.mark.parametrize("name", ["list", "ls", "l"])
def test_command_runs_under_name_and_every_alias(name):
    result = CliRunner().invoke(_make_cli(), [name])
    assert result.exit_code == 0, result.output
    assert result.output == "listing\n"


def test_alias_passes_arguments_through():
    result = CliRunner().invoke(_make_cli(), ["rm", "apple"])
    assert result.exit_code == 0, result.output
    assert result.output == "removed apple\n"


def test_invoked_subcommand_is_the_registered_name():
    record = {}
    result = CliRunner().invoke(_make_cli(record), ["ls"])
    assert result.exit_code == 0, result.output
    assert record["invoked"] == "list"


def test_usage_line_uses_registered_name_when_alias_typed():
    result = CliRunner().invoke(_make_cli(), ["rm"])
    assert result.exit_code == 2
    assert "Usage: cli remove" in result.output
    assert "Usage: cli rm" not in result.output


def test_help_shows_aliases_next_to_the_command():
    result = CliRunner().invoke(_make_cli(), ["--help"])
    assert result.exit_code == 0, result.output
    lines = [line.strip() for line in result.output.splitlines()]
    assert any(line.startswith("list (ls, l)") and "List items." in line for line in lines)
    assert any(line.startswith("remove (rm)") for line in lines)
    push_rows = [line for line in lines if line.startswith("push")]
    assert push_rows and push_rows[0].split() == ["push", "Push", "changes."]


def test_aliases_do_not_get_their_own_help_rows():
    result = CliRunner().invoke(_make_cli(), ["--help"])
    lines = [line.strip() for line in result.output.splitlines()]
    assert not any(line.startswith("ls ") or line == "ls" for line in lines)
    assert not any(line.startswith("rm ") or line == "rm" for line in lines)


def test_get_command_resolves_aliases_but_list_commands_does_not_include_them():
    cli = _make_cli()
    ctx = click.Context(cli)
    assert cli.get_command(ctx, "ls") is cli.get_command(ctx, "list")
    assert cli.get_command(ctx, "l") is not None
    assert cli.get_command(ctx, "nope") is None
    assert cli.list_commands(ctx) == ["list", "push", "remove"]


def test_aliases_attribute_defaults_to_empty_list():
    cmd = click.Command("plain")
    assert cmd.aliases == []
    aliased = click.Command("status", aliases=("st", "stat"))
    assert aliased.aliases == ["st", "stat"]


def test_single_string_aliases_rejected_but_sequences_accepted():
    assert click.Command("status", aliases=["st"]).aliases == ["st"]
    with pytest.raises(TypeError):
        click.Command("status", aliases="st")


def test_add_command_registers_aliases_including_explicit_name():
    group = click.Group("tool")
    cmd = click.Command("status", aliases=["st"], callback=lambda: click.echo("ok"))
    group.add_command(cmd, name="state")
    runner = CliRunner()
    for typed in ("state", "st"):
        result = runner.invoke(group, [typed])
        assert result.exit_code == 0, result.output
        assert result.output == "ok\n"
    assert runner.invoke(group, ["status"]).exit_code == 2


@pytest.mark.parametrize("as_mapping", [False, True])
def test_group_constructor_registers_aliases(as_mapping):
    cmd = click.Command("checkout", aliases=["co"], callback=lambda: click.echo("switched"))
    commands = {"checkout": cmd} if as_mapping else [cmd]
    group = click.Group("vcs", commands=commands)
    result = CliRunner().invoke(group, ["co"])
    assert result.exit_code == 0, result.output
    assert result.output == "switched\n"


def test_alias_conflicting_with_existing_command_name_is_rejected():
    group = click.Group("tool")
    group.add_command(click.Command("ls"))
    with pytest.raises(ValueError):
        group.add_command(click.Command("list", aliases=["ls"]))
    ctx = click.Context(group)
    assert group.get_command(ctx, "list") is None


def test_alias_used_by_two_commands_is_rejected():
    group = click.Group("tool")
    group.add_command(click.Command("list", aliases=["l"]))
    with pytest.raises(ValueError):
        group.add_command(click.Command("log", aliases=["l"]))


def test_name_that_is_already_an_alias_is_rejected():
    group = click.Group("tool")
    group.add_command(click.Command("list", aliases=["ls"]))
    with pytest.raises(ValueError):
        group.add_command(click.Command("ls"))


def test_reregistering_same_command_is_allowed():
    group = click.Group("tool")
    cmd = click.Command("list", aliases=["ls"])
    group.add_command(cmd)
    group.add_command(cmd)
    ctx = click.Context(group)
    assert group.get_command(ctx, "ls") is cmd


def test_nested_group_alias():
    @click.group()
    def cli():
        pass

    @cli.group(aliases=["r"])
    def remote():
        """Manage remotes."""

    @remote.command(aliases=["a"])
    def add():
        click.echo("added")

    result = CliRunner().invoke(cli, ["r", "a"])
    assert result.exit_code == 0, result.output
    assert result.output == "added\n"
    help_result = CliRunner().invoke(cli, ["--help"])
    assert "remote (r)" in help_result.output


def test_info_dict_lists_registered_names_only():
    cli = _make_cli()
    info = cli.to_info_dict(click.Context(cli))
    assert set(info["commands"]) == {"list", "push", "remove"}
'''
