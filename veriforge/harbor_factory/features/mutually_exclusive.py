"""Feature: declarative mutually exclusive parameter groups on commands."""

from __future__ import annotations

from typing import List

from ...models import PatchOp
from .base import TEST_PREAMBLE, FeatureRecipe, InstructionSpec, Mutant, register, replace

CORE = "src/click/core.py"


@register
class MutuallyExclusiveOptions(FeatureRecipe):
    recipe_id = "mutually_exclusive_options"
    slug = "mutually-exclusive-options"
    title = "Declarative mutually exclusive parameter groups"
    category = "parameter-constraints"
    difficulty = "medium"
    summary = ("Let a command declare groups of parameters that cannot be supplied "
               "together; Click rejects such invocations with a usage error (exit 2).")
    keywords = ["click", "cli", "options", "validation", "mutually-exclusive",
                "parameter-source"]
    new_api = ["mutually_exclusive"]
    integration_points = [
        "click.core.Command.__init__", "click.core.Command.parse_args",
        "click.core.Context.get_parameter_source",
        "click.core.Parameter.get_error_hint",
    ]
    interaction_kinds = ["cli-invoke", "usage-error", "envvar", "default-map",
                         "construction-error"]
    estimated_minutes = 60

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
                "        mutually_exclusive: cabc.Sequence[cabc.Sequence[str]] | None = None,\n"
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
                "        #: Groups of parameter names of which at most one may be supplied\n"
                "        #: explicitly (command line or environment) per invocation.\n"
                "        self.mutually_exclusive: list[tuple[str, ...]] = []\n"
                "        known_names = {param.name for param in self.params}\n"
                "\n"
                "        for group in mutually_exclusive or ():\n"
                "            names = (group,) if isinstance(group, str) else tuple(group)\n"
                "\n"
                "            if len(names) < 2:\n"
                "                raise ValueError(\n"
                "                    \"A mutually exclusive group needs at least two\"\n"
                "                    f\" parameter names, got {names!r}.\"\n"
                "                )\n"
                "\n"
                "            unknown = [n for n in names if n not in known_names]\n"
                "\n"
                "            if unknown:\n"
                "                raise ValueError(\n"
                "                    \"Unknown parameter name(s) in mutually exclusive group\"\n"
                "                    f\" {names!r}: {', '.join(map(repr, unknown))}.\"\n"
                "                )\n"
                "\n"
                "            self.mutually_exclusive.append(names)\n"
                "\n"
                "    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:\n"
                "        return {\n"
                '            "name": self.name,\n',
            ),
            replace(
                CORE,
                "        for name, value in ctx.params.items():\n"
                "            if value is UNSET:\n"
                "                ctx.params[name] = None\n"
                "\n"
                "        if args and not ctx.allow_extra_args and not ctx.resilient_parsing:\n",
                "        for name, value in ctx.params.items():\n"
                "            if value is UNSET:\n"
                "                ctx.params[name] = None\n"
                "\n"
                "        if self.mutually_exclusive and not ctx.resilient_parsing:\n"
                "            self._check_mutually_exclusive(ctx)\n"
                "\n"
                "        if args and not ctx.allow_extra_args and not ctx.resilient_parsing:\n",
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
                "    def _check_mutually_exclusive(self, ctx: Context) -> None:\n"
                "        \"\"\"Fail if more than one member of a mutually exclusive group was\n"
                "        supplied on the command line or through the environment.\"\"\"\n"
                "        explicit = (ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT)\n"
                "        params = self.get_params(ctx)\n"
                "\n"
                "        for group in self.mutually_exclusive:\n"
                "            supplied = [\n"
                "                param\n"
                "                for param in params\n"
                "                if param.name in group\n"
                "                and ctx.get_parameter_source(param.name) in explicit  # type: ignore[arg-type]\n"
                "            ]\n"
                "\n"
                "            if len(supplied) > 1:\n"
                "                hints = \", \".join(param.get_error_hint(ctx) for param in supplied)\n"
                "                raise UsageError(\n"
                "                    _(\n"
                "                        \"Mutually exclusive options cannot be used together:\"\n"
                "                        \" {hints}.\"\n"
                "                    ).format(hints=hints),\n"
                "                    ctx=ctx,\n"
                "                )\n",
            ),
        ]

    def instruction(self) -> InstructionSpec:
        return InstructionSpec(
            objective=(
                "Add **declarative mutually exclusive parameter groups** to Click commands, "
                "so a CLI author can state that options such as `--json`, `--yaml` and "
                "`--csv` cannot be combined, and Click enforces it during parsing."
            ),
            context=(
                "Click tracks where every parameter value came from: "
                "`Context.get_parameter_source(name)` returns a `click.core.ParameterSource` "
                "(`COMMANDLINE`, `ENVIRONMENT`, `DEFAULT`, `DEFAULT_MAP`, `PROMPT`). "
                "Parameters are processed in `Command.parse_args`. Today, authors who need "
                "\"either A or B but not both\" write ad-hoc callbacks or validate inside the "
                "command body, which duplicates logic, produces inconsistent error messages "
                "and runs too late (after other parameters' callbacks). Third-party "
                "extensions exist only because Click has no built-in support."
            ),
            current_behaviour=(
                "`click.Command`, `@click.command` and `@click.group` do not accept a "
                "`mutually_exclusive` argument (passing one raises `TypeError`), and Click "
                "has no way to declare that parameters conflict."
            ),
            requirements=[
                "`click.Command.__init__` accepts a new keyword argument "
                "`mutually_exclusive: Sequence[Sequence[str]] | None = None`. Each inner "
                "sequence is a *group* of parameter names: the Python identifiers stored in "
                "`Parameter.name` (for `--dry-run` that is `dry_run`). The decorators "
                "`@click.command(...)` and `@click.group(...)` forward it, and since "
                "`click.Group` subclasses `click.Command`, groups support it too.",
                "The normalised groups are available as `command.mutually_exclusive`, a "
                "`list` of `tuple[str, ...]` in declaration order (empty list by default).",
                "Construction-time validation raises `ValueError` when a group has fewer than "
                "two names, or names a parameter that is not one of the command's "
                "parameters (`command.params` at construction time).",
                "A parameter counts as *supplied* only when its value came from the command "
                "line (`ParameterSource.COMMANDLINE`) or from an environment variable "
                "(`ParameterSource.ENVIRONMENT`). Values coming from defaults or from the "
                "context's `default_map` never count.",
                "During parsing (after all parameters have been processed, before the "
                "command callback runs, and for groups before any subcommand runs), if "
                "two or more members of the same group were supplied, Click raises "
                "`click.UsageError`, so the CLI exits with status 2 and prints the usage "
                "line followed by the error.",
                "The error message contains the phrase `mutually exclusive` and identifies "
                "every supplied member of the violated group by its error hint "
                "(`Parameter.get_error_hint(ctx)`, e.g. `'--json'`), listed in the order "
                "the parameters are declared on the command (not the order they were "
                "typed). Members that were not supplied are not mentioned. Recommended "
                "format: `Mutually exclusive options cannot be used together: '--json', "
                "'--yaml'.`",
                "Groups are independent of each other: supplying one member from each of "
                "two different groups is allowed.",
                "The check is skipped during resilient parsing (shell completion).",
            ],
            expected_behaviour=(
                "```python\n"
                "@click.command(mutually_exclusive=[(\"as_json\", \"as_yaml\")])\n"
                "@click.option(\"--json\", \"as_json\", is_flag=True)\n"
                "@click.option(\"--yaml\", \"as_yaml\", is_flag=True)\n"
                "def export(as_json, as_yaml):\n"
                "    ...\n"
                "```\n\n"
                "`export --json` and `export --yaml` work; `export --yaml --json` exits with "
                "status 2 and prints `Error: Mutually exclusive options cannot be used "
                "together: '--json', '--yaml'.`"
            ),
            acceptance_criteria=[
                "Supplying two or more members of a group exits with status 2 and an error "
                "naming exactly the supplied members, in declaration order, containing "
                "`mutually exclusive`.",
                "Supplying zero or one member of each group behaves exactly as before.",
                "Environment-variable values count as supplied; defaults and `default_map` "
                "values do not.",
                "Groups (`@click.group`) enforce their own constraints before any subcommand "
                "runs.",
                "Invalid group declarations raise `ValueError` at construction.",
                "`--help` keeps working for commands with constraints.",
                "All existing Click tests keep passing.",
            ],
            constraints=[
                "Implement the feature in Click's source under `src/click/`; only changes "
                "under `src/click/` are evaluated.",
                "Do not change parsing behaviour for commands that do not declare "
                "`mutually_exclusive`.",
                "New keyword arguments must be optional; existing signatures stay compatible.",
            ],
            compatibility=[
                "Existing commands, options, callbacks, prompts and shell completion must "
                "behave as before.",
                "`import click` must not start importing additional modules "
                "(`tests/test_imports.py` enforces an allowlist).",
                "`Command.to_info_dict()` must keep returning exactly the keys it returns "
                "today: `tests/test_info_dict.py` compares its output exactly.",
            ],
        )

    def test_source(self) -> str:
        return TEST_PREAMBLE.format(task="mutually-exclusive-options") + _TESTS

    def mutants(self) -> List[Mutant]:
        return [
            Mutant(
                "defaults-count-as-supplied",
                "values coming from defaults/default_map are treated as user-supplied",
                [replace(CORE,
                         "        explicit = (ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT)\n",
                         "        explicit = tuple(ParameterSource)\n")],
            ),
            Mutant(
                "environment-ignored",
                "values supplied through environment variables are not counted",
                [replace(CORE,
                         "        explicit = (ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT)\n",
                         "        explicit = (ParameterSource.COMMANDLINE,)\n")],
            ),
            Mutant(
                "no-declaration-validation",
                "unknown parameter names in a group are silently accepted",
                [replace(CORE,
                         "            if unknown:\n"
                         "                raise ValueError(\n",
                         "            if unknown and False:\n"
                         "                raise ValueError(\n")],
            ),
            Mutant(
                "only-first-conflict-named",
                "the error message names only the first supplied member",
                [replace(CORE,
                         "                hints = \", \".join(param.get_error_hint(ctx) for param in supplied)\n",
                         "                hints = supplied[0].get_error_hint(ctx)\n")],
            ),
        ]


