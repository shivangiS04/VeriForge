import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FIXTURE_REPO = ROOT / "fixtures" / "shopcart"


@pytest.fixture(scope="session")
def ctx():
    from veriforge.ingest import ingest
    return ingest(str(FIXTURE_REPO))


@pytest.fixture(scope="session")
def recipes():
    from veriforge.recipes import all_recipes
    return all_recipes()
