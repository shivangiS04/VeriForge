window.DATA = {
 "target": {
  "repository": "pallets/click",
  "repository_url": "https://github.com/pallets/click",
  "version": "8.5.1",
  "base_commit": "57d9ac6c2cf793217c7d7b5386281539f17d701c",
  "base_tree": "df31833cf09e896bc0cb3b38891c7dc10fe4b357",
  "license": "BSD-3-Clause"
 },
 "totals": {
  "proposals": 19,
  "selected": 5,
  "rejected_in_screening": 14,
  "screening_funnel": {
   "selected": 5,
   "duplicate": 3,
   "implementability": 1,
   "novelty": 9,
   "scope": 1
  },
  "tasks_built": 5,
  "tasks_rejected_in_validation": 0,
  "fail_to_pass_tests": 102,
  "pass_to_pass_tests": 7488,
  "local_proof_ok": 5,
  "harbor_static_ok": true,
  "harbor_nop_reward_0": 5,
  "harbor_oracle_reward_1": 5,
  "harbor_runs_executed": 15,
  "tasks_fully_validated": 5
 },
 "tasks": [
  {
   "id": "click-feature-001-command-aliases",
   "title": "First-class command aliases for groups",
   "category": "command-groups",
   "difficulty": "hard",
   "f2p": 20,
   "p2p": 1655,
   "nop": {
    "reward": 0.0,
    "f2p": {
     "expected": 20,
     "passed": 0
    },
    "p2p": {
     "expected": 1655,
     "passed": 1655
    }
   },
   "oracle": {
    "reward": 1.0,
    "f2p": {
     "expected": 20,
     "passed": 20
    },
    "p2p": {
     "expected": 1655,
     "passed": 1655
    }
   },
   "byte_identical": true
  },
  {
   "id": "click-feature-002-duration-param-type",
   "title": "Duration parameter type returning datetime.timedelta",
   "category": "type-conversion",
   "difficulty": "medium",
   "f2p": 38,
   "p2p": 868,
   "nop": {
    "reward": 0.0,
    "f2p": {
     "expected": 38,
     "passed": 0
    },
    "p2p": {
     "expected": 868,
     "passed": 868
    }
   },
   "oracle": {
    "reward": 1.0,
    "f2p": {
     "expected": 38,
     "passed": 38
    },
    "p2p": {
     "expected": 868,
     "passed": 868
    }
   },
   "byte_identical": true
  },
  {
   "id": "click-feature-003-response-files",
   "title": "Opt-in response files for command-line arguments",
   "category": "argument-parsing",
   "difficulty": "hard",
   "f2p": 16,
   "p2p": 1655,
   "nop": {
    "reward": 0.0,
    "f2p": {
     "expected": 16,
     "passed": 0
    },
    "p2p": {
     "expected": 1655,
     "passed": 1655
    }
   },
   "oracle": {
    "reward": 1.0,
    "f2p": {
     "expected": 16,
     "passed": 16
    },
    "p2p": {
     "expected": 1655,
     "passed": 1655
    }
   },
   "byte_identical": true
  },
  {
   "id": "click-feature-004-help-examples",
   "title": "Usage examples section in command help",
   "category": "help-formatting",
   "difficulty": "easy",
   "f2p": 11,
   "p2p": 1655,
   "nop": {
    "reward": 0.0,
    "f2p": {
     "expected": 11,
     "passed": 0
    },
    "p2p": {
     "expected": 1655,
     "passed": 1655
    }
   },
   "oracle": {
    "reward": 1.0,
    "f2p": {
     "expected": 11,
     "passed": 11
    },
    "p2p": {
     "expected": 1655,
     "passed": 1655
    }
   },
   "byte_identical": true
  },
  {
   "id": "click-feature-005-mutually-exclusive-options",
   "title": "Declarative mutually exclusive parameter groups",
   "category": "parameter-constraints",
   "difficulty": "medium",
   "f2p": 17,
   "p2p": 1655,
   "nop": {
    "reward": 0.0,
    "f2p": {
     "expected": 17,
     "passed": 0
    },
    "p2p": {
     "expected": 1655,
     "passed": 1655
    }
   },
   "oracle": {
    "reward": 1.0,
    "f2p": {
     "expected": 17,
     "passed": 17
    },
    "p2p": {
     "expected": 1655,
     "passed": 1655
    }
   },
   "byte_identical": true
  }
 ],
 "mutation": {
  "semantic": [
   20,
   20
  ],
  "ablation": [
   23,
   23
  ],
  "caught": 43,
  "total": 43
 },
 "byte_identical": [
  5,
  5
 ],
 "harbor_required": [
  10,
  10
 ],
 "pytest_passed": 152,
 "similarity": {
  "mean": 0.113,
  "max": 0.289,
  "threshold": 0.5
 },
 "funnel": {
  "selected": 5,
  "duplicate": 3,
  "implementability": 1,
  "novelty": 9,
  "scope": 1
 },
 "captures": {
  "nop_reward": {
   "cmd": "cat click-feature-001-command-aliase__kaMuTAS/verifier/reward.txt",
   "out": "0.0\n",
   "exit": 0
  },
  "oracle_reward": {
   "cmd": "cat click-feature-001-command-aliase__33e7gWP/verifier/reward.txt",
   "out": "1.0\n",
   "exit": 0
  },
  "upstream_suite": {
   "cmd": "tail -n 1 logs/baseline_upstream_suite.log",
   "out": "2434 passed, 24 skipped, 31000 deselected, 1 xfailed in 6.53s\n",
   "exit": 0
  },
  "verify_baseline": {
   "cmd": "python3 -m veriforge harbor verify-baseline",
   "out": "{\n  \"repository\": \"pallets/click\",\n  \"repository_url\": \"https://github.com/pallets/click\",\n  \"expected_commit\": \"57d9ac6c2cf793217c7d7b5386281539f17d701c\",\n  \"commit\": \"57d9ac6c2cf793217c7d7b5386281539f17d701c\",\n  \"tree\": \"df31833cf09e896bc0cb3b38891c7dc10fe4b357\",\n  \"clean\": true,\n  \"origin_url\": \"https://github.com/pallets/click\",\n  \"version\": \"8.5.1\",\n  \"license\": \"BSD-3-Clause\",\n  \"describe\": \"57d9ac6\",\n  \"commit_date\": \"2026-11-06T09:37:26-08:00\",\n  \"commit_subject\": \"Release 8.5.1 (#3908)\",\n  \"content_hash\": \"9bdc327bd63d41c5591aa0cf11cb55ecb593f0563c585f01f7eb5d0b1d4dd787\",\n  \"file_count\": 177,\n  \"checkout_dir\": \"<checkout>\",\n  \"verification_command\": \"git -C <checkout> rev-parse HEAD  # must print 57d9ac6c2cf793217c7d7b5386281539f17d701c\",\n  \"verified_at\": \"2026-12-06T17:14:13Z\",\n  \"checks\": {\n    \"commit_matches_approved_sha\": true,\n    \"working_tree_clean\": true,\n    \"origin_is_designated_repository\": true,\n    \"version_matches\": true,\n    \"license_matches\": true\n  },\n  \"ok\": true\n}\n",
   "exit": 0
  },
  "nop_cli": {
   "cmd": "cat harbor-jobs/click-feature-001-command-aliases-nop/harbor_cli_output.log",
   "out": "$ harbor run -p <repo>/datasets/veriforge/click-feature-001-command-aliases -a nop -k 1 -o <repo>/.work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-001-command-aliases-nop --no-delete -y\n\n  1/1 Mean: 0.000 \u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501 0:00:41 0:00:00\nadhoc \u2022 nop\n\u250f\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2533\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2533\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2513\n\u2503 Trials \u2503 Exceptions \u2503  Mean \u2503\n\u2521\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2547\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2547\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2529\n\u2502      1 \u2502          0 \u2502 0.000 \u2502\n\u2514\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2534\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2534\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2518\n\n\u250f\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2533\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2513\n\u2503 Reward \u2503 Count \u2503\n\u2521\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2547\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2529\n\u2502 0.0    \u2502     1 \u2502\n\u2514\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2534\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2518\n\nJob Info\nTotal runtime: 41s\nResults written to <repo>/.work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs/click-feature-001-command-aliases-nop/result.json\nInspect results by running `harbor view <repo>/.work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs`\nShare results by running `harbor upload <repo>/.work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs/click-feature-001-command-aliases-nop`\n\n\nAgent 'nop' exposes no native web search or fetch tools for Harbor to disable; continuing. Sandbox network policy still applies.\n",
   "exit": 0
  },
  "oracle_cli": {
   "cmd": "cat harbor-jobs/click-feature-001-command-aliases-oracle/harbor_cli_output.log",
   "out": "$ harbor run -p <repo>/datasets/veriforge/click-feature-001-command-aliases -a oracle -k 1 -o <repo>/.work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs --job-name click-feature-001-command-aliases-oracle --no-delete -y\n\n  1/1 Mean: 1.000 \u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501 0:00:41 0:00:00\nadhoc \u2022 oracle\n\u250f\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2533\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2533\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2513\n\u2503 Trials \u2503 Exceptions \u2503  Mean \u2503\n\u2521\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2547\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2547\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2529\n\u2502      1 \u2502          0 \u2502 1.000 \u2502\n\u2514\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2534\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2534\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2518\n\n\u250f\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2533\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2513\n\u2503 Reward \u2503 Count \u2503\n\u2521\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2547\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2529\n\u2502 1.0    \u2502     1 \u2502\n\u2514\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2534\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2518\n\nJob Info\nTotal runtime: 41s\nResults written to <repo>/.work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs/click-feature-001-command-aliases-oracle/result.json\nInspect results by running `harbor view <repo>/.work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs`\nShare results by running `harbor upload <repo>/.work/runs/harbor_20261206T154213Z_57d9ac6c/harbor-jobs/click-feature-001-command-aliases-oracle`\n\n\nAgent 'oracle' exposes no native web search or fetch tools for Harbor to disable; continuing. Sandbox network policy still applies.\n",
   "exit": 0
  },
  "nop_err": {
   "cmd": "grep -m1 '^E ' click-feature-001-command-aliase__kaMuTAS/verifier/fail_to_pass.log",
   "out": "E   TypeError: Command.__init__() got an unexpected keyword argument 'aliases'\n",
   "exit": 0
  },
  "describe": {
   "cmd": "git -C <checkout> log -1 --format='%h %s'",
   "out": "57d9ac6 Release 8.5.1 (#3908)\n",
   "exit": 0
  },
  "rev_parse": {
   "cmd": "git -C <checkout> rev-parse HEAD",
   "out": "57d9ac6c2cf793217c7d7b5386281539f17d701c\n",
   "exit": 0
  },
  "inspect": {
   "cmd": "python3 -m veriforge harbor inspect",
   "out": "{\n  \"package\": \"click\",\n  \"modules\": {\n    \"__init__\": {\n      \"path\": \"src/click/__init__.py\",\n      \"loc\": 145,\n      \"classes\": 0,\n      \"functions\": 1\n    },\n    \"_compat\": {\n      \"path\": \"src/click/_compat.py\",\n      \"loc\": 591,\n      \"classes\": 3,\n      \"functions\": 27\n    },\n    \"_termui_impl\": {\n      \"path\": \"src/click/_termui_impl.py\",\n      \"loc\": 971,\n      \"classes\": 3,\n      \"functions\": 9\n    },\n    \"_textwrap\": {\n      \"path\": \"src/click/_textwrap.py\",\n      \"loc\": 189,\n      \"classes\": 1,\n      \"functions\": 1\n    },\n    \"_utils\": {\n      \"path\": \"src/click/_utils.py\",\n      \"loc\": 46,\n      \"classes\": 1,\n      \"functions\": 0\n    },\n    \"_winconsole\": {\n      \"path\": \"src/click/_winconsole.py\",\n      \"loc\": 293,\n      \"classes\": 4,\n      \"functions\": 5\n    },\n    \"core\": {\n      \"path\": \"src/click/core.py\",\n      \"loc\": 3826,\n      \"classes\": 11,\n      \"functions\": 10\n    },\n    \"decorators\": {\n      \"path\": \"src/click/decorators.py\",\n      \"loc\": 626,\n      \"classes\": 0,\n      \"functions\": 22\n    },\n    \"exceptions\": {\n      \"path\": \"src/click/exceptions.py\",\n      \"loc\": 379,\n      \"classes\": 12,\n      \"functions\": 2\n    },\n    \"formatting\": {\n      \"path\": \"src/click/formatting.py\",\n      \"loc\": 321,\n      \"classes\": 1,\n      \"functions\": 4\n    },\n    \"globals\": {\n      \"path\": \"src/click/globals.py\",\n      \"loc\": 68,\n      \"classes\": 0,\n      \"functions\": 6\n    },\n    \"parser\": {\n      \"path\": \"src/click/parser.py\",\n      \"loc\": 534,\n      \"classes\": 4,\n      \"functions\": 4\n    },\n    \"shell_completion\": {\n      \"path\": \"src/click/shell_completion.py\",\n      \"loc\": 797,\n      \"classes\": 7,\n      \"functions\": 13\n    },\n    \"termui\": {\n      \"path\": \"src/click/termui.py\",\n      \"loc\": 1025,\n      \"classes\": 0,\n      \"functions\": 27\n    },\n    \"testing\": {\n      \"path\": \"src/click/testing.py\",\n      \"loc\": 797,\n      \"classes\": 7,\n      \"functions\": 2\n    },\n    \"types\": {\n      \"path\": \"src/click/types.py\",\n      \"loc\": 1438,\n      \"classes\": 24,\n      \"functions\": 6\n    },\n    \"utils\": {\n      \"path\": \"src/click/utils.py\",\n      \"loc\": 677,\n      \"classes\": 3,\n      \"functions\": 13\n    }\n  },\n  \"public_api_count\": 64,\n  \"class_count\": 81,\n  \"function_count\": 128,\n  \"type_hierarchies\": {\n    \"ClickException\": [\n      \"exceptions.BadArgumentUsage\",\n      \"exceptions.BadOptionUsage\",\n      \"exceptions.BadParameter\",\n      \"exceptions.FileError\",\n      \"exceptions.MissingParameter\",\n      \"exceptions.NoArgsIsHelpError\",\n      \"exceptions.NoSuchCommand\",\n      \"exceptions.NoSuchOption\",\n      \"exceptions.UsageError\"\n    ],\n    \"Command\": [\n      \"core.CommandCollection\",\n      \"core.Group\",\n      \"core._BaseCommand\",\n      \"core._MultiCommand\"\n    ],\n    \"Exception\": [\n      \"exceptions.BadArgumentUsage\",\n      \"exceptions.BadOptionUsage\",\n      \"exceptions.BadParameter\",\n      \"exceptions.ClickException\",\n      \"exceptions.FileError\",\n      \"exceptions.MissingParameter\",\n      \"exceptions.NoArgsIsHelpError\",\n      \"exceptions.NoSuchCommand\",\n      \"exceptions.NoSuchOption\",\n      \"exceptions.UsageError\"\n    ],\n    \"ParamType\": [\n      \"types.BoolParamType\",\n      \"types.Choice\",\n      \"types.CompositeParamType\",\n      \"types.DateTime\",\n      \"types.FloatRange\",\n      \"types.FuncParamType\",\n      \"types.IntRange\",\n      \"types.StringParamType\",\n      \"types._NumberParamTypeBase\",\n      \"types._NumberRangeBase\"\n    ],\n    \"Parameter\": [\n      \"core.Argument\",\n      \"core.Option\"\n    ]\n  },\n  \"tests\": {\n    \"framework\": \"pytest\",\n    \"file_count\": 43,\n    \"test_function_count\": 573,\n    \"fixtures\": [\n      \"runner\"\n    ],\n    \"conventions\": {\n      \"uses_CliRunner\": 5,\n      \"uses_runner_fixture\": 20,\n      \"uses_isolated_filesystem\": 2,\n      \"uses_tmp_path\": 9\n    }\n  },\n  \"docs\": {\n    \"files\": 38,\n    \"headings\": 268\n  },\n  \"changelog\": {\n    \"file\": \"CHANGES.md\",\n    \"latest_versions\": [],\n    \"entries\": 0\n  },\n  \"build\": {\n    \"name\": \"click\",\n    \"version\": \"8.5.1\",\n    \"requires_python\": \">=3.10\",\n    \"dependencies\": [],\n    \"build_backend\": \"flit_core.buildapi\",\n    \"build_requires\": [\n      \"flit_core>=3.11,<4\"\n    ],\n    \"pytest\": {\n      \"testpaths\": [\n        \"tests\"\n      ],\n      \"addopts\": \"-m 'not stress'\",\n      \"filterwarnings\": [\n        \"error\"\n      ]\n    }\n  },\n  \"maintenance_notes\": 1\n}\n\npublic API (64): Abort, Argument, BOOL, BadArgumentUsage, BadOptionUsage, BadParameter, Choice, ClickException, Command, CommandCollection, Context, DateTime, FLOAT, File, FileError, FloatRange, Group, HelpFormatter, INT, IntRange, MissingParameter, NoSuchCommand, NoSuchOption, Option, ParamType, Parameter, ParameterSource, Path, STRING, Tuple, UNPROCESSED, UUID, UsageError, argument, clear, command, confirm, confirmation_option, custom_version_option, echo, echo_via_pager, edit, format_filename, get_app_dir, get_current_context, get_pager_file, getchar, group, help_option, launch, make_pass_decorator, open_file, option, pass_context, pass_obj, password_option, pause, progressbar, prompt, secho, style, unstyle, version_option, wrap_text\n",
   "exit": 0
  },
  "propose": {
   "cmd": "python3 -m veriforge harbor propose",
   "out": "P01-command_aliases                selected  selected           1.000  passed every gate\nP02-mutually_exclusive_options     selected  selected           0.934  passed every gate\nP03-duration_param_type            selected  selected           0.963  passed every gate\nP04-response_files                 selected  selected           0.948  passed every gate\nP05-help_examples                  selected  selected           0.946  passed every gate\nP06-dependent_options              rejected  duplicate          0.443  near-duplicate of selected P02-mutually_exclusive_options (behavioural similarity 0.733 >= 0.5)\nP07-command_prefix_matching        rejected  duplicate          0.459  near-duplicate of selected P01-command_aliases (behavioural similarity 0.607 >= 0.5)\nP08-bytesize_param_type            rejected  duplicate          0.413  near-duplicate of selected P03-duration_param_type (behavioural similarity 0.734 >= 0.5)\nP09-path_suffix_filter             rejected  implementability   0.575  no verified implementation strategy available (no feature recipe; LLM synthesis not enabled for this run)\nP10-deprecation_markers            rejected  novelty            0.000  already implemented at the baseline\nP11-hidden_commands                rejected  novelty            0.000  already implemented at the baseline\nP12-envvar_defaults                rejected  novelty            0.000  already implemented at the baseline\nP13-show_defaults                  rejected  novelty            0.000  already implemented at the baseline\nP14-case_insensitive_choices       rejected  novelty            0.000  already implemented at the baseline\nP15-command_chaining               rejected  novelty            0.000  already implemented at the baseline\nP16-config_default_map             rejected  novelty            0.000  already implemented at the baseline\nP17-cli_introspection              rejected  novelty            0.000  already implemented at the baseline\nP18-command_suggestions            rejected  novelty            0.000  already implemented at the baseline\nP19-note_core_2333                 rejected  scope              0.000  out of scope: defect / maintenance work, not feature development\n\nfunnel: {'selected': 5, 'duplicate': 3, 'implementability': 1, 'novelty': 9, 'scope': 1}  complete: True\n",
   "exit": 0
  },
  "oracle_f2p": {
   "cmd": "tail -n 3 click-feature-001-command-aliase__33e7gWP/verifier/fail_to_pass.log",
   "out": "\n....................                                                     [100%]\n20 passed in 0.04s\n",
   "exit": 0
  },
  "oracle_agent": {
   "cmd": "cat click-feature-001-command-aliase__33e7gWP/agent/oracle.txt",
   "out": "Checking patch src/click/core.py...\n src/click/core.py | 72 +++++++++++++++++++++++++++++++++++++++++++++++++++++--\n 1 file changed, 70 insertions(+), 2 deletions(-)\n",
   "exit": 0
  },
  "nop_f2p": {
   "cmd": "tail -n 3 click-feature-001-command-aliase__kaMuTAS/verifier/fail_to_pass.log",
   "out": "FAILED tests/test_command_aliases.py::test_nested_group_alias - TypeError: Co...\nFAILED tests/test_command_aliases.py::test_info_dict_lists_registered_names_only\n20 failed in 0.49s\n",
   "exit": 0
  },
  "nop_p2p": {
   "cmd": "tail -n 1 click-feature-001-command-aliase__kaMuTAS/verifier/pass_to_pass.log",
   "out": "1655 passed, 24 skipped, 30000 deselected, 1 xfailed in 4.32s\n",
   "exit": 0
  },
  "pytest": {
   "cmd": "python3 -m pytest tests -q",
   "out": "........                                                                 [100%]\n152 passed in 45.04s\n",
   "exit": 0
  },
  "oracle_stdout": {
   "cmd": "cat click-feature-001-command-aliase__33e7gWP/verifier/test-stdout.txt",
   "out": "[veriforge] reward=1.0 fail_to_pass=20/20 pass_to_pass=1655/1655\n",
   "exit": 0
  },
  "all_rewards": {
   "cmd": "python3 harbor_rewards.py harbor-jobs/",
   "out": "click-feature-001-command-aliases-nop            reward 0.0  errors 0\nclick-feature-001-command-aliases-oracle         reward 1.0  errors 0\nclick-feature-002-duration-param-type-nop        reward 0.0  errors 0\nclick-feature-002-duration-param-type-oracle     reward 1.0  errors 0\nclick-feature-003-response-files-nop             reward 0.0  errors 0\nclick-feature-003-response-files-oracle          reward 1.0  errors 0\nclick-feature-004-help-examples-nop              reward 0.0  errors 0\nclick-feature-004-help-examples-oracle           reward 1.0  errors 0\nclick-feature-005-mutually-exclusive-options-nop reward 0.0  errors 0\nclick-feature-005-mutually-exclusive-options-oracle reward 1.0  errors 0\n",
   "exit": 0
  },
  "nop_stdout": {
   "cmd": "cat click-feature-001-command-aliase__kaMuTAS/verifier/test-stdout.txt",
   "out": "[veriforge] reward=0.0 fail_to_pass=0/20 pass_to_pass=1655/1655\n",
   "exit": 0
  },
  "oracle_p2p": {
   "cmd": "tail -n 1 click-feature-001-command-aliase__33e7gWP/verifier/pass_to_pass.log",
   "out": "1655 passed, 24 skipped, 30000 deselected, 1 xfailed in 4.28s\n",
   "exit": 0
  }
 }
};
