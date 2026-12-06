# Opt-in response files for command-line arguments

You are working in the `pallets/click` repository (Click 8.5.1), checked out at `/app` at commit `57d9ac6c2cf793217c7d7b5386281539f17d701c`. Click is installed in editable mode, so your changes take effect immediately, and `pytest` is available (`cd /app && python -m pytest`).

## Objective

Add opt-in **response files** to Click: when a command enables them, an argument such as `@build-flags.txt` is replaced by the arguments stored in that file before parsing, as compilers, `argparse` (`fromfile_prefix_chars`) and many build tools do.

## Background

Click parses the argument list of a command in `Command.parse_args(ctx, args)`; `Group.parse_args` delegates to it and hands the remaining tokens to the selected subcommand. Long invocations (dozens of `--define` options in CI, Windows command-line length limits, reproducible tool presets checked into a repository) are hard to manage on a single command line. Click has no equivalent of argparse's `fromfile_prefix_chars`.

## Current behaviour

`click.Command`, `@click.command` and `@click.group` do not accept a `response_file_prefix` argument (passing one raises `TypeError`); a token like `@args.txt` is always an ordinary value.

## Requirements

1. `click.Command.__init__` accepts a new keyword argument `response_file_prefix: str | None = None`, stored as `command.response_file_prefix`. `@click.command(...)` and `@click.group(...)` forward it; `click.Group` supports it because it subclasses `click.Command`. `None` (the default) disables the feature and leaves parsing exactly as it is today.
2. An empty string, or a prefix containing whitespace, raises `ValueError` when the command is constructed.
3. When enabled, before options and arguments are parsed, every argument token that starts with the prefix *and is longer than the prefix* is replaced, in place, by the tokens read from the file whose path is the rest of the token (relative paths are relative to the current working directory). A token equal to the prefix alone (e.g. `@`) is an ordinary value.
4. A response file is read as UTF-8 text and split with shell-like rules, exactly like `shlex.split(text, comments=True)`: whitespace and newlines separate tokens, quotes group words (`--name "Ada Lovelace"`), and `#` starts a comment that runs to the end of the line.
5. Expansion is recursive: tokens read from a response file are expanded the same way. A file that includes itself, directly or through other files, raises `click.UsageError` (exit status 2) whose message contains the word `recursively` and the offending file name.
6. A response file that cannot be read (missing, unreadable, a directory) raises `click.UsageError` (exit status 2) whose message contains the file name as given.
7. A standalone `--` token ends expansion: it and every token after it (including tokens that follow it inside a response file) are passed through unchanged.
8. For a group with a prefix, expansion applies to every token the group receives, including the tokens that select and configure subcommands (so a response file may contain `deploy --env prod`).
9. Any non-whitespace prefix works (e.g. `+`); with `response_file_prefix="+"` the token `@x` is an ordinary value.

## Example

With `@click.command(response_file_prefix="@")` and a file `flags.txt` containing

```
--name "Ada Lovelace"   # who to greet
--count 2
```

running `greet @flags.txt --loud` behaves exactly like `greet --name 'Ada Lovelace' --count 2 --loud`.

## Acceptance criteria

- Response-file tokens are replaced in place with the file's shell-split tokens, honouring quotes and comments.
- Nested response files are expanded; self-inclusion is a usage error mentioning `recursively`.
- Unreadable response files are a usage error naming the file.
- Tokens after a standalone `--` are never expanded.
- Groups expand tokens for their subcommands.
- Invalid prefixes raise `ValueError`; the default (`None`) changes nothing.
- All existing Click tests keep passing.

## Constraints

- Implement the feature in Click's source under `src/click/`; only changes under `src/click/` are evaluated.
- Use only the Python standard library.
- Do not change the parsing behaviour of commands that do not set `response_file_prefix`.

## Compatibility

- `import click` must not start importing additional modules at import time. `tests/test_imports.py` enforces an allowlist, and `shlex` is **not** on it, so any new standard-library dependency must be imported lazily.
- `Command.to_info_dict()` must keep returning exactly the keys it returns today: `tests/test_info_dict.py` compares its output exactly.

## How your work is evaluated

After you finish, the contents of `src/` are copied into a fresh container built from the same baseline, where hidden feature tests for the requirements above and the relevant existing Click tests are run. Existing tests must keep passing. You may add or update tests and documentation in the repository, but only changes under `src/click/` are evaluated.
