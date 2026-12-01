import pytest

from scc.synth import generate


@pytest.fixture(scope="session")
def dataset():
    calls, truths = generate(n=60, seed=11)
    return calls, {t["call_id"]: t for t in truths}