_TESTS = r'''import click
import pytest
from click.testing import CliRunner


def _export_command(groups=(("as_json", "as_yaml", "as_csv"),), **settings):
    @click.command(mutually_exclusive=list(groups), context_settings=settings)
    @click.option("--json", "as_json", is_flag=True, envvar="EXPORT_JSON")
    @click.option("--yaml", "as_yaml", is_flag=True)
    @click.option("--csv", "as_csv", is_flag=True)
    @click.option("--output", default="-", show_default=True)
    @click.option("--compress", is_flag=True)
    def export(as_json, as_yaml, as_csv, output, compress):
        click.echo(f"json={as_json} yaml={as_yaml} csv={as_csv} output={output}")

    return export


def test_two_members_supplied_is_a_usage_error():
    result = CliRunner().invoke(_export_command(), ["--json", "--yaml"])
    assert result.exit_code == 2
    assert "mutually exclusive" in result.output.lower()
    assert "'--json'" in result.output
    assert "'--yaml'" in result.output
    assert "Usage:" in result.output
    assert "json=" not in result.output


def test_unsupplied_members_are_not_named():
    result = CliRunner().invoke(_export_command(), ["--json", "--yaml"])
    error_lines = [line for line in result.output.splitlines() if "mutually exclusive" in line.lower()]
    assert error_lines
    assert "'--csv'" not in error_lines[0]


def test_members_listed_in_declaration_order():
    result = CliRunner().invoke(_export_command(), ["--csv", "--yaml", "--json"])
    assert result.exit_code == 2
    line = next(l for l in result.output.splitlines() if "mutually exclusive" in l.lower())
    assert line.index("'--json'") < line.index("'--yaml'") < line.index("'--csv'")


@pytest.mark.parametrize("args", [[], ["--json"], ["--yaml"], ["--csv", "--compress"]])
def test_zero_or_one_member_is_accepted(args):
    result = CliRunner().invoke(_export_command(), args)
    assert result.exit_code == 0, result.output
    assert result.output.startswith("json=")


def test_defaults_do_not_count_as_supplied():
    @click.command(mutually_exclusive=[("level", "quiet")])
    @click.option("--level", default=3)
    @click.option("--quiet", is_flag=True)
    def cli(level, quiet):
        click.echo(f"level={level} quiet={quiet}")

    result = CliRunner().invoke(cli, ["--quiet"])
    assert result.exit_code == 0, result.output
    assert result.output == "level=3 quiet=True\n"


def test_default_map_values_do_not_count_as_supplied():
    command = _export_command(default_map={"as_yaml": True})
    result = CliRunner().invoke(command, ["--json"])
    assert result.exit_code == 0, result.output
    assert "json=True yaml=True" in result.output


def test_environment_values_count_as_supplied():
    result = CliRunner().invoke(_export_command(), ["--yaml"], env={"EXPORT_JSON": "1"})
    assert result.exit_code == 2
    assert "mutually exclusive" in result.output.lower()
    assert "'--json'" in result.output and "'--yaml'" in result.output


def test_groups_are_independent():
    command = _export_command(groups=[("as_json", "as_yaml"), ("as_csv", "compress")])
    ok = CliRunner().invoke(command, ["--json", "--csv"])
    assert ok.exit_code == 0, ok.output
    bad = CliRunner().invoke(command, ["--csv", "--compress"])
    assert bad.exit_code == 2
    assert "'--csv'" in bad.output and "'--compress'" in bad.output


def test_group_enforces_constraint_before_subcommand_runs():
    calls = []

    @click.group(mutually_exclusive=[("verbose", "quiet")])
    @click.option("--verbose", is_flag=True)
    @click.option("--quiet", is_flag=True)
    def cli(verbose, quiet):
        calls.append("group")

    @cli.command()
    def sync():
        calls.append("sync")

    result = CliRunner().invoke(cli, ["--verbose", "--quiet", "sync"])
    assert result.exit_code == 2
    assert "mutually exclusive" in result.output.lower()
    assert calls == []
    ok = CliRunner().invoke(cli, ["--quiet", "sync"])
    assert ok.exit_code == 0, ok.output
    assert calls == ["group", "sync"]


def test_positional_arguments_can_be_members():
    @click.command(mutually_exclusive=[("path", "stdin")])
    @click.argument("path", required=False)
    @click.option("--stdin", is_flag=True)
    def cli(path, stdin):
        click.echo(f"path={path} stdin={stdin}")

    assert CliRunner().invoke(cli, ["file.txt"]).exit_code == 0
    result = CliRunner().invoke(cli, ["file.txt", "--stdin"])
    assert result.exit_code == 2
    assert "mutually exclusive" in result.output.lower()


def test_help_still_works():
    result = CliRunner().invoke(_export_command(), ["--json", "--yaml", "--help"])
    assert result.exit_code == 0, result.output
    assert "--json" in result.output and "Usage:" in result.output


def test_normalised_groups_attribute():
    command = _export_command(groups=[["as_json", "as_yaml"]])
    assert command.mutually_exclusive == [("as_json", "as_yaml")]
    assert click.Command("plain").mutually_exclusive == []


def test_unknown_parameter_name_rejected():
    with pytest.raises(ValueError):
        click.Command(
            "cli",
            params=[click.Option(["--json"]), click.Option(["--yaml"])],
            mutually_exclusive=[("json", "xml")],
        )


def test_single_member_group_rejected():
    with pytest.raises(ValueError):
        click.Command("cli", params=[click.Option(["--json"])], mutually_exclusive=[("json",)])
'''
