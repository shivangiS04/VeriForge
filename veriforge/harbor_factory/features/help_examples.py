"""Feature: an "Examples" section in command help pages."""

from __future__ import annotations

from typing import List

from ...models import PatchOp
from .base import TEST_PREAMBLE, FeatureRecipe, InstructionSpec, Mutant, register, replace

CORE = "src/click/core.py"


@register
class HelpExamples(FeatureRecipe):
    recipe_id = "help_examples"
    slug = "help-examples"
    title = "Usage examples section in command help"
    category = "help-formatting"
    difficulty = "easy"
    summary = ("Let commands declare usage examples (examples=) that Click renders in an "
               "'Examples' section of --help, prefixed with the full command path.")
    keywords = ["click", "cli", "help", "documentation", "examples", "formatting"]
    new_api = ["examples", "format_examples"]
    integration_points = [
        "click.core.Command.__init__", "click.core.Command.format_help",
        "click.core.Command.format_epilog",
        "click.core.Context.command_path", "click.formatting.HelpFormatter.section",
    ]
    interaction_kinds = ["help-output", "group-dispatch", "formatter-api"]
    estimated_minutes = 45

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
                "        examples: cabc.Sequence[str | tuple[str, str]] | None = None,\n"
                "    ) -> None:\n"
                "        #: the name the command thinks it has.",
            ),
            replace(
                CORE,
                "        self.hidden = hidden\n"
                "        self.deprecated = deprecated\n"
                "\n"
                "    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:\n",
                "        self.hidden = hidden\n"
                "        self.deprecated = deprecated\n"
                "\n"
                "        #: Usage examples shown in the help page, as\n"
                "        #: ``(description or None, invocation)`` pairs.\n"
                "        self.examples: list[tuple[str | None, str]] = []\n"
                "\n"
                "        for example in examples or ():\n"
                "            if isinstance(example, str):\n"
                "                self.examples.append((None, example))\n"
                "            else:\n"
                "                description, invocation = example\n"
                "                self.examples.append((description, invocation))\n"
                "\n"
                "    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:\n",
            ),
            replace(
                CORE,
                "        self.format_options(ctx, formatter)\n"
                "        self.format_epilog(ctx, formatter)\n",
                "        self.format_options(ctx, formatter)\n"
                "        self.format_examples(ctx, formatter)\n"
                "        self.format_epilog(ctx, formatter)\n",
            ),
            replace(
                CORE,
                "    def format_epilog(self, ctx: Context, formatter: HelpFormatter) -> None:\n",
                "    def format_examples(self, ctx: Context, formatter: HelpFormatter) -> None:\n"
                "        \"\"\"Writes the usage examples into the formatter if there are any.\n"
                "\n"
                "        Invocations are prefixed with ``$`` and the full command path and\n"
                "        are never wrapped.\n"
                "        \"\"\"\n"
                "        if not self.examples:\n"
                "            return\n"
                "\n"
                "        with formatter.section(_(\"Examples\")):\n"
                "            for index, (description, invocation) in enumerate(self.examples):\n"
                "                if index:\n"
                "                    formatter.write_paragraph()\n"
                "\n"
                "                line = f\"$ {ctx.command_path} {invocation}\".rstrip()\n"
                "\n"
                "                if description:\n"
                "                    formatter.write_text(description)\n"
                "\n"
                "                    with formatter.indentation():\n"
                "                        formatter.write(f\"{'':>{formatter.current_indent}}{line}\\n\")\n"
                "                else:\n"
                "                    formatter.write(f\"{'':>{formatter.current_indent}}{line}\\n\")\n"
                "\n"
                "    def format_epilog(self, ctx: Context, formatter: HelpFormatter) -> None:\n",
            ),
        ]

    def instruction(self) -> InstructionSpec:
        return InstructionSpec(
            objective=(
                "Let Click commands declare **usage examples** that are rendered in a "
                "dedicated `Examples` section of their `--help` page."
            ),
            context=(
                "A command's help page is assembled by `Command.format_help`, which calls "
                "`format_usage`, `format_help_text`, `format_arguments`, `format_options` "
                "(for groups this also writes the `Commands` section) and `format_epilog`, "
                "using `click.HelpFormatter` (`section`, `write_text`, `write_paragraph`, "
                "`indentation`). Today CLI authors who want examples stuff them into the "
                "docstring or the epilog, where Click re-wraps them (breaking long "
                "invocations), they are not prefixed with the actual command path of nested "
                "subcommands, and they are invisible to tooling that reads "
                "`Command.to_info_dict`."
            ),
            current_behaviour=(
                "`click.Command`, `@click.command`, `@click.group` and `@group.command` do "
                "not accept an `examples` argument (passing one raises `TypeError`)."
            ),
            requirements=[
                "`click.Command.__init__` accepts a new keyword argument "
                "`examples: Sequence[str | tuple[str, str]] | None = None`. The decorators "
                "forward it, and groups support it because `click.Group` subclasses "
                "`click.Command`. Each example is either an invocation string (the arguments "
                "after the command path, e.g. `\"--env staging\"`) or a `(description, "
                "invocation)` tuple.",
                "Add a public method `Command.format_examples(ctx, formatter)` and call it "
                "from `Command.format_help` after `format_options` and before "
                "`format_epilog`. It writes nothing when there are no examples.",
                "The section heading is `Examples:` (via `formatter.section`). Examples are "
                "rendered in declaration order, separated by blank lines. An example with a "
                "description writes the description text first and the invocation on the "
                "next line, one indentation level deeper.",
                "Each invocation line is `$ <full command path> <invocation>`, where the "
                "command path is `ctx.command_path` (for a subcommand this includes the "
                "parent group, e.g. `$ tool deploy --env prod`). Invocation lines are never "
                "wrapped, however long they are.",
                "Consequently the `Examples` section appears after `Options` (and, for "
                "groups, after `Commands`) and before the epilog.",
                "Examples never appear in short help text or in a parent group's `Commands` "
                "listing.",
                "The normalised examples are stored on the command as `command.examples`: "
                "a `list` of `(description, invocation)` tuples in declaration order, where "
                "`description` is `None` for plain invocation strings (empty list by "
                "default).",
            ],
            expected_behaviour=(
                "```python\n"
                "@click.group()\n"
                "def tool():\n"
                "    pass\n\n"
                "@tool.command(examples=[\n"
                "    (\"Deploy the current branch to staging:\", \"--env staging\"),\n"
                "    \"--env prod --dry-run\",\n"
                "])\n"
                "@click.option(\"--env\")\n"
                "@click.option(\"--dry-run\", is_flag=True)\n"
                "def deploy(env, dry_run):\n"
                "    \"\"\"Deploy the application.\"\"\"\n"
                "```\n\n"
                "`tool deploy --help` ends with:\n\n"
                "```\n"
                "Examples:\n"
                "  Deploy the current branch to staging:\n"
                "    $ tool deploy --env staging\n\n"
                "  $ tool deploy --env prod --dry-run\n"
                "```"
            ),
            acceptance_criteria=[
                "Commands with examples show an `Examples:` section with one "
                "`$ <command path> <invocation>` line per example, in order.",
                "Descriptions precede their invocation lines.",
                "The section sits after Options/Commands and before the epilog; nested "
                "subcommands use their full command path.",
                "Long invocation lines are not wrapped.",
                "Commands without examples render exactly as before; examples do not leak "
                "into short help or command listings.",
                "`command.examples` holds the normalised `(description | None, invocation)` "
                "pairs.",
                "All existing Click tests keep passing.",
            ],
            constraints=[
                "Implement the feature in Click's source under `src/click/`; only changes "
                "under `src/click/` are evaluated.",
                "Do not change the help output of commands that declare no examples.",
                "New keyword arguments must be optional.",
            ],
            compatibility=[
                "Subclasses that override `format_help`, `format_options` or "
                "`format_epilog` must keep working.",
                "`import click` must not start importing additional modules "
                "(`tests/test_imports.py` enforces an allowlist).",
                "`Command.to_info_dict()` must keep returning exactly the keys it returns "
                "today: `tests/test_info_dict.py` compares its output exactly.",
            ],
        )

    def test_source(self) -> str:
        return TEST_PREAMBLE.format(task="help-examples") + _TESTS

    def mutants(self) -> List[Mutant]:
        return [
            Mutant(
                "examples-after-epilog",
                "the Examples section is rendered after the epilog",
                [replace(CORE,
                         "        self.format_examples(ctx, formatter)\n"
                         "        self.format_epilog(ctx, formatter)\n",
                         "        self.format_epilog(ctx, formatter)\n"
                         "        self.format_examples(ctx, formatter)\n")],
            ),
            Mutant(
                "info-name-instead-of-path",
                "invocations use the command's own name instead of the full command path",
                [replace(CORE,
                         "                line = f\"$ {ctx.command_path} {invocation}\".rstrip()\n",
                         "                line = f\"$ {ctx.info_name} {invocation}\".rstrip()\n")],
            ),
            Mutant(
                "descriptions-dropped",
                "example descriptions are not rendered",
                [replace(CORE,
                         "                if description:\n"
                         "                    formatter.write_text(description)\n",
                         "                if description:\n"
                         "                    pass\n")],
            ),
            Mutant(
                "invocations-wrapped",
                "invocation lines are wrapped like ordinary help text",
                [replace(CORE,
                         "                else:\n"
                         "                    formatter.write(f\"{'':>{formatter.current_indent}}{line}\\n\")\n",
                         "                else:\n"
                         "                    formatter.write_text(line)\n")],
            ),
        ]


