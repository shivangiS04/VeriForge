"""Capability catalog and proposal generation.

The offline proposal source is a catalog of capabilities that mature CLI frameworks
commonly offer (argparse, Typer, cloup, docopt-style tools, compiler drivers). For a given
repository map every entry becomes a *proposal* only after it is grounded: its integration
points must exist in the analysed source. Screening (``screening.py``) then decides, with
evidence, whether the capability is already implemented, out of scope, untestable, or a
near-duplicate of a stronger proposal.

A second offline source turns maintenance notes in the source (TODO/FIXME/XXX/HACK) into
proposals; these are defect-shaped and exist so the scope gate is exercised on real input.
A third, optional source is an LLM provider that returns proposals as structured JSON
(``providers.base.AnthropicProvider.propose_features``); its proposals go through the same
gates.

Catalog entries carry no reference implementation. Five entries link to a feature recipe
(``recipe_id``) - an implementation strategy that must still bind to the source and be
proved by execution before a task is accepted.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

from .repo_map import RepoMap


@dataclass
class CapabilityEntry:
    capability_id: str
    title: str
    kind: str                       # feature | defect
    category: str
    behaviour_class: str
    capability: str                 # what new capability is introduced
    motivation: str                 # why it matters to developers
    observable: str                 # observable behaviour that proves it works
    integration_points: List[str]   # existing symbols it integrates with (grounding)
    probes: List[str]               # API identifiers whose presence means "already built"
    doc_phrases: List[str] = field(default_factory=list)
    interaction_kinds: List[str] = field(default_factory=list)
    recipe_id: Optional[str] = None
    requires_network: bool = False
    requires_credentials: bool = False


@dataclass
class Proposal:
    proposal_id: str
    source: str                     # catalog | maintenance-note | llm:<model>
    entry: CapabilityEntry
    grounded_points: List[str] = field(default_factory=list)
    missing_points: List[str] = field(default_factory=list)
    evidence: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["entry"] = asdict(self.entry)
        return d


C = "click.core"
T = "click.types"

CATALOG: List[CapabilityEntry] = [
    # ---- capabilities with an implementation strategy -------------------------
    CapabilityEntry(
        "command_aliases", "First-class command aliases", "feature", "command-groups",
        "command-name-resolution",
        "Commands declare alternative names that their group resolves and lists in help.",
        "Short aliases (git ci, kubectl get po) are standard; Click users must subclass "
        "Group and override get_command, re-implementing lookup, help and conflicts.",
        "`cli ls` runs the `list` command; help shows `list (ls)`; ctx.invoked_subcommand "
        "is the registered name; conflicting aliases raise ValueError.",
        [f"{C}.Group.get_command", f"{C}.Group.add_command", f"{C}.Group.resolve_command",
         f"{C}.Group.format_commands", f"{C}.Command.__init__"],
        ["aliases", "alias"], ["command aliases", "AliasedGroup"],
        ["cli-invoke", "help-output", "registry-api", "usage-error", "construction-error"],
        recipe_id="command_aliases"),
    CapabilityEntry(
        "mutually_exclusive_options", "Mutually exclusive parameter groups", "feature",
        "parameter-constraints", "inter-parameter-constraint",
        "Commands declare groups of parameters that must not be supplied together.",
        "Authors hand-roll 'either --json or --yaml' checks in callbacks with inconsistent "
        "errors; third-party packages exist only to fill this gap.",
        "`export --json --yaml` exits 2 naming both options; defaults and default_map "
        "values never trigger the error; env vars do.",
        [f"{C}.Command.parse_args", f"{C}.Context.get_parameter_source",
         f"{C}.Parameter.get_error_hint", f"{C}.Command.__init__"],
        ["mutually_exclusive", "exclusive_with", "conflicts_with"], ["mutually exclusive"],
        ["cli-invoke", "usage-error", "envvar", "default-map", "construction-error"],
        recipe_id="mutually_exclusive_options"),
    CapabilityEntry(
        "duration_param_type", "Duration parameter type", "feature", "type-conversion",
        "unit-suffixed-scalar-conversion",
        "A built-in ParamType converting '90s', '1h30m', '1.5d' into datetime.timedelta.",
        "Timeouts and retention periods are among the most common options; users accept "
        "raw integers of seconds or write a custom type per project.",
        "`--timeout 1h30m` yields timedelta(minutes=90); '30m1h' fails with 'is not a valid "
        "duration'; inclusive min/max bounds.",
        [f"{T}.ParamType", f"{T}.ParamType.convert", f"{T}.DateTime", "click.__init__"],
        ["Duration", "TimeDelta", "Timedelta"], ["timedelta", "duration"],
        ["paramtype-convert", "cli-invoke", "bad-parameter", "help-output", "envvar"],
        recipe_id="duration_param_type"),
    CapabilityEntry(
        "response_files", "Response files for command-line arguments", "feature",
        "argument-parsing", "argument-source-expansion",
        "Commands opt in to '@file' tokens that expand to the shell-split contents of a file.",
        "Long CI invocations and Windows command-line limits need argument files; argparse "
        "has fromfile_prefix_chars, Click has nothing equivalent.",
        "`greet @flags.txt` behaves like the file's arguments typed inline; recursion and "
        "unreadable files are usage errors; tokens after `--` are untouched.",
        [f"{C}.Command.parse_args", f"{C}.Command.make_context", f"{C}.Group.parse_args",
         f"{C}.Command.__init__"],
        ["response_file_prefix", "fromfile_prefix_chars", "args_file", "argfile"],
        ["response file", "fromfile"],
        ["cli-invoke", "filesystem", "usage-error", "group-dispatch", "construction-error"],
        recipe_id="response_files"),
    CapabilityEntry(
        "help_examples", "Usage examples section in help", "feature", "help-formatting",
        "help-page-content",
        "Commands declare usage examples rendered in an 'Examples' section of --help.",
        "Examples in docstrings are re-wrapped and lack the real command path of nested "
        "subcommands.",
        "`tool deploy --help` ends with 'Examples:' and '$ tool deploy --env staging', "
        "placed before the epilog, never wrapped.",
        [f"{C}.Command.format_help", f"{C}.Command.format_epilog", f"{C}.Context.command_path",
         f"{C}.Command.__init__"],
        ["examples", "format_examples"], [],
        ["help-output", "group-dispatch", "formatter-api"],
        recipe_id="help_examples"),
    # ---- novel, but overlapping a stronger proposal ------------------------------
    CapabilityEntry(
        "dependent_options", "Dependent (required-together) options", "feature",
        "parameter-constraints", "inter-parameter-constraint",
        "Options declare other options they require (e.g. --key requires --cert).",
        "Same hand-rolled validation problem as exclusive options.",
        "`--key k` without `--cert` exits 2 naming the missing dependency.",
        [f"{C}.Command.parse_args", f"{C}.Context.get_parameter_source",
         f"{C}.Parameter.get_error_hint", f"{C}.Option.__init__"],
        ["requires", "depends_on", "required_with"], ["requires"],
        ["cli-invoke", "usage-error", "envvar", "default-map"]),
    CapabilityEntry(
        "command_prefix_matching", "Unique-prefix command matching", "feature",
        "command-groups", "command-name-resolution",
        "Groups accept any unambiguous prefix of a command name (`cli sta` -> `status`).",
        "Saves typing for long command names.",
        "`cli sta` runs `status`; an ambiguous prefix is a usage error listing candidates.",
        [f"{C}.Group.get_command", f"{C}.Group.resolve_command", f"{C}.Group.list_commands"],
        ["allow_abbrev", "prefix_matching", "abbreviations"], ["AliasedGroup", "prefix"],
        ["cli-invoke", "usage-error", "registry-api"]),
    CapabilityEntry(
        "bytesize_param_type", "Byte-size parameter type", "feature", "type-conversion",
        "unit-suffixed-scalar-conversion",
        "A ParamType converting '10MB', '1.5GiB' into an integer number of bytes.",
        "Cache and upload limits are commonly configured with human-readable sizes.",
        "`--max-size 1.5GiB` yields 1610612736; '10XB' fails.",
        [f"{T}.ParamType", f"{T}.ParamType.convert", f"{T}.IntRange", "click.__init__"],
        ["ByteSize", "FileSize", "DataSize"], ["byte size"],
        ["paramtype-convert", "cli-invoke", "bad-parameter", "help-output"]),
    # ---- novel and distinct, but no verified implementation strategy offline -------
    CapabilityEntry(
        "path_suffix_filter", "File-extension constraints for Path", "feature",
        "path-validation", "filesystem-value-validation",
        "click.Path accepts allowed suffixes (e.g. ('.json', '.yaml')) and rejects others.",
        "Config-file options routinely check extensions by hand.",
        "`--config settings.ini` with suffixes=('.json',) exits 2.",
        [f"{T}.Path.__init__", f"{T}.Path.convert", f"{T}.Path.coerce_path_result"],
        ["suffixes", "extensions", "allowed_extensions"], ["extension"],
        ["paramtype-convert", "cli-invoke", "bad-parameter", "filesystem"]),
    # ---- already implemented at the baseline -----------------------------------
    CapabilityEntry(
        "deprecation_markers", "Deprecation markers for commands and options", "feature",
        "lifecycle", "deprecation",
        "Commands/options can be flagged deprecated with a warning and help label.",
        "Lets CLIs evolve without breaking users.",
        "Using a deprecated option prints a warning.",
        [f"{C}.Option.__init__", f"{C}.Command.__init__"], ["deprecated"], ["deprecated"],
        ["cli-invoke", "help-output"]),
    CapabilityEntry(
        "hidden_commands", "Hidden commands and options", "feature", "help-formatting",
        "help-page-content", "Commands/options can be hidden from help output.",
        "Internal or experimental commands.", "Hidden commands are absent from --help.",
        [f"{C}.Command.__init__", f"{C}.Group.format_commands"], ["hidden"], ["hidden"],
        ["help-output"]),
    CapabilityEntry(
        "envvar_defaults", "Environment-variable values for options", "feature",
        "configuration", "value-source", "Options read values from environment variables.",
        "Twelve-factor configuration.", "APP_TOKEN=x sets --token.",
        [f"{C}.Parameter.__init__", f"{C}.Context.__init__"], ["envvar", "auto_envvar_prefix"],
        ["envvar"], ["cli-invoke", "envvar"]),
    CapabilityEntry(
        "show_defaults", "Show default values in help", "feature", "help-formatting",
        "help-page-content", "Help text shows option defaults.", "Discoverability.",
        "--help shows [default: 3].", [f"{C}.Option.__init__", f"{C}.Option.get_help_record"],
        ["show_default"], ["show_default"], ["help-output"]),
    CapabilityEntry(
        "case_insensitive_choices", "Case-insensitive choices", "feature", "type-conversion",
        "choice-matching", "Choice accepts values regardless of case.", "Usability.",
        "--level DEBUG matches 'debug'.", [f"{T}.Choice.__init__", f"{T}.Choice.convert"],
        ["case_sensitive"], ["case_sensitive"], ["paramtype-convert"]),
    CapabilityEntry(
        "command_chaining", "Chained subcommands", "feature", "command-groups",
        "multi-command-dispatch", "Several subcommands in one invocation (pipelines).",
        "Pipeline-style CLIs.", "`cli a b c` runs three commands.",
        [f"{C}.Group.__init__", f"{C}.Group.invoke"], ["chain"], ["chain"],
        ["cli-invoke", "group-dispatch"]),
    CapabilityEntry(
        "config_default_map", "Defaults from configuration mappings", "feature",
        "configuration", "value-source", "A mapping of defaults per command (config files).",
        "Config-file driven CLIs.", "default_map={'run': {'port': 80}} sets --port.",
        [f"{C}.Context.__init__", f"{C}.Context.lookup_default"], ["default_map"],
        ["default_map"], ["cli-invoke", "default-map"]),
    CapabilityEntry(
        "cli_introspection", "Machine-readable CLI description", "feature", "introspection",
        "introspection", "Export commands/params as a dict for docs and tooling.",
        "Doc generators and completions.", "cmd.to_info_dict(ctx) describes the CLI.",
        [f"{C}.Command.get_params", f"{C}.Parameter.__init__"], ["to_info_dict"], [],
        ["info-dict"]),
    CapabilityEntry(
        "command_suggestions", "'Did you mean' suggestions", "feature", "error-messages",
        "error-guidance", "Unknown commands/options suggest close matches.", "Typos.",
        "`cli stauts` suggests `status`.", [f"{C}.Group.resolve_command"],
        ["possibilities"], ["Did you mean"], ["usage-error"]),
]


def _maintenance_entries(repo: RepoMap) -> List[CapabilityEntry]:
    entries = []
    for note in repo.maintenance_notes:
        entries.append(CapabilityEntry(
            capability_id=f"note_{note['module']}_{note['lineno']}",
            title=f"Address {note['tag']} note in {note['path']}:{note['lineno']}",
            kind="defect", category="maintenance", behaviour_class="maintenance",
            capability=f"Fix the issue described by the {note['tag']} comment: {note['text']}",
            motivation="Maintenance note left in the source.",
            observable="Behaviour described by the note is corrected.",
            integration_points=[f"click.{note['module']}"],
            probes=[], interaction_kinds=[]))
    return entries


def generate_proposals(repo: RepoMap, extra: Optional[List[Proposal]] = None) -> List[Proposal]:
    """Ground every catalog entry (and maintenance note) in ``repo``."""
    proposals: List[Proposal] = []
    for source, entries in (("catalog", CATALOG), ("maintenance-note", _maintenance_entries(repo))):
        for entry in entries:
            grounded = [p for p in entry.integration_points if repo.resolve(p)]
            missing = [p for p in entry.integration_points if not repo.resolve(p)]
            proposals.append(Proposal(
                proposal_id=f"P{len(proposals) + 1:02d}-{entry.capability_id}",
                source=source, entry=entry, grounded_points=grounded, missing_points=missing))
    for p in extra or []:
        p.grounded_points = [x for x in p.entry.integration_points if repo.resolve(x)]
        p.missing_points = [x for x in p.entry.integration_points if not repo.resolve(x)]
        p.proposal_id = f"P{len(proposals) + 1:02d}-{p.entry.capability_id}"
        proposals.append(p)
    return proposals
