import pytest

from lmu_setup_coach.core.session_analysis import use_length_cache


@pytest.fixture(autouse=True)
def _no_length_cache_left_behind():
    yield
    use_length_cache(None)
