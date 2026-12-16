import pytest

from tests.authority_sources.small_library import Reader, make


@pytest.fixture
def place(tmp_path):
    """The folder that holds the library and what belongs beside it."""
    make(tmp_path)
    return tmp_path


@pytest.fixture
def reader(place):
    return Reader(place)
