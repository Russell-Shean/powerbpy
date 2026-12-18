"""Build every scenario dashboard and run every file check against it.

Each (scenario, check) pair is its own test, so a known bug in one check
does not hide failures in the others.
"""

# pylint: disable=missing-function-docstring, redefined-outer-name, unused-argument, use-implicit-booleaness-not-comparison

import pytest

import pbi_checks
from scenarios import SCENARIOS, SCENARIOS_BY_NAME

CHECK_CASES = [
    pytest.param(scenario.name, check_name, id=f"{scenario.name}-{check_name}")
    for scenario in SCENARIOS
    for check_name in pbi_checks.ALL_CHECKS
]


@pytest.mark.parametrize("scenario_name", [s.name for s in SCENARIOS])
def test_scenario_builds(scenario_name, built_scenario, request):
    """Building the scenario must not raise."""
    scenario = SCENARIOS_BY_NAME[scenario_name]
    if scenario.build_bug:
        request.applymarker(
            pytest.mark.xfail(reason=f"KNOWN BUG: {scenario.build_bug}", strict=True)
        )
    assert built_scenario(scenario_name).is_dir()


@pytest.mark.parametrize(("scenario_name", "check_name"), CHECK_CASES)
def test_scenario_passes_check(scenario_name, check_name, built_scenario, request):
    """Every generated project must pass every structural check."""
    scenario = SCENARIOS_BY_NAME[scenario_name]
    if scenario.build_bug:
        pytest.skip(f"scenario cannot be built yet: {scenario.build_bug}")
    reason = scenario.known_failures().get(check_name)
    if reason:
        request.applymarker(pytest.mark.xfail(reason=f"KNOWN BUG: {reason}", strict=True))

    project = built_scenario(scenario_name)
    problems = pbi_checks.ALL_CHECKS[check_name](project)

    assert problems == [], "\n".join(problems)
