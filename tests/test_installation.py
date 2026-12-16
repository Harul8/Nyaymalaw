"""What the installation does so far (docs/03_design/data.md, sections 2 to 4; part 11, section 2)."""
import json
import sqlite3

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


def test_nm_s_registration_with_google_is_taken_from_google_s_own_file(folder, tmp_path, capsys):
    given = tmp_path / "client_secret.json"
    given.write_text('{"web": {"client_id": "1234.apps.example.com", "project_id": "nm", "client_secret": "made-up-secret"}}', encoding="utf-8")
    told = installation.work(["--key", "google", "--from", str(given), "--data", str(folder)])
    assert json.loads(keys.find(folder, "google")) == {"client": "1234.apps.example.com", "secret": "made-up-secret"}
    assert "made-up" not in told + "".join(capsys.readouterr()) and b"made-up" not in (folder / "google.key").read_bytes()
    given.write_text('{"installed": {"client_id": "1", "client_secret": "made-up-secret"}}', encoding="utf-8")
    for more in (["--from", str(given)], []):
        with pytest.raises(WrongPlace) as refused:
            installation.work(["--key", "google", *more, "--data", str(folder)])
        assert "made-up-secret" not in str(refused.value)


def test_whether_a_version_fits_the_store_is_looked_at_and_nothing_is_changed(folder):
    assert "can open" in installation.work(["--fits", "--data", str(folder)])
    with sqlite3.connect(folder / "matters.db") as db:
        db.execute("UPDATE about SET version = version + 1")
    db.close()
    with pytest.raises(WrongPlace) as refused:
        installation.work(["--fits", "--data", str(folder)])
    assert "matters.db" in str(refused.value)


def test_who_may_sign_in_is_named_on_the_computer_and_their_address_is_not_kept(folder):
    told = installation.work(["--let-in", "the.owner@example.com", "--data", str(folder)])
    assert "the.owner" not in told
    assert not any(b"the.owner" in file.read_bytes() for file in folder.rglob("*") if file.is_file())
    with pytest.raises(WrongPlace):
        installation.work(["--let-in", "the owner", "--data", str(folder)])


def test_where_there_is_no_store_nothing_is_kept(tmp_path):
    for asked in (["--key", "openai"], ["--allow-norton"], ["--let-in", "the.owner@example.com"], ["--fits"]):
        with pytest.raises(WrongPlace):
            installation.work([*asked, "--data", str(tmp_path)])
    assert not list(tmp_path.iterdir())


def test_without_norton_s_certificate_on_the_computer_no_exception_is_made(folder, monkeypatch):
    monkeypatch.setattr("ssl.enum_certificates", lambda _: [])
    with pytest.raises(LookupError):
        installation.work(["--allow-norton", "--data", str(folder)])
    assert not (folder / ALLOWED).exists()
