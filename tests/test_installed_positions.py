"""An installed store's own protected positions (--protected-positions): the signed-in workspace needs them (the owner's live site,
21 December 2026). Without them the private view refuses every signed-in visitor with store.busy."""
from contextlib import closing

import pytest

from nm import installation
from nm.shared.place import WrongPlace


def test_an_installed_store_is_given_its_positions_once_and_its_programs_find_them(tmp_path):
    folder = tmp_path / "store"
    installation.make_store(folder)
    assert not installation.has_positions(folder), "a new store has none until the owner makes them"
    told = installation.work(["--protected-positions", "--data", str(folder)])
    assert "Restart NM" in told and installation.has_positions(folder)
    with closing(installation.open_rehearsal_positions(folder)) as positions:
        assert positions.read("private-fault-gate").payload == {"state": "clear"}
    with pytest.raises(WrongPlace, match="already has"):
        installation.work(["--protected-positions", "--data", str(folder)])


def test_a_folder_that_is_not_a_store_is_refused(tmp_path):
    with pytest.raises(WrongPlace):
        installation.work(["--protected-positions", "--data", str(tmp_path / "nothing")])
