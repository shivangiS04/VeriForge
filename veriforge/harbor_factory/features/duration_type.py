"""Feature: a ``click.Duration`` parameter type producing ``datetime.timedelta``."""

from __future__ import annotations

from typing import List

from ...models import PatchOp
from .base import TEST_PREAMBLE, FeatureRecipe, InstructionSpec, Mutant, register, replace

TYPES = "src/click/types.py"
INIT = "src/click/__init__.py"

_DURATION_CLASS = '''

class DurationInfoDict(ParamTypeInfoDict):
    min: timedelta | None
    max: timedelta | None


#: Duration units from largest to smallest; each may appear once, in this order.
_DURATION_UNITS: dict[str, timedelta] = {
    "w": timedelta(weeks=1),
    "d": timedelta(days=1),
    "h": timedelta(hours=1),
    "m": timedelta(minutes=1),
    "s": timedelta(seconds=1),
    "ms": timedelta(milliseconds=1),
}
_DURATION_ORDER = tuple(_DURATION_UNITS)
_DURATION_NUMBER = r"(?:\\d+(?:\\.\\d+)?|\\.\\d+)"
_DURATION_BARE_RE = re.compile(_DURATION_NUMBER)
_DURATION_COMPONENT_RE = re.compile(
    rf"({_DURATION_NUMBER})(ms|w|d|h|m|s)", re.IGNORECASE
)
_DURATION_FULL_RE = re.compile(
    rf"(?:{_DURATION_NUMBER}(?:ms|w|d|h|m|s))+", re.IGNORECASE
)


class Duration(ParamType[timedelta]):
    """Convert human-friendly durations such as ``90s``, ``15m``, ``1h30m`` or
    ``1.5d`` into :class:`datetime.timedelta` objects.

    A bare number is a number of seconds. Otherwise the value is one or more
    ``<number><unit>`` components with the units ``w``, ``d``, ``h``, ``m``,
    ``s`` and ``ms`` (case-insensitive), each used at most once and from the
    largest to the smallest unit.

    :param min: Smallest accepted duration (inclusive), or ``None``.
    :param max: Largest accepted duration (inclusive), or ``None``.
    """

    name = "duration"

    def __init__(
        self, min: timedelta | None = None, max: timedelta | None = None
    ) -> None:
        self.min = min
        self.max = max

    def to_info_dict(self) -> DurationInfoDict:
        info_dict = t.cast(DurationInfoDict, super().to_info_dict())
        info_dict.update(min=self.min, max=self.max)
        return info_dict

    @staticmethod
    def _parse(value: t.Any) -> timedelta | None:
        if isinstance(value, bool):
            return None

        if isinstance(value, (int, float)):
            return timedelta(seconds=value) if value >= 0 else None

        if not isinstance(value, str):
            return None

        text = value.strip()

        if _DURATION_BARE_RE.fullmatch(text):
            return timedelta(seconds=float(text))

        if not _DURATION_FULL_RE.fullmatch(text):
            return None

        total = timedelta()
        last = -1

        for number, unit in _DURATION_COMPONENT_RE.findall(text):
            position = _DURATION_ORDER.index(unit.lower())

            if position <= last:
                return None

            last = position
            total += float(number) * _DURATION_UNITS[unit.lower()]

        return total

    def _describe_range(self) -> str:
        if self.min is None:
            return f"x<={self.max}"

        if self.max is None:
            return f"x>={self.min}"

        return f"{self.min}<=x<={self.max}"

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> timedelta:
        result = value if isinstance(value, timedelta) else self._parse(value)

        if result is None:
            self.fail(
                _("{value!r} is not a valid duration.").format(value=value), param, ctx
            )

        if (self.min is not None and result < self.min) or (
            self.max is not None and result > self.max
        ):
            self.fail(
                _("{value!r} is not in the range {range}.").format(
                    value=value, range=self._describe_range()
                ),
                param,
                ctx,
            )

        return result

    def __repr__(self) -> str:
        return "Duration"
'''


