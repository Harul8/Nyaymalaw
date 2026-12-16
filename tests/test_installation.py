"""What the installation does so far (docs/03_design/data.md, sections 2 to 4; part 11, section 2)."""
import pytest

from nm import installation
from nm.gateway import keys
from nm.gateway.connection import ALLOWED
from nm.shared.place import WrongPlace


@pytest.fixture
def folder(tmp_path):
    installation.make_store(tmp_path / "data")
    return tmp_path / "data"


def test_the_owner_enters_a_key_once_and_it_is_kept_unreadable(folder, monkeypatch):
    for given in ("sk-the-first\n", " sk-the-second "):
        monkeypatch.setattr(installation, "getpass", lambda _: given)
        told = installation.work(["--key", "openai", "--data", str(folder)])
        assert "sk-" not in told and keys.find(folder, "openai") == given.strip()
    assert {path.name for path in folder.glob("openai*")} == {"openai.key"} and b"sk-" not in (folder / "openai.key").read_bytes()
    monkeypatch.setattr(installation, "getpass", lambda _: "")
    for wrong in (["--key", "openai"], ["--key", "another"]):
        with pytest.raises(WrongPlace):
            installation.work([*wrong, "--data", str(folder)])


def test_a_key_the_owner_already_has_in_a_file_is_taken_from_it_and_the_file_is_left_as_it_was(folder, tmp_path, capsys):
    settings = tmp_path / "settings"
    settings.write_text('# mine\nOTHER=1\nOPENAI_API_KEY = "sk-from-the-file"\n', encoding="utf-8")
    before = settings.read_bytes()
    told = installation.work(["--key", "openai", "--from", str(settings), "--data", str(folder)])
    assert keys.find(folder, "openai") == "sk-from-the-file" and settings.read_bytes() == before
    assert "sk-" not in told + "".join(capsys.readouterr())
    settings.write_text("OPENAI_API_KEY=\n", encoding="utf-8")
    for file in (settings, tmp_path / "nowhere", folder / "store.key"):
        with pytest.raises(WrongPlace) as refused:
            installation.work(["--key", "openai", "--from", str(file), "--data", str(folder)])
        assert "sk-" not in str(refused.value)
    assert keys.find(folder, "openai") == "sk-from-the-file"


def test_where_there_is_no_store_nothing_is_kept(tmp_path):
    for asked in (["--key", "openai"], ["--allow-norton"]):
        with pytest.raises(WrongPlace):
            installation.work([*asked, "--data", str(tmp_path)])
    assert not list(tmp_path.iterdir())


def test_without_norton_s_certificate_on_the_computer_no_exception_is_made(folder, monkeypatch):
    monkeypatch.setattr("ssl.enum_certificates", lambda _: [])
    with pytest.raises(LookupError):
        installation.work(["--allow-norton", "--data", str(folder)])
    assert not (folder / ALLOWED).exists()
