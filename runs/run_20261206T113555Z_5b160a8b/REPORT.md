# VeriForge validation report - `run_20261206T113555Z_5b160a8b`

Every number below was produced by executing the generated artefacts in isolated snapshots during this run. Nothing here is estimated.

## Source repository

- **Repository**: `shopcart` (`fixtures/shopcart`)
- **Content hash**: `5b160a8bf5ab7a42b5e7dc01f598fcb2ff4f73558e8e2c853d7a4d124f5ca0ce`
- **Git commit**: `33b3f51063fc1deaea09c4896d10cad56d471464` (working tree dirty)
- **Languages**: Python (829 LOC)
- **Frameworks detected**: Flask, pytest
- **Modules / symbols / routes analysed**: 10 / 72 / 12
- **Pre-existing test command**: `python3 -m pytest`

## Generation configuration

- **Provider**: `{'provider': 'deterministic-analyzer', 'live_model_calls': False}`
- **Prompt/template version**: `vf-templates/2026.12.1`
- **Environment**: Python 3.11.4, pytest 7.4.3, macOS-26.3-arm64-arm-64bit
- **Repeat runs per task**: 2

## Totals

| Metric | Value |
| --- | --- |
| Recipes available | 6 |
| Tasks generated | 6 |
| Tasks validated | 6 |
| Tasks rejected | 0 |
| Acceptance test functions generated | 95 |
| Acceptance test cases executed (after parametrisation) | 109 |
| Acceptance tests failing on baseline (confirmed absent behaviour) | 73 |
| Pre-existing tests re-run against references | 180 |
| Tasks with a matching repeat run | 6 |
| Wall-clock duration | 17.66s |

## Per-task evidence

| Task | Category | Diff. | Test fns | Cases | Fail on baseline | Pass on reference | Regression | Repeat match | Quality | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `VF-DISCOUNT-CODES-a0574ec0`<br>Support discount codes during pricing and checkout | feature_implementation | medium | 19 | 19 | 17/19 | 19/19 | 30 passed | yes | 87.97 (excellent) | **VALIDATED** |
| `VF-QUANTITY-VALIDATION-304ba8dc`<br>Validate cart item quantities before reserving inventory | data_validation | easy | 15 | 22 | 10/22 | 22/22 | 30 passed | yes | 96.32 (excellent) | **VALIDATED** |
| `VF-INVENTORY-OVERSELL-6ee11f60`<br>Fix oversell: reservations ignore units already reserved | bug_fix | medium | 14 | 14 | 8/14 | 14/14 | 30 passed | yes | 95.35 (excellent) | **VALIDATED** |
| `VF-PRODUCT-PAGINATION-c33fe4a6`<br>Paginate the product listing endpoint | api_enhancement | medium | 15 | 21 | 19/21 | 21/21 | 30 passed | yes | 96.42 (excellent) | **VALIDATED** |
| `VF-CHECKOUT-IDEMPOTENCY-2a269f7d`<br>Make order placement idempotent under client retries | integration | hard | 16 | 17 | 12/17 | 17/17 | 30 passed | yes | 93.92 (excellent) | **VALIDATED** |
| `VF-DIGITAL-SHIPPING-f1536549`<br>Stop charging shipping on digital-only orders | edge_case_handling | medium | 16 | 16 | 7/16 | 16/16 | 30 passed | yes | 93.8 (excellent) | **VALIDATED** |

## Validation checks per task

### `VF-DISCOUNT-CODES-a0574ec0`

| Check | Result |
| --- | --- |
| baseline suite green | yes |
| baseline fails as expected | yes |
| baseline not already satisfied | yes |
| reference patch applies | yes |
| no regressions | yes |
| no pre existing tests removed | yes |
| reference passes acceptance | yes |
| deterministic repeat | yes |
| tests have meaningful assertions | yes |

Failing on the unmodified repository: `test_percentage_discount_applied_to_subtotal`, `test_fixed_discount_applied_to_subtotal`, `test_tax_is_charged_on_the_discounted_base`, `test_total_equals_discounted_subtotal_plus_shipping_and_tax`, `test_free_shipping_threshold_uses_the_discounted_subtotal`, `test_discount_is_capped_at_the_subtotal` (+11 more)

- 17 of 19 acceptance tests fail on the baseline and all pass on the reference; 30 pre-existing tests still pass

Commands executed:

    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_discount_codes.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_discount_codes.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_discount_codes.py

### `VF-QUANTITY-VALIDATION-304ba8dc`

| Check | Result |
| --- | --- |
| baseline suite green | yes |
| baseline fails as expected | yes |
| baseline not already satisfied | yes |
| reference patch applies | yes |
| no regressions | yes |
| no pre existing tests removed | yes |
| reference passes acceptance | yes |
| deterministic repeat | yes |
| tests have meaningful assertions | yes |

Failing on the unmodified repository: `test_non_integer_quantity_rejected[2]`, `test_non_integer_quantity_rejected[2.5]`, `test_non_integer_quantity_rejected[None]`, `test_non_integer_quantity_rejected[bad3]`, `test_non_integer_quantity_rejected[bad4]`, `test_non_integer_quantity_rejected[True]` (+4 more)

- 10 of 22 acceptance tests fail on the baseline and all pass on the reference; 30 pre-existing tests still pass

Commands executed:

    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_quantity_validation.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_quantity_validation.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_quantity_validation.py

### `VF-INVENTORY-OVERSELL-6ee11f60`

| Check | Result |
| --- | --- |
| baseline suite green | yes |
| baseline fails as expected | yes |
| baseline not already satisfied | yes |
| reference patch applies | yes |
| no regressions | yes |
| no pre existing tests removed | yes |
| reference passes acceptance | yes |
| deterministic repeat | yes |
| tests have meaningful assertions | yes |

