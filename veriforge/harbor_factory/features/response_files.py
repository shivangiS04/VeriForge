"""Feature: opt-in response-file expansion of command-line arguments (``@args.txt``)."""

from __future__ import annotations

from typing import List

from ...models import PatchOp
from .base import TEST_PREAMBLE, FeatureRecipe, InstructionSpec, Mutant, register, replace

CORE = "src/click/core.py"


@register
class ResponseFiles(FeatureRecipe):
    recipe_id = "response_files"
    slug = "response-files"
    title = "Opt-in response files for command-line arguments"
    category = "argument-parsing"
    difficulty = "hard"
    summary = ("Let a command opt in to response files: a token such as @args.txt is "
               "replaced by the shell-split arguments stored in that file, recursively.")
    keywords = ["click", "cli", "parser", "response-files", "argfile", "arguments"]
    new_api = ["response_file_prefix"]
    integration_points = [
        "click.core.Command.__init__", "click.core.Command.parse_args",
        "click.core.Group.parse_args", "click.exceptions.UsageError",
    ]
    interaction_kinds = ["cli-invoke", "filesystem", "usage-error", "group-dispatch",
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
                "        response_file_prefix: str | None = None,\n"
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
                "        if response_file_prefix is not None and (\n"
                "            not response_file_prefix\n"
                "            or any(ch.isspace() for ch in response_file_prefix)\n"
                "        ):\n"
                "            raise ValueError(\n"
                "                \"'response_file_prefix' must be a non-empty string without\"\n"
                "                \" whitespace.\"\n"
                "            )\n"
                "\n"
                "        #: When set, arguments starting with this prefix name response\n"
                "        #: files whose contents replace them before parsing.\n"
                "        self.response_file_prefix = response_file_prefix\n"
                "\n"
                "    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:\n",
            ),
            replace(
                CORE,
                "    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:\n"
                "        if not args and self.no_args_is_help and not ctx.resilient_parsing:\n"
                "            raise NoArgsIsHelpError(ctx)\n"
                "\n"
                "        parser = self.make_parser(ctx)\n",
                "    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:\n"
                "        if self.response_file_prefix is not None:\n"
                "            args = self._expand_response_files(ctx, args)\n"
                "\n"
                "        if not args and self.no_args_is_help and not ctx.resilient_parsing:\n"
                "            raise NoArgsIsHelpError(ctx)\n"
                "\n"
                "        parser = self.make_parser(ctx)\n",
            ),
            replace(
                CORE,
                "        ctx.args = args\n"
                "        ctx._opt_prefixes.update(parser._opt_prefixes)\n"
                "        return args\n",
                "        ctx.args = args\n"
                "        ctx._opt_prefixes.update(parser._opt_prefixes)\n"
                "        return args\n"
                "\n"
                "    def _expand_response_files(self, ctx: Context, args: list[str]) -> list[str]:\n"
                "        \"\"\"Replace every ``<prefix><path>`` token with the shell-split\n"
                "        contents of ``path``, recursively. Tokens after a standalone ``--``\n"
                "        are left alone.\"\"\"\n"
                "        import shlex  # Imported lazily to keep ``import click`` light.\n"
                "\n"
                "        prefix = t.cast(str, self.response_file_prefix)\n"
                "        expanded: list[str] = []\n"
                "        literal = False\n"
                "\n"
                "        def expand(tokens: cabc.Iterable[str], active: tuple[str, ...]) -> None:\n"
                "            nonlocal literal\n"
                "\n"
                "            for token in tokens:\n"
                "                if literal:\n"
                "                    expanded.append(token)\n"
                "                    continue\n"
                "\n"
                "                if token == \"--\":\n"
                "                    literal = True\n"
                "                    expanded.append(token)\n"
                "                    continue\n"
                "\n"
                "                if not (\n"
                "                    isinstance(token, str)\n"
                "                    and token.startswith(prefix)\n"
                "                    and len(token) > len(prefix)\n"
                "                ):\n"
                "                    expanded.append(token)\n"
                "                    continue\n"
                "\n"
                "                path = token[len(prefix) :]\n"
                "                key = os.path.realpath(path)\n"
                "\n"
                "                if key in active:\n"
                "                    raise UsageError(\n"
                "                        _(\"Response file {name!r} includes itself recursively.\")\n"
                "                        .format(name=path),\n"
                "                        ctx=ctx,\n"
                "                    )\n"
                "\n"
                "                try:\n"
                "                    with open(path, encoding=\"utf-8\") as f:\n"
                "                        content = f.read()\n"
                "                except OSError as e:\n"
                "                    raise UsageError(\n"
                "                        _(\"Could not read response file {name!r}: {error}\").format(\n"
                "                            name=path, error=e.strerror or e\n"
                "                        ),\n"
                "                        ctx=ctx,\n"
                "                    ) from None\n"
                "\n"
                "                expand(shlex.split(content, comments=True), (*active, key))\n"
                "\n"
                "        expand(args, ())\n"
                "        return expanded\n",
            ),
        ]

    def instruction(self) -> InstructionSpec:
        return InstructionSpec(
            objective=(
                "Add opt-in **response files** to Click: when a command enables them, an "
                "argument such as `@build-flags.txt` is replaced by the arguments stored in "
                "that file before parsing, as compilers, `argparse` (`fromfile_prefix_chars`) "
                "and many build tools do."
            ),
            context=(
                "Click parses the argument list of a command in `Command.parse_args(ctx, "
                "args)`; `Group.parse_args` delegates to it and hands the remaining tokens to "
                "the selected subcommand. Long invocations (dozens of `--define` options in "
                "CI, Windows command-line length limits, reproducible tool presets checked "
                "into a repository) are hard to manage on a single command line. Click has no "
                "equivalent of argparse's `fromfile_prefix_chars`."
            ),
            current_behaviour=(
                "`click.Command`, `@click.command` and `@click.group` do not accept a "
                "`response_file_prefix` argument (passing one raises `TypeError`); a token "
                "like `@args.txt` is always an ordinary value."
            ),
            requirements=[
                "`click.Command.__init__` accepts a new keyword argument "
                "`response_file_prefix: str | None = None`, stored as "
                "`command.response_file_prefix`. `@click.command(...)` and "
                "`@click.group(...)` forward it; `click.Group` supports it because it "
                "subclasses `click.Command`. `None` (the default) disables the feature and "
                "leaves parsing exactly as it is today.",
                "An empty string, or a prefix containing whitespace, raises `ValueError` "
                "when the command is constructed.",
                "When enabled, before options and arguments are parsed, every argument token "
                "that starts with the prefix *and is longer than the prefix* is replaced, in "
                "place, by the tokens read from the file whose path is the rest of the token "
                "(relative paths are relative to the current working directory). A token "
                "equal to the prefix alone (e.g. `@`) is an ordinary value.",
                "A response file is read as UTF-8 text and split with shell-like rules, "
                "exactly like `shlex.split(text, comments=True)`: whitespace and newlines "
                "separate tokens, quotes group words (`--name \"Ada Lovelace\"`), and `#` "
                "starts a comment that runs to the end of the line.",
                "Expansion is recursive: tokens read from a response file are expanded the "
                "same way. A file that includes itself, directly or through other files, "
                "raises `click.UsageError` (exit status 2) whose message contains the word "
                "`recursively` and the offending file name.",
                "A response file that cannot be read (missing, unreadable, a directory) "
                "raises `click.UsageError` (exit status 2) whose message contains the file "
                "name as given.",
                "A standalone `--` token ends expansion: it and every token after it "
                "(including tokens that follow it inside a response file) are passed through "
                "unchanged.",
                "For a group with a prefix, expansion applies to every token the group "
                "receives, including the tokens that select and configure subcommands (so a "
                "response file may contain `deploy --env prod`).",
                "Any non-whitespace prefix works (e.g. `+`); with `response_file_prefix=\"+\"` "
                "the token `@x` is an ordinary value.",
            ],
            expected_behaviour=(
                "With `@click.command(response_file_prefix=\"@\")` and a file `flags.txt` "
                "containing\n\n"
                "```\n"
                "--name \"Ada Lovelace\"   # who to greet\n"
                "--count 2\n"
                "```\n\n"
                "running `greet @flags.txt --loud` behaves exactly like "
                "`greet --name 'Ada Lovelace' --count 2 --loud`."
            ),
            acceptance_criteria=[
                "Response-file tokens are replaced in place with the file's shell-split "
                "tokens, honouring quotes and comments.",
                "Nested response files are expanded; self-inclusion is a usage error "
                "mentioning `recursively`.",
                "Unreadable response files are a usage error naming the file.",
                "Tokens after a standalone `--` are never expanded.",
                "Groups expand tokens for their subcommands.",
                "Invalid prefixes raise `ValueError`; the default (`None`) changes nothing.",
                "All existing Click tests keep passing.",
            ],
            constraints=[
                "Implement the feature in Click's source under `src/click/`; only changes "
                "under `src/click/` are evaluated.",
                "Use only the Python standard library.",
                "Do not change the parsing behaviour of commands that do not set "
                "`response_file_prefix`.",
            ],
            compatibility=[
                "`import click` must not start importing additional modules at import time. "
                "`tests/test_imports.py` enforces an allowlist, and `shlex` is **not** on "
                "it, so any new standard-library dependency must be imported lazily.",
                "`Command.to_info_dict()` must keep returning exactly the keys it returns "
                "today: `tests/test_info_dict.py` compares its output exactly.",
            ],
        )

    def test_source(self) -> str:
        return TEST_PREAMBLE.format(task="response-files") + _TESTS

    def mutants(self) -> List[Mutant]:
        return [
            Mutant(
                "double-dash-ignored",
                "tokens after a standalone -- are still expanded",
                [replace(CORE,
                         "                if token == \"--\":\n"
                         "                    literal = True\n",
                         "                if token == \"--\":\n"
                         "                    literal = False\n")],
            ),
            Mutant(
                "comments-not-stripped",
                "'#' comments inside response files become arguments",
                [replace(CORE,
                         "                expand(shlex.split(content, comments=True), (*active, key))\n",
                         "                expand(shlex.split(content), (*active, key))\n")],
            ),
            Mutant(
                "not-recursive",
                "tokens read from a response file are not expanded again",
                [replace(CORE,
                         "                expand(shlex.split(content, comments=True), (*active, key))\n",
                         "                expanded.extend(shlex.split(content, comments=True))\n")],
            ),
            Mutant(
                "bare-prefix-treated-as-file",
                "a token equal to the prefix alone is treated as a response file",
                [replace(CORE,
                         "                    and len(token) > len(prefix)\n",
                         "                    and len(token) >= len(prefix)\n")],
            ),
        ]


