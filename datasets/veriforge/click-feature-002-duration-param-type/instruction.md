# Duration parameter type returning datetime.timedelta

You are working in the `pallets/click` repository (Click 8.5.1), checked out at `/app` at commit `57d9ac6c2cf793217c7d7b5386281539f17d701c`. Click is installed in editable mode, so your changes take effect immediately, and `pytest` is available (`cd /app && python -m pytest`).

## Objective

Add a new built-in parameter type, **`click.Duration`**, that converts human-friendly duration strings such as `90s`, `15m`, `1h30m` or `1.5d` into `datetime.timedelta` values, with optional inclusive bounds.

## Background

Click's built-in parameter types live in `src/click/types.py` (`click.INT`, `click.IntRange`, `click.FloatRange`, `click.DateTime`, `click.Path`, ...) and are re-exported from `click/__init__.py`. Each type subclasses `click.ParamType` and implements `convert(value, param, ctx)`, calling `self.fail(...)` (which raises `click.BadParameter`) on invalid input. Timeouts, retry intervals, cache lifetimes and retention periods are among the most common CLI options, yet Click users currently accept them as plain integers of seconds or write their own parsing type for each project.

## Current behaviour

There is no duration type: `click.Duration` and `click.types.Duration` do not exist.

## Requirements

1. Add `click.types.Duration`, a subclass of `click.ParamType` producing `datetime.timedelta`, and export it as `click.Duration`.
2. Constructor: `Duration(min: timedelta | None = None, max: timedelta | None = None)`. Bounds are inclusive; `None` means unbounded.
3. Accepted string syntax (leading/trailing whitespace ignored): either a bare non-negative number, meaning seconds (`45`, `1.5`), or one or more `<number><unit>` components written without separators (`1h30m`, `2d12h`, `1w2d3h4m5s6ms`). Numbers are non-negative decimals with an optional fractional part (`1.5h`). Units: `w` (weeks), `d` (days), `h` (hours), `m` (minutes), `s` (seconds), `ms` (milliseconds); units are case-insensitive (`2H` equals `2h`).
4. Each unit may appear at most once, and components must go from the largest unit to the smallest (`1h30m` is valid, `30m1h` and `1h1h` are not). A bare number cannot be combined with components (`1h30` is invalid).
5. Everything else is invalid, including the empty string, negative values (`-5s`), unknown units (`10x`), malformed numbers (`1.2.3s`) and a unit without a number (`h`). Invalid input fails through `self.fail(...)` with a message containing `is not a valid duration`, so a CLI exits with status 2.
6. `timedelta` values (e.g. Python defaults) are accepted as they are, and `int`/`float` values are interpreted as seconds.
7. A converted value outside `[min, max]` fails through `self.fail(...)` with a message containing `is not in the range`.
8. In help output the option's metavar is `DURATION`.
9. `to_info_dict()` returns `param_type == "Duration"`, `name == "duration"`, plus `min` and `max` keys holding the configured bounds.
10. `repr(click.Duration())` is `"Duration"`.

## Example

```python
@click.command()
@click.option("--timeout", type=click.Duration(max=timedelta(hours=2)),
              default="30s")
def run(timeout):
    click.echo(timeout.total_seconds())
```

`run` prints `30.0`; `run --timeout 1h30m` prints `5400.0`; `run --timeout 3h` exits with status 2 (`... is not in the range ...`); `run --timeout soon` exits with status 2 (`'soon' is not a valid duration.`).

## Acceptance criteria

- Every valid syntax listed above converts to the exact `timedelta`.
- Every invalid input fails with `is not a valid duration` (exit status 2 from a CLI).
- Inclusive `min`/`max` bounds are enforced with `is not in the range`.
- String defaults, `timedelta` defaults and environment variables are converted.
- `click.Duration is click.types.Duration`; help shows `DURATION`; `to_info_dict` reports the type name and bounds.
- All existing Click tests keep passing.

## Constraints

- Implement the feature in Click's source under `src/click/`; only changes under `src/click/` are evaluated.
- Use only the Python standard library.
- Do not change the behaviour of any existing parameter type.

## Compatibility

- `import click` must not start importing additional modules beyond those allowed by `tests/test_imports.py`.

## How your work is evaluated

After you finish, the contents of `src/` are copied into a fresh container built from the same baseline, where hidden feature tests for the requirements above and the relevant existing Click tests are run. Existing tests must keep passing. You may add or update tests and documentation in the repository, but only changes under `src/click/` are evaluated.
