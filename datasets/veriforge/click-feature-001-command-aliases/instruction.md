# First-class command aliases for groups

You are working in the `pallets/click` repository (Click 8.5.1), checked out at `/app` at commit `57d9ac6c2cf793217c7d7b5386281539f17d701c`. Click is installed in editable mode, so your changes take effect immediately, and `pytest` is available (`cd /app && python -m pytest`).

## Objective

Add first-class **command aliases** to Click: a command can declare alternative names, and the group it is registered with accepts any of them on the command line.

## Background

Click groups (`click.Group`) map exported subcommand names to `click.Command` objects through `Group.add_command`, `Group.get_command`, `Group.resolve_command` and `Group.list_commands`, and render the "Commands" section of `--help` in `Group.format_commands`. Click's documentation currently tells users to subclass `Group` and override `get_command` to get aliases (see "Command Aliases" in `docs/extending-click.md`); there is no built-in way for a command to declare its own alternative names. Tools such as `git` (`git ci`), `pip` and `kubectl` (`kubectl get po`) rely on short aliases for frequently used subcommands.

## Current behaviour

`click.Command`, `@click.command`, `@group.command`, `@click.group` and `@group.group` do not accept an `aliases` argument (passing one raises `TypeError`). A group only recognises the exact names commands are registered under.

## Requirements

1. `click.Command.__init__` accepts a new keyword argument `aliases: Sequence[str] | None = None`. The value is stored on the command as `command.aliases`, a `list[str]` in declaration order (an empty list when no aliases are given). Because `click.Group` subclasses `click.Command`, groups accept it too, and so do the `@click.command`, `@click.group`, `@group.command` and `@group.group` decorators (which forward keyword arguments to the command class).
2. Passing a single string as `aliases` (for example `aliases="ls"`) raises `TypeError` when the command is constructed.
3. When a command is registered with a group, whether through `Group.add_command(cmd, name=None)`, a decorator, or the `commands=` argument of the `Group` constructor (mapping or list form), each of its aliases is registered with that group as well.
4. `Group.get_command(ctx, name)` returns the command when `name` is either the name the command was registered under or one of its aliases. Registered names always take precedence over aliases.
5. Invoking a command through an alias runs exactly the same command. The group's context reports the *registered* name, not the alias, in `ctx.invoked_subcommand`, and the subcommand's context uses the registered name as its `info_name` (so usage lines and error messages show `Usage: cli list ...` even when the user typed `cli ls`).
6. `Group.list_commands(ctx)` is unchanged: it returns registered names only, never aliases.
7. In the group's `--help` output, the row of a command that has aliases shows the registered name followed by its aliases in parentheses, separated by a comma and a space, in declaration order, e.g. `list (ls, l)`. Rows of commands without aliases are unchanged and aliases never get rows of their own.
8. Conflicts are rejected with `ValueError` at registration time and leave the group unchanged: an alias that is already the registered name of a *different* command, an alias that is already an alias of a *different* command, and registering a command under a name that is already an alias of a different command. Registering the same command object again is allowed.
9. Aliases work for nested groups as well, e.g. `@cli.group(aliases=["r"])` lets users run `cli r <subcommand>`.

## Example

```python
import click

@click.group()
@click.pass_context
def cli(ctx):
    pass

@cli.command(aliases=["ls", "l"])
def list():
    """List items."""
    click.echo("listing")
```

`cli ls` and `cli l` both print `listing`; inside `cli`, `ctx.invoked_subcommand == "list"`. `cli --help` shows a single row `list (ls, l)  List items.` in the Commands section.

## Acceptance criteria

- Commands can be invoked through every declared alias, with the same result as invoking them by their registered name.
- `ctx.invoked_subcommand` and the subcommand's usage line use the registered name when an alias was typed.
- `--help` lists each command once, formatted as `name (alias1, alias2)` when it has aliases.
- `Group.get_command` resolves aliases; `Group.list_commands` does not include them.
- Aliases of commands passed to `Group(commands=...)` and to `add_command` are registered.
- Conflicting aliases or names raise `ValueError`; `aliases="x"` raises `TypeError`.
- All existing Click tests keep passing.

## Constraints

- Implement the feature in Click's source under `src/click/`; only changes under `src/click/` are evaluated.
- Do not change the behaviour of commands and groups that do not use aliases.
- Keep the public signatures of existing methods compatible (new keyword arguments must be optional).

## Compatibility

- Existing `Group` subclasses that override `get_command`/`list_commands` (for example lazily loaded groups) must keep working.
- `import click` must not start importing additional modules (`tests/test_imports.py` enforces an allowlist).
- `Command.to_info_dict()` must keep returning exactly the keys it returns today: `tests/test_info_dict.py` compares its output exactly.

## How your work is evaluated

After you finish, the contents of `src/` are copied into a fresh container built from the same baseline, where hidden feature tests for the requirements above and the relevant existing Click tests are run. Existing tests must keep passing. You may add or update tests and documentation in the repository, but only changes under `src/click/` are evaluated.