_TESTS = r'''import click
import pytest
from click.testing import CliRunner


def _greet(prefix="@"):
    @click.command(response_file_prefix=prefix)
    @click.option("--name", default="world")
    @click.option("--count", type=int, default=1)
    @click.option("--loud", is_flag=True)
    @click.argument("extra", nargs=-1)
    def greet(name, count, loud, extra):
        click.echo(f"name={name} count={count} loud={loud} extra={list(extra)}")

    return greet


def _write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_response_file_replaces_token(workdir):
    runner = CliRunner()
    _write("flags.txt", "--name Ada --count 3\n")
    result = runner.invoke(_greet(), ["@flags.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=Ada count=3 loud=False extra=[]\n"


def test_tokens_are_inserted_in_place(workdir):
    runner = CliRunner()
    _write("middle.txt", "b c\n")
    result = runner.invoke(_greet(), ["a", "@middle.txt", "d", "--loud"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=world count=1 loud=True extra=['a', 'b', 'c', 'd']\n"


def test_quotes_and_comments(workdir):
    runner = CliRunner()
    _write("flags.txt", '--name "Ada Lovelace"   # who to greet\n# a full comment line\n--count 2\n')
    result = runner.invoke(_greet(), ["@flags.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=Ada Lovelace count=2 loud=False extra=[]\n"


def test_nested_response_files_are_expanded(workdir):
    runner = CliRunner()
    _write("outer.txt", "--count 4 @inner.txt\n")
    _write("inner.txt", "--name Grace x\n")
    result = runner.invoke(_greet(), ["@outer.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=Grace count=4 loud=False extra=['x']\n"


@pytest.mark.parametrize("indirect", [False, True])
def test_recursive_inclusion_is_a_usage_error(indirect, workdir):
    runner = CliRunner()
    if indirect:
        _write("a.txt", "@b.txt\n")
        _write("b.txt", "@a.txt\n")
    else:
        _write("a.txt", "--loud @a.txt\n")
    result = runner.invoke(_greet(), ["@a.txt"])
    assert result.exit_code == 2
    assert "recursively" in result.output
    assert "a.txt" in result.output


def test_missing_response_file_is_a_usage_error(workdir):
    runner = CliRunner()
    result = runner.invoke(_greet(), ["@does-not-exist.txt"])
    assert result.exit_code == 2
    assert "does-not-exist.txt" in result.output
    assert "Usage:" in result.output


def test_double_dash_stops_expansion(workdir):
    runner = CliRunner()
    _write("flags.txt", "--loud\n")
    result = runner.invoke(_greet(), ["@flags.txt", "--", "@flags.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=world count=1 loud=True extra=['@flags.txt']\n"


def test_double_dash_inside_file_stops_expansion(workdir):
    runner = CliRunner()
    _write("flags.txt", "--loud -- @literal\n")
    result = runner.invoke(_greet(), ["@flags.txt", "@also-literal"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=world count=1 loud=True extra=['@literal', '@also-literal']\n"


def test_bare_prefix_is_an_ordinary_value():
    result = CliRunner().invoke(_greet(), ["@"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=world count=1 loud=False extra=['@']\n"


def test_custom_prefix(workdir):
    runner = CliRunner()
    _write("flags.txt", "--count 9\n")
    result = runner.invoke(_greet(prefix="+"), ["+flags.txt", "@flags.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "name=world count=9 loud=False extra=['@flags.txt']\n"


def test_group_expands_tokens_for_subcommands(workdir):
    @click.group(response_file_prefix="@")
    @click.option("--verbose", is_flag=True)
    def cli(verbose):
        click.echo(f"verbose={verbose}")

    @cli.command()
    @click.option("--env")
    def deploy(env):
        click.echo(f"deploy env={env}")

    runner = CliRunner()
    _write("deploy.txt", "--verbose deploy --env prod\n")
    result = runner.invoke(cli, ["@deploy.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "verbose=True\ndeploy env=prod\n"


def test_attribute_is_stored():
    assert click.Command("x", response_file_prefix="@").response_file_prefix == "@"
    assert click.Command("x").response_file_prefix is None


@pytest.mark.parametrize("prefix", ["", " ", "@ "])
def test_invalid_prefix_rejected(prefix):
    with pytest.raises(ValueError):
        click.Command("x", response_file_prefix=prefix)
'''
