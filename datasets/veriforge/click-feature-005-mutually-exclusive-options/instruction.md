# Declarative mutually exclusive parameter groups

You are working in the `pallets/click` repository (Click 8.5.1), checked out at `/app` at commit `57d9ac6c2cf793217c7d7b5386281539f17d701c`. Click is installed in editable mode, so your changes take effect immediately, and `pytest` is available (`cd /app && python -m pytest`).

## Objective

Add **declarative mutually exclusive parameter groups** to Click commands, so a CLI author can state that options such as `--json`, `--yaml` and `--csv` cannot be combined, and Click enforces it during parsing.

## Background

Click tracks where every parameter value came from: `Context.get_parameter_source(name)` returns a `click.core.ParameterSource` (`COMMANDLINE`, `ENVIRONMENT`, `DEFAULT`, `DEFAULT_MAP`, `PROMPT`). Parameters are processed in `Command.parse_args`. Today, authors who need "either A or B but not both" write ad-hoc callbacks or validate inside the command body, which duplicates logic, produces inconsistent error messages and runs too late (after other parameters' callbacks). Third-party extensions exist only because Click has no built-in support.

## Current behaviour

`click.Command`, `@click.command` and `@click.group` do not accept a `mutually_exclusive` argument (passing one raises `TypeError`), and Click has no way to declare that parameters conflict.

## Requirements

1. `click.Command.__init__` accepts a new keyword argument `mutually_exclusive: Sequence[Sequence[str]] | None = None`. Each inner sequence is a *group* of parameter names: the Python identifiers stored in `Parameter.name` (for `--dry-run` that is `dry_run`). The decorators `@click.command(...)` and `@click.group(...)` forward it, and since `click.Group` subclasses `click.Command`, groups support it too.
2. The normalised groups are available as `command.mutually_exclusive`, a `list` of `tuple[str, ...]` in declaration order (empty list by default).
3. Construction-time validation raises `ValueError` when a group has fewer than two names, or names a parameter that is not one of the command's parameters (`command.params` at construction time).
4. A parameter counts as *supplied* only when its value came from the command line (`ParameterSource.COMMANDLINE`) or from an environment variable (`ParameterSource.ENVIRONMENT`). Values coming from defaults or from the context's `default_map` never count.
5. During parsing (after all parameters have been processed, before the command callback runs, and for groups before any subcommand runs), if two or more members of the same group were supplied, Click raises `click.UsageError`, so the CLI exits with status 2 and prints the usage line followed by the error.
6. The error message contains the phrase `mutually exclusive` and identifies every supplied member of the violated group by its error hint (`Parameter.get_error_hint(ctx)`, e.g. `'--json'`), listed in the order the parameters are declared on the command (not the order they were typed). Members that were not supplied are not mentioned. Recommended format: `Mutually exclusive options cannot be used together: '--json', '--yaml'.`
7. Groups are independent of each other: supplying one member from each of two different groups is allowed.
8. The check is skipped during resilient parsing (shell completion).

## Example

```python
@click.command(mutually_exclusive=[("as_json", "as_yaml")])
@click.option("--json", "as_json", is_flag=True)
@click.option("--yaml", "as_yaml", is_flag=True)
def export(as_json, as_yaml):
    ...
```

`export --json` and `export --yaml` work; `export --yaml --json` exits with status 2 and prints `Error: Mutually exclusive options cannot be used together: '--json', '--yaml'.`

## Acceptance criteria

- Supplying two or more members of a group exits with status 2 and an error naming exactly the supplied members, in declaration order, containing `mutually exclusive`.
- Supplying zero or one member of each group behaves exactly as before.
- Environment-variable values count as supplied; defaults and `default_map` values do not.
- Groups (`@click.group`) enforce their own constraints before any subcommand runs.
- Invalid group declarations raise `ValueError` at construction.
- `--help` keeps working for commands with constraints.
- All existing Click tests keep passing.

## Constraints

- Implement the feature in Click's source under `src/click/`; only changes under `src/click/` are evaluated.
- Do not change parsing behaviour for commands that do not declare `mutually_exclusive`.
- New keyword arguments must be optional; existing signatures stay compatible.

## Compatibility

- Existing commands, options, callbacks, prompts and shell completion must behave as before.
- `import click` must not start importing additional modules (`tests/test_imports.py` enforces an allowlist).
- `Command.to_info_dict()` must keep returning exactly the keys it returns today: `tests/test_info_dict.py` compares its output exactly.

## How your work is evaluated

After you finish, the contents of `src/` are copied into a fresh container built from the same baseline, where hidden feature tests for the requirements above and the relevant existing Click tests are run. Existing tests must keep passing. You may add or update tests and documentation in the repository, but only changes under `src/click/` are evaluated.