Failing on the unmodified repository: `test_second_reservation_cannot_exceed_remaining_stock`, `test_available_never_goes_negative`, `test_repeated_small_reservations_stop_at_stock`, `test_reserved_total_never_exceeds_on_hand`, `test_out_of_stock_error_reports_available_units`, `test_two_carts_cannot_oversell_the_same_units` (+2 more)

- 8 of 14 acceptance tests fail on the baseline and all pass on the reference; 30 pre-existing tests still pass

Commands executed:

    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_inventory_oversell.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_inventory_oversell.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_inventory_oversell.py

### `VF-PRODUCT-PAGINATION-c33fe4a6`

| Check | Result |
| --- | --- |
| baseline suite green | yes |
| baseline fails as expected | yes |
| baseline not already satisfied | yes |
| reference patch applies | yes |
| no regressions | yes |
| no pre existing tests removed | yes |
| reference passes acceptance | yes |
| deterministic repeat | yes |
| tests have meaningful assertions | yes |

Failing on the unmodified repository: `test_default_page_metadata`, `test_per_page_limits_the_payload`, `test_total_pages_is_ceiling_division`, `test_has_next_on_first_of_several_pages`, `test_second_page_is_disjoint_from_the_first`, `test_last_page_is_partial_and_has_no_next` (+13 more)

- 19 of 21 acceptance tests fail on the baseline and all pass on the reference; 30 pre-existing tests still pass

Commands executed:

    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_product_pagination.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_product_pagination.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_product_pagination.py

### `VF-CHECKOUT-IDEMPOTENCY-2a269f7d`

| Check | Result |
| --- | --- |
| baseline suite green | yes |
| baseline fails as expected | yes |
| baseline not already satisfied | yes |
| reference patch applies | yes |
| no regressions | yes |
| no pre existing tests removed | yes |
| reference passes acceptance | yes |
| deterministic repeat | yes |
| tests have meaningful assertions | yes |

Failing on the unmodified repository: `test_retry_returns_the_same_order`, `test_replay_survives_the_emptied_cart`, `test_third_retry_is_still_a_replay`, `test_replayed_payload_matches_the_original_totals`, `test_key_is_whitespace_insensitive`, `test_reusing_a_key_for_another_cart_conflicts` (+6 more)

- 12 of 17 acceptance tests fail on the baseline and all pass on the reference; 30 pre-existing tests still pass

Commands executed:

    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_checkout_idempotency.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_checkout_idempotency.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_checkout_idempotency.py

### `VF-DIGITAL-SHIPPING-f1536549`

| Check | Result |
| --- | --- |
| baseline suite green | yes |
| baseline fails as expected | yes |
| baseline not already satisfied | yes |
| reference patch applies | yes |
| no regressions | yes |
| no pre existing tests removed | yes |
| reference passes acceptance | yes |
| deterministic repeat | yes |
| tests have meaningful assertions | yes |

Failing on the unmodified repository: `test_digital_only_cart_pays_no_shipping`, `test_digital_only_total_excludes_shipping`, `test_digital_only_unit_level`, `test_threshold_is_assessed_on_the_physical_subtotal`, `test_physical_subtotal_exactly_at_the_threshold_ships_free`, `test_physical_subtotal_one_cent_below_the_threshold_pays_shipping` (+1 more)

- 7 of 16 acceptance tests fail on the baseline and all pass on the reference; 30 pre-existing tests still pass

Commands executed:

    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_digital_shipping.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp>
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_digital_shipping.py
    python -m pytest -p no:cacheprovider -q --junitxml=<tmp> tests/test_vf_digital_shipping.py

## Variation

- **Challenges compared**: 6 (15 pairs)
- **Mean pairwise similarity**: 0.0511 (max 0.1875, min 0.0065)
- **Near-duplicate threshold**: 0.55 - 0 pair(s) above it
- **Distinct categories**: 6 ({'feature_implementation': 1, 'data_validation': 1, 'bug_fix': 1, 'api_enhancement': 1, 'integration': 1, 'edge_case_handling': 1}), normalised entropy 1.0
- **Difficulty spread**: {'medium': 4, 'easy': 1, 'hard': 1}, normalised entropy 0.7897
- **Repository files touched across the set**: 9
- **Distinct test scenario classes**: 21 (backward_compatibility, boundary, bug_reproduction, clamping, composition, conflict, determinism, edge_case, error_payload, happy_path, http_contract, integration, invalid_input, invariant, mixed_input, ordering, persistence, regression, replay, schema, side_effects)
- **Verdict**: no near-duplicates; 6 engineering categories across 9 repository files

## Known limitations

- Validation runs each snapshot as a subprocess in an isolated temporary directory with a timeout and a scrubbed environment. That is process isolation, **not** a security sandbox; untrusted candidate patches should be evaluated in a container or VM.
- The recipe library is shape-matched against the target repository. A repository without the anchors a recipe needs yields fewer tasks rather than invalid ones; the rejected table above reports every such case.
- Reference patches and acceptance tests are synthesised deterministically from static analysis. With `--provider anthropic` a model may rewrite narrative prose only; any model-added acceptance criterion is labelled prose-only and is not machine-verified.
- Only Python repositories are analysed at symbol level today; other languages are ingested and inventoried but have no recipes.
- Expiry-dated fixtures (for example the expired discount code) are evaluated against the system clock, so those tests assume a current date after 2020.
- LLM generation is stochastic by nature. VeriForge therefore guarantees deterministic **validation and replay** of stored artefacts, not deterministic regeneration of prose.