@register
class DurationParamType(FeatureRecipe):
    recipe_id = "duration_param_type"
    slug = "duration-param-type"
    title = "Duration parameter type returning datetime.timedelta"
    category = "type-conversion"
    difficulty = "medium"
    summary = ("Add click.Duration, a ParamType that parses values like 90s, 1h30m or "
               "1.5d into datetime.timedelta, with optional inclusive min/max bounds.")
    keywords = ["click", "cli", "paramtype", "duration", "timedelta", "type-conversion"]
    new_api = ["Duration"]
    integration_points = [
        "click.types.ParamType", "click.types.ParamType.convert",
        "click.types.ParamType.to_info_dict", "click.types.DateTime", "click.__init__",
    ]
    interaction_kinds = ["paramtype-convert", "cli-invoke", "bad-parameter", "help-output",
                         "info-dict", "envvar"]
    estimated_minutes = 60

    def patch(self) -> List[PatchOp]:
        return [
            replace(TYPES, "import os\nimport stat\n", "import os\nimport re\nimport stat\n"),
            replace(TYPES, "from datetime import datetime\n",
                    "from datetime import datetime\nfrom datetime import timedelta\n"),
            replace(
                TYPES,
                "    def __repr__(self) -> str:\n"
                "        return \"DateTime\"\n",
                "    def __repr__(self) -> str:\n"
                "        return \"DateTime\"\n" + _DURATION_CLASS,
            ),
            replace(INIT, "from .types import DateTime as DateTime\n",
                    "from .types import DateTime as DateTime\n"
                    "from .types import Duration as Duration\n"),
        ]

    def instruction(self) -> InstructionSpec:
        return InstructionSpec(
            objective=(
                "Add a new built-in parameter type, **`click.Duration`**, that converts "
                "human-friendly duration strings such as `90s`, `15m`, `1h30m` or `1.5d` "
                "into `datetime.timedelta` values, with optional inclusive bounds."
            ),
            context=(
                "Click's built-in parameter types live in `src/click/types.py` "
                "(`click.INT`, `click.IntRange`, `click.FloatRange`, `click.DateTime`, "
                "`click.Path`, ...) and are re-exported from `click/__init__.py`. Each type "
                "subclasses `click.ParamType` and implements `convert(value, param, ctx)`, "
                "calling `self.fail(...)` (which raises `click.BadParameter`) on invalid "
                "input. Timeouts, retry intervals, cache lifetimes and retention periods are "
                "among the most common CLI options, yet Click users currently accept them "
                "as plain integers of seconds or write their own parsing type for each "
                "project."
            ),
            current_behaviour=(
                "There is no duration type: `click.Duration` and `click.types.Duration` do "
                "not exist."
            ),
            requirements=[
                "Add `click.types.Duration`, a subclass of `click.ParamType` producing "
                "`datetime.timedelta`, and export it as `click.Duration`.",
                "Constructor: `Duration(min: timedelta | None = None, max: timedelta | None "
                "= None)`. Bounds are inclusive; `None` means unbounded.",
                "Accepted string syntax (leading/trailing whitespace ignored): either a bare "
                "non-negative number, meaning seconds (`45`, `1.5`), or one or more "
                "`<number><unit>` components written without separators (`1h30m`, "
                "`2d12h`, `1w2d3h4m5s6ms`). Numbers are non-negative decimals with an "
                "optional fractional part (`1.5h`). Units: `w` (weeks), `d` (days), `h` "
                "(hours), `m` (minutes), `s` (seconds), `ms` (milliseconds); units are "
                "case-insensitive (`2H` equals `2h`).",
                "Each unit may appear at most once, and components must go from the largest "
                "unit to the smallest (`1h30m` is valid, `30m1h` and `1h1h` are not). A bare "
                "number cannot be combined with components (`1h30` is invalid).",
                "Everything else is invalid, including the empty string, negative values "
                "(`-5s`), unknown units (`10x`), malformed numbers (`1.2.3s`) and a unit "
                "without a number (`h`). Invalid input fails through `self.fail(...)` with a "
                "message containing `is not a valid duration`, so a CLI exits with status 2.",
                "`timedelta` values (e.g. Python defaults) are accepted as they are, and "
                "`int`/`float` values are interpreted as seconds.",
                "A converted value outside `[min, max]` fails through `self.fail(...)` with "
                "a message containing `is not in the range`.",
                "In help output the option's metavar is `DURATION`.",
                "`to_info_dict()` returns `param_type == \"Duration\"`, `name == "
                "\"duration\"`, plus `min` and `max` keys holding the configured bounds.",
                "`repr(click.Duration())` is `\"Duration\"`.",
            ],
            expected_behaviour=(
                "```python\n"
                "@click.command()\n"
                "@click.option(\"--timeout\", type=click.Duration(max=timedelta(hours=2)),\n"
                "              default=\"30s\")\n"
                "def run(timeout):\n"
                "    click.echo(timeout.total_seconds())\n"
                "```\n\n"
                "`run` prints `30.0`; `run --timeout 1h30m` prints `5400.0`; "
                "`run --timeout 3h` exits with status 2 (`... is not in the range ...`); "
                "`run --timeout soon` exits with status 2 (`'soon' is not a valid "
                "duration.`)."
            ),
            acceptance_criteria=[
                "Every valid syntax listed above converts to the exact `timedelta`.",
                "Every invalid input fails with `is not a valid duration` (exit status 2 "
                "from a CLI).",
                "Inclusive `min`/`max` bounds are enforced with `is not in the range`.",
                "String defaults, `timedelta` defaults and environment variables are "
                "converted.",
                "`click.Duration is click.types.Duration`; help shows `DURATION`; "
                "`to_info_dict` reports the type name and bounds.",
                "All existing Click tests keep passing.",
            ],
            constraints=[
                "Implement the feature in Click's source under `src/click/`; only changes "
                "under `src/click/` are evaluated.",
                "Use only the Python standard library.",
                "Do not change the behaviour of any existing parameter type.",
            ],
            compatibility=[
                "`import click` must not start importing additional modules beyond those "
                "allowed by `tests/test_imports.py`.",
            ],
        )

    def test_source(self) -> str:
        return TEST_PREAMBLE.format(task="duration-param-type") + _TESTS

    def mutants(self) -> List[Mutant]:
        return [
            Mutant(
                "unit-order-not-enforced",
                "components are accepted in any order and repeated",
                [replace(TYPES, "            if position <= last:\n                return None\n",
                         "            if False:\n                return None\n")],
            ),
            Mutant(
                "milliseconds-parsed-as-minutes",
                "the 'ms' unit is matched as minutes followed by seconds",
                [replace(TYPES, "    rf\"({_DURATION_NUMBER})(ms|w|d|h|m|s)\", re.IGNORECASE\n",
                         "    rf\"({_DURATION_NUMBER})(w|d|h|m|s|ms)\", re.IGNORECASE\n")],
            ),
            Mutant(
                "exclusive-bounds",
                "bounds are exclusive instead of inclusive",
                [replace(TYPES,
                         "        if (self.min is not None and result < self.min) or (\n"
                         "            self.max is not None and result > self.max\n",
                         "        if (self.min is not None and result <= self.min) or (\n"
                         "            self.max is not None and result >= self.max\n")],
            ),
            Mutant(
                "case-sensitive-units",
                "upper-case units are rejected",
                [replace(TYPES,
                         "_DURATION_FULL_RE = re.compile(\n"
                         "    rf\"(?:{_DURATION_NUMBER}(?:ms|w|d|h|m|s))+\", re.IGNORECASE\n",
                         "_DURATION_FULL_RE = re.compile(\n"
                         "    rf\"(?:{_DURATION_NUMBER}(?:ms|w|d|h|m|s))+\"\n")],
            ),
        ]