_TESTS = r'''import click
from click.testing import CliRunner


def _lines(output):
    return [line.strip() for line in output.splitlines()]


def _tool():
    @click.group(examples=["deploy --env prod"], epilog="See the docs for more.")
    def tool():
        """Release tooling."""

    @tool.command(
        examples=[
            ("Deploy the current branch to staging:", "--env staging"),
            "--env prod --dry-run",
        ],
        epilog="Deployments are logged.",
    )
    @click.option("--env")
    @click.option("--dry-run", is_flag=True)
    def deploy(env, dry_run):
        """Deploy the application."""

    @tool.command(examples=[])
    def status():
        """Show status."""

    return tool


def test_examples_section_lists_invocations_in_order():
    @click.command(examples=["--name Ada", "--name Grace --shout"])
    @click.option("--name")
    @click.option("--shout", is_flag=True)
    def hello(name, shout):
        pass

    result = CliRunner().invoke(hello, ["--help"])
    assert result.exit_code == 0, result.output
    lines = _lines(result.output)
    assert "Examples:" in lines
    start = lines.index("Examples:")
    invocations = [line for line in lines[start:] if line.startswith("$ ")]
    assert invocations == ["$ hello --name Ada", "$ hello --name Grace --shout"]


def test_description_precedes_its_invocation():
    result = CliRunner().invoke(_tool(), ["deploy", "--help"])
    assert result.exit_code == 0, result.output
    lines = [line for line in _lines(result.output) if line]
    index = lines.index("Deploy the current branch to staging:")
    assert lines[index + 1] == "$ tool deploy --env staging"


def test_invocation_is_indented_below_its_description():
    result = CliRunner().invoke(_tool(), ["deploy", "--help"])
    raw = result.output.splitlines()
    description = next(l for l in raw if l.strip() == "Deploy the current branch to staging:")
    invocation = next(l for l in raw if l.strip() == "$ tool deploy --env staging")
    indent = lambda s: len(s) - len(s.lstrip())
    assert indent(invocation) > indent(description) > 0


def test_subcommand_examples_use_full_command_path():
    result = CliRunner().invoke(_tool(), ["deploy", "--help"])
    assert "$ tool deploy --env prod --dry-run" in _lines(result.output)


def test_section_is_after_options_and_before_epilog():
    result = CliRunner().invoke(_tool(), ["deploy", "--help"])
    lines = _lines(result.output)
    assert lines.index("Options:") < lines.index("Examples:") < lines.index("Deployments are logged.")


def test_group_examples_follow_commands_section():
    result = CliRunner().invoke(_tool(), ["--help"])
    assert result.exit_code == 0, result.output
    lines = _lines(result.output)
    assert lines.index("Commands:") < lines.index("Examples:") < lines.index("See the docs for more.")
    assert "$ tool deploy --env prod" in lines


def test_examples_do_not_leak_into_command_listing():
    result = CliRunner().invoke(_tool(), ["--help"])
    lines = _lines(result.output)
    commands = lines[lines.index("Commands:") + 1 : lines.index("Examples:")]
    assert all("$" not in line and "--env" not in line for line in commands)
    assert any(line.startswith("deploy") and "Deploy the application." in line for line in commands)


def test_empty_examples_render_no_section():
    result = CliRunner().invoke(_tool(), ["status", "--help"])
    assert result.exit_code == 0, result.output
    assert "Examples:" not in result.output


def test_long_invocations_are_not_wrapped():
    long_args = " ".join(f"--define key{i}=value{i}" for i in range(12))

    @click.command(examples=[long_args])
    @click.option("--define", multiple=True)
    def build(define):
        pass

    result = CliRunner().invoke(build, ["--help"], terminal_width=60)
    assert result.exit_code == 0, result.output
    assert f"$ build {long_args}" in _lines(result.output)


def test_examples_attribute_is_normalised():
    tool = _tool()
    assert tool.examples == [(None, "deploy --env prod")]
    deploy = tool.commands["deploy"]
    assert deploy.examples == [
        ("Deploy the current branch to staging:", "--env staging"),
        (None, "--env prod --dry-run"),
    ]
    assert tool.commands["status"].examples == []
    assert click.Command("plain").examples == []


def test_format_examples_is_public_and_silent_without_examples():
    command = click.Command("quiet", examples=[])
    ctx = click.Context(command, info_name="quiet")
    formatter = ctx.make_formatter()
    command.format_examples(ctx, formatter)
    assert formatter.getvalue() == ""
'''
