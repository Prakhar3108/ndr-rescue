"""The evaluation sets must not regress. (Numbers and their history: docs/evaluation.md)"""

import pytest

from evals import hard_cases, heldout2_cases, heldout3_cases, heldout4_cases, heldout_cases
from evals.run import run_set, samples


@pytest.mark.parametrize("name,cases", [
    ("samples-1", samples()[:100]), ("samples-2", samples()[100:200]), ("samples-3", samples()[200:]),
    ("hard", hard_cases.as_dicts()), ("heldout", heldout_cases.as_dicts()), ("heldout2", heldout2_cases.as_dicts()), ("heldout3", heldout3_cases.as_dicts()),
    ("heldout4", heldout4_cases.as_dicts()),
])
async def test_all_conversations_end_right(name, cases):
    results = (await run_set(cases, faults=False))[:-1]
    assert {r["case"]["conversation_id"]: r["problems"] for r in results if r["problems"]} == {}