_TESTS = r'''from datetime import timedelta

import click
import pytest
from click.testing import CliRunner


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("45", timedelta(seconds=45)),
        ("1.5", timedelta(seconds=1.5)),
        ("30s", timedelta(seconds=30)),
        ("15m", timedelta(minutes=15)),
        ("2h", timedelta(hours=2)),
        ("3d", timedelta(days=3)),
        ("1w", timedelta(weeks=1)),
        ("250ms", timedelta(milliseconds=250)),
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("2d12h", timedelta(days=2, hours=12)),
        ("1w2d3h4m5s6ms", timedelta(weeks=1, days=2, hours=3, minutes=4, seconds=5, milliseconds=6)),
        ("1.5h", timedelta(minutes=90)),
        ("2H", timedelta(hours=2)),
        ("1M30S", timedelta(minutes=1, seconds=30)),
        ("  10m  ", timedelta(minutes=10)),
        ("0s", timedelta(0)),
    ],
)
def test_valid_durations(text, expected):
    assert click.Duration().convert(text, None, None) == expected


@pytest.mark.parametrize(
    "text",
    ["", "abc", "10x", "-5s", "1h1h", "30m1h", "1h30", "1.2.3s", "h", "5 m", "1s500ms1m"],
)
def test_invalid_durations_fail(text):
    with pytest.raises(click.BadParameter) as excinfo:
        click.Duration().convert(text, None, None)
    assert "is not a valid duration" in str(excinfo.value)


def _timeout_command(**type_kwargs):
    @click.command()
    @click.option("--timeout", type=click.Duration(**type_kwargs), default="30s",
                  envvar="APP_TIMEOUT", show_default=True)
    def run(timeout):
        assert isinstance(timeout, timedelta)
        click.echo(timeout.total_seconds())

    return run


def test_command_line_value_converted():
    result = CliRunner().invoke(_timeout_command(), ["--timeout", "1h30m"])
    assert result.exit_code == 0, result.output
    assert result.output == "5400.0\n"


def test_string_default_converted():
    result = CliRunner().invoke(_timeout_command(), [])
    assert result.exit_code == 0, result.output
    assert result.output == "30.0\n"


def test_timedelta_default_passes_through():
    @click.command()
    @click.option("--keep", type=click.Duration(), default=timedelta(days=7))
    def prune(keep):
        click.echo(repr(keep))

    result = CliRunner().invoke(prune, [])
    assert result.exit_code == 0, result.output
    assert result.output == repr(timedelta(days=7)) + "\n"


def test_numbers_are_seconds():
    assert click.Duration().convert(5, None, None) == timedelta(seconds=5)
    assert click.Duration().convert(2.5, None, None) == timedelta(seconds=2.5)


def test_environment_variable_converted():
    result = CliRunner().invoke(_timeout_command(), [], env={"APP_TIMEOUT": "2m"})
    assert result.exit_code == 0, result.output
    assert result.output == "120.0\n"


def test_invalid_value_is_usage_error_from_cli():
    result = CliRunner().invoke(_timeout_command(), ["--timeout", "soon"])
    assert result.exit_code == 2
    assert "is not a valid duration" in result.output
    assert "'soon'" in result.output


def test_bounds_are_inclusive():
    kwargs = {"min": timedelta(seconds=10), "max": timedelta(hours=1)}
    runner = CliRunner()
    assert runner.invoke(_timeout_command(**kwargs), ["--timeout", "10s"]).exit_code == 0
    assert runner.invoke(_timeout_command(**kwargs), ["--timeout", "1h"]).exit_code == 0
    low = runner.invoke(_timeout_command(**kwargs), ["--timeout", "9s"])
    assert low.exit_code == 2
    assert "is not in the range" in low.output
    high = runner.invoke(_timeout_command(**kwargs), ["--timeout", "1h1s"])
    assert high.exit_code == 2
    assert "is not in the range" in high.output


def test_single_sided_bounds():
    assert click.Duration(max=timedelta(minutes=1)).convert("59s", None, None) == timedelta(seconds=59)
    with pytest.raises(click.BadParameter) as excinfo:
        click.Duration(min=timedelta(minutes=1)).convert("59s", None, None)
    assert "is not in the range" in str(excinfo.value)


def test_bounds_apply_to_timedelta_values():
    with pytest.raises(click.BadParameter):
        click.Duration(max=timedelta(seconds=1)).convert(timedelta(seconds=2), None, None)


def test_help_shows_duration_metavar():
    result = CliRunner().invoke(_timeout_command(), ["--help"])
    assert result.exit_code == 0, result.output
    assert "DURATION" in result.output


def test_exports_repr_and_info_dict():
    assert click.Duration is click.types.Duration
    duration = click.Duration(min=timedelta(seconds=1))
    assert repr(duration) == "Duration"
    info = duration.to_info_dict()
    assert info["param_type"] == "Duration"
    assert info["name"] == "duration"
    assert info["min"] == timedelta(seconds=1)
    assert info["max"] is None
'''
