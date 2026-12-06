# Usage examples section in command help

You are working in the `pallets/click` repository (Click 8.5.1), checked out at `/app` at commit `57d9ac6c2cf793217c7d7b5386281539f17d701c`. Click is installed in editable mode, so your changes take effect immediately, and `pytest` is available (`cd /app && python -m pytest`).

## Objective

Let Click commands declare **usage examples** that are rendered in a dedicated `Examples` section of their `--help` page.

## Background

A command's help page is assembled by `Command.format_help`, which calls `format_usage`, `format_help_text`, `format_arguments`, `format_options` (for groups this also writes the `Commands` section) and `format_epilog`, using `click.HelpFormatter` (`section`, `write_text`, `write_paragraph`, `indentation`). Today CLI authors who want examples stuff them into the docstring or the epilog, where Click re-wraps them (breaking long invocations), they are not prefixed with the actual command path of nested subcommands, and they are invisible to tooling that reads `Command.to_info_dict`.

## Current behaviour

`click.Command`, `@click.command`, `@click.group` and `@group.command` do not accept an `examples` argument (passing one raises `TypeError`).

## Requirements

1. `click.Command.__init__` accepts a new keyword argument `examples: Sequence[str | tuple[str, str]] | None = None`. The decorators forward it, and groups support it because `click.Group` subclasses `click.Command`. Each example is either an invocation string (the arguments after the command path, e.g. `"--env staging"`) or a `(description, invocation)` tuple.
2. Add a public method `Command.format_examples(ctx, formatter)` and call it from `Command.format_help` after `format_options` and before `format_epilog`. It writes nothing when there are no examples.
3. The section heading is `Examples:` (via `formatter.section`). Examples are rendered in declaration order, separated by blank lines. An example with a description writes the description text first and the invocation on the next line, one indentation level deeper.
4. Each invocation line is `$ <full command path> <invocation>`, where the command path is `ctx.command_path` (for a subcommand this includes the parent group, e.g. `$ tool deploy --env prod`). Invocation lines are never wrapped, however long they are.
5. Consequently the `Examples` section appears after `Options` (and, for groups, after `Commands`) and before the epilog.
6. Examples never appear in short help text or in a parent group's `Commands` listing.
7. The normalised examples are stored on the command as `command.examples`: a `list` of `(description, invocation)` tuples in declaration order, where `description` is `None` for plain invocation strings (empty list by default).

## Example

```python
@click.group()
def tool():
    pass

@tool.command(examples=[
    ("Deploy the current branch to staging:", "--env staging"),
    "--env prod --dry-run",
])
@click.option("--env")
@click.option("--dry-run", is_flag=True)
def deploy(env, dry_run):
    """Deploy the application."""
```

`tool deploy --help` ends with:

```
Examples:
  Deploy the current branch to staging:
    $ tool deploy --env staging

  $ tool deploy --env prod --dry-run
```

## Acceptance criteria

- Commands with examples show an `Examples:` section with one `$ <command path> <invocation>` line per example, in order.
- Descriptions precede their invocation lines.
- The section sits after Options/Commands and before the epilog; nested subcommands use their full command path.
- Long invocation lines are not wrapped.
- Commands without examples render exactly as before; examples do not leak into short help or command listings.
- `command.examples` holds the normalised `(description | None, invocation)` pairs.
- All existing Click tests keep passing.

## Constraints

- Implement the feature in Click's source under `src/click/`; only changes under `src/click/` are evaluated.
- Do not change the help output of commands that declare no examples.
- New keyword arguments must be optional.

## Compatibility

- Subclasses that override `format_help`, `format_options` or `format_epilog` must keep working.
- `import click` must not start importing additional modules (`tests/test_imports.py` enforces an allowlist).
- `Command.to_info_dict()` must keep returning exactly the keys it returns today: `tests/test_info_dict.py` compares its output exactly.

## How your work is evaluated

After you finish, the contents of `src/` are copied into a fresh container built from the same baseline, where hidden feature tests for the requirements above and the relevant existing Click tests are run. Existing tests must keep passing. You may add or update tests and documentation in the repository, but only changes under `src/click/` are evaluated.
