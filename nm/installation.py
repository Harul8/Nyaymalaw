"""Makes NM's store on a new computer: the store key, the three database files and the files folder (docs/03_design/data.md, sections 2
to 4). It makes a store only where there is none. Since S17 it also qualifies an installation and admits a compatible new build.

    python -m nm.installation [--data FOLDER]                   makes the store
    python -m nm.installation --key openai [--data FOLDER]      asks for NM's key to a service, and keeps it protected by Windows
    python -m nm.installation --key openai --from .env          the same, with the key taken from a file of settings the owner already has
    python -m nm.installation --key google --from FILE          NM's registration with Google, from the file that Google gives (DR-028)
    python -m nm.installation --key gmail [--data FOLDER]       asks for the sender and its Gmail app password
    python -m nm.installation --upgrade-accounts --data FOLDER  updates the accounts schema in place
    python -m nm.installation --upgrade-matters --data FOLDER  updates a stopped matters store
    python -m nm.installation --upgrade-records --data FOLDER   adds the records schedule and diagnostic schema
    python -m nm.installation --import-owner DIR --data FOLDER  imports the sole eligible administrator's email and one-way password
    python -m nm.installation --let-in ADDRESS [--data FOLDER]  lets in whoever Google says has this email address, until joining is built
    python -m nm.installation --allow-norton [--data FOLDER]    allows the connections that Norton opens, until the public launch (DR-026)
    python -m nm.installation --qualify [--address A] --data F  prints what this installation runs and holds, and refuses what is unsafe
    python -m nm.installation --admit-build --data FOLDER       lets this compatible build, and no other, start the stopped installation
    python -m nm.installation --live-local --allowance 1 --overrun 10 --data FOLDER
                                                                the owner's local live route: real model calls and papers, held per matter
    python -m nm.installation --spending --data FOLDER          what each matter has spent on that route, and any lost call
    python -m nm.installation --protected-positions --data FOLDER
                                                                gives an installed store the protected positions its workspace needs
    python -m nm.installation --open-joining --data FOLDER      anyone with an email address may register (--close-joining stops it)
    python -m nm.installation --designate-owner EMAIL --provider password --data FOLDER
                                                                that email and password account is the owner's, with the console (DR-044)
    python -m nm.installation --grant-dollars 5 --to EMAIL --reason TEXT --data FOLDER
                                                                dollars an account may spend on the live route, while NM is stopped
    python -m nm.installation --seal-library LIBRARY --data FOLDER
                                                                records the fingerprint of each library index file into the data folder
    python -m nm.installation --settle-unknown CALL --cost DOLLARS --data FOLDER
                                                                settles a lost call at the provider's figure, so its matter can go on
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import sys
import sysconfig
from contextlib import closing
from decimal import Decimal, InvalidOperation
from getpass import getpass
from pathlib import Path

from nm import CODE_VERSION, gateway
from nm.front_door import accounts, registration
from nm.front_door.email_access import address_of
from nm.front_door.passwords import legacy
from nm.matter_store import shape as matters
from nm.records import shape as records
from nm.shared import database, locking, rehearsal
from nm.shared.failures import Failure
from nm.shared.place import WrongPlace, check_place, folder_given
from nm.shared.protected_position import Positions

KEY = "store.key"
FILES = "files"
POSITION_FOLDER = "synthetic-recovery"
POSITION_FILE = "positions.db"
POSITION_KEY = "position.key"
REHEARSAL_SHAPES = {matters.NAME: matters.SHAPE, accounts.NAME: accounts.SHAPE, records.NAME: records.SHAPE}
REHEARSAL_FILES = (*REHEARSAL_SHAPES, KEY, FILES)
REHEARSAL_PROTECTED = frozenset(REHEARSAL_SHAPES)
#: The only public address form: https and a name, with nothing after it, or this computer itself.
ADDRESS = re.compile(r"https://[a-z0-9-]+(\.[a-z0-9-]+)+|http://localhost:[0-9]{2,5}")

#: What the operator does when a start or a qualification check fails. The code's own words: never a secret, an address or a matter.
RECOVERY = {
    "build": "Start the admitted build, or admit this compatible build while NM is stopped: python -m nm.installation --admit-build --data FOLDER.",
    "contracts": "This build changes a card or a store shape. Start the admitted build; converting a store needs its own migration decision.",
    "store key": "Put the store key back in the data folder from the owner's custody, under the Windows account that runs NM, then start again.",
    "stores": "Restore the three stores from the latest verified package, with their own key, then qualify again.",
    "folder": "Start NM with the data folder, port and manifest that belong to this installation.",
    "space": "Free at least the measured restore space on the data volume, then qualify again.",
    "stopped": ("A store of this rehearsal has writes not yet taken in: NM is still running or did not stop cleanly. If it is running, stop "
                "it normally and try again. If it is not, restore the three stores from the latest verified package, with their own key: a "
                "rehearsal never starts on such writes."),
    "stopped, installed": ("A store has writes not yet taken in: NM is still running or did not stop cleanly. If it is running, stop it "
                           "normally and try again. If it is not, start NM normally once, so its stores take in their confirmed writes, stop "
                           "it, and qualify again. Restore from the latest verified package only if that start is refused."),
    "launcher": "Start the web server and worker together through NM's own launcher, not one program on its own.",
    "links": "Replace each link or shortcut inside the data folder with NM's own files; nothing is read through a link.",
    "source": "Install this build's code again from its package: one of its files is a link or lies outside it.",
    "target build": ("Start the target with the build it was installed with. Admitting another build to a PostgreSQL target has no "
                     "qualified control yet (return at S32)."),
    "privilege": "Run NM from an ordinary Windows account, not as an administrator.",
    "address": "Give the public address as https://name with nothing after it, or leave it out for this computer only.",
    "packages": "Install exactly the versions in requirements.txt into NM's own Python, then qualify again.",
    "service keys": "Enter the affected service key again with: python -m nm.installation --key SERVICE --data FOLDER. Its route stays off until then.",
}
#: A refused start names its failure code. Where one code covers different situations, each refusal site gives its own kind, and the
#: step follows the kind; otherwise the code. A code with no single right step has none, rather than a wrong one.
RECOVERY_BY_KIND = {"Contracts": "contracts", "NotAdmitted": "build", "NotStopped": "stopped", "Shape": "stores", "Source": "source",
                    "TargetBuild": "target build", "Links": "links", "NotLaunched": "launcher"}
RECOVERY_BY_CODE = {"store.key_missing": "store key", "store.version_unknown": "stores", "handover.refused": "folder",
                    "gateway.key_missing": "service keys"}
#: Routes that stay off on this installation until each has its own qualification and the owner's approval (S17, 5H paid evaluation).
#: Held by code, not observed at run time: the record says so.
ROUTES_OFF = {
    "model provider": "off: dispatch is held in code to a local test fixture",
    "web search": "off: not part of this build",
    "access mail": "off: refused before any credential is read or transport started",
    "independent recovery (H73)": "off: no destination is qualified",
}
#: Operating restrictions that are the owner's to manage and that no test here can change.
RESTRICTIONS = (
    "PostgreSQL and the web server listen on this computer only; the tunnel that brings others in is the owner's to disclose and run",
    "the security-software exception for this computer is the owner's (DR-026) and is never changed by NM",
    "NM runs as a program the owner starts; the Windows service, its account and its restart policy are a separate qualification",
    "a held start (records not confirmed) ends the program; the restart policy must start it again",
)


def make_store(folder: Path, *, rehearsal_key_check: bool = False) -> locking.Key:
    if folder.exists() and any(folder.iterdir()):
        raise WrongPlace("the data folder must be new or empty: nothing that is there is ever written over")
    folder.mkdir(parents=True, exist_ok=True)
    key = locking.Key.new()
    locking.keep(key, folder / KEY)
    database.create(folder / matters.NAME, matters.SHAPE, key)
    database.create(folder / accounts.NAME, accounts.SHAPE, key)
    database.create(folder / records.NAME, records.SHAPE, key if rehearsal_key_check else None)
    (folder / FILES).mkdir()
    return key


def make_rehearsal(folder: Path, mode: str, port: int, *, joining: bool = False) -> Path:
    """Prepare a newly invented store and bind its identity to an explicit mode."""
    if mode not in rehearsal.MODES or type(port) is not int or not 0 < port < 65536 or folder.is_symlink() or folder.is_junction() or type(joining) is not bool:
        raise Failure("handover.refused")
    make_store(folder, rehearsal_key_check=True)
    make_rehearsal_positions(folder)
    return rehearsal.seal_new(folder, mode, port, REHEARSAL_SHAPES, REHEARSAL_FILES, KEY, joining=joining)


def make_rehearsal_positions(folder: Path) -> None:
    """Provision an explicit, separate disposable witness for the synthetic rehearsal only."""
    destination = folder / POSITION_FOLDER
    destination.mkdir()
    key = locking.Key.new()
    locking.keep(key, destination / POSITION_KEY)
    with closing(Positions.make(destination / POSITION_FILE, key)) as positions:
        positions.commit("private-fault-gate", 0, "synthetic-fixture-start", {"state": "clear"})


#: The owner's switch that opens joining on an installed store to anyone with an email address (the owner's decision, 21 December
#: 2026). It is read at every admission, so closing it takes effect at once.
JOINING = "joining-open"


def joining_opened(folder: Path) -> bool:
    return (folder / JOINING).is_file()


def set_joining(folder: Path, opened: bool) -> str:
    if (folder / rehearsal.MANIFEST).exists():
        raise WrongPlace("a rehearsal's joining is fixed when it is made")
    if opened:
        (folder / JOINING).write_text("Opened by the owner with --open-joining.\n", encoding="utf-8")
        return "Joining is open: anyone with an email address can register. Close it with --close-joining"
    (folder / JOINING).unlink(missing_ok=True)
    return "Joining is closed: no new account can be made. Existing accounts sign in as before"


def has_positions(folder: Path) -> bool:
    """An installed store given its own protected positions on this computer (--protected-positions; the owner's live site,
    21 December 2026). Its programs open them as a rehearsal's do: the signed-in workspace cannot open without them."""
    return (folder / POSITION_FOLDER).is_dir()


def protected_positions(folder: Path) -> str:
    if (folder / rehearsal.MANIFEST).exists():
        raise WrongPlace("a rehearsal makes its own positions when it is made")
    if has_positions(folder):
        raise WrongPlace("this store already has its protected positions")
    make_rehearsal_positions(folder)
    return ("Protected positions are made, beside the store on this computer: they are not yet the independent recovery copy "
            "of the build plan. Restart NM to take them up")


def open_rehearsal_positions(folder: Path) -> Positions:
    destination = folder / POSITION_FOLDER
    if destination.is_symlink() or destination.is_junction() or any((destination / name).is_symlink() for name in (POSITION_FILE, POSITION_KEY)):
        raise Failure("store.version_mismatch", kind="SyntheticPosition")
    key = locking.find(destination / POSITION_KEY)
    return Positions(destination / POSITION_FILE, key)


def take_key(folder: Path, service: str, file: Path | None) -> str:
    if service not in gateway.keys.SERVICES:
        raise WrongPlace(f"NM uses no service called {service!r}. It uses: {', '.join(gateway.keys.SERVICES)}")
    # No way shows the key.
    if service == "google":
        if file is None:
            raise WrongPlace("Google's is taken from the file that Google gives: add --from and the file")
        given = _registration_in(file)
    elif service == "gmail":
        given = _gmail_registration(file)
    else:
        given = _key_in(file, gateway.keys.USUALLY_CALLED[service]) if file else getpass(f"NM's key to {service} (it will not be shown): ").strip()
    if not given:
        raise WrongPlace("no key was given")
    gateway.keys.keep(folder, service, given)
    return f"The key to {service} is kept, protected by Windows, in {folder}"


def _gmail_registration(file: Path | None) -> str:
    try:
        if file:
            settings = json.loads(_words_of(file))
        else:
            settings = {"sender": input("Gmail sender address: "), "password": getpass("Gmail app password (hidden): ")}
        sender, password = address_of(settings["sender"]), "".join(settings["password"].split())
        if not re.fullmatch(r"[A-Za-z0-9]{16}", password):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError, Failure):
        raise WrongPlace("Gmail needs a sender and a 16-character app password") from None
    return json.dumps({"sender": sender, "password": password})


def import_owner(folder: Path, source: Path) -> str:
    """Read legacy JSON as data. Never take a role, a session, any other account, or any other file."""
    key = locking.find(folder / KEY)
    accounts.upgrade(folder, key)
    store = accounts.Accounts.in_folder(folder, key)
    try:
        access = store.email_access()
        if access.owner_imported():
            return "The imported account was preserved"
        email, credential, name = _legacy_owner(source)
        try:
            added = access.import_legacy(email, credential, name)
        except Failure as refused:
            if refused.kind != "ImportConflict":
                raise
            raise WrongPlace("the legacy owner's address belongs to an existing account; the import cannot replace it") from None
    finally:
        store.close()
    return "One email account was imported" if added else "That address is already in the destination. Its account was preserved"


def _legacy_owner(source: Path) -> tuple[str, str, str]:
    matches = []
    unreadable = 0
    for file in source.glob("*.nm"):
        raw = file.read_bytes()
        if not raw.lstrip().startswith(b"{"):
            unreadable += 1
            continue
        try:
            row = json.loads(raw)
        except (UnicodeError, ValueError):
            raise WrongPlace("a legacy account record could not be read") from None
        if isinstance(row, dict) and row.get("user_type") == "admin":
            matches.append(row)
    if len(matches) != 1:
        raise WrongPlace(f"the legacy directory must contain one readable administrator record ({unreadable} unreadable records)")
    try:
        row = matches[0]
        identity = row["identity"]
        email = address_of(identity["email"])
        if row.get("suspended") or identity["id"].strip().casefold() != email:
            raise ValueError
        return email, legacy(row["credential"]), str(identity.get("name") or "")
    except (ValueError, KeyError, TypeError, AttributeError, Failure):
        raise WrongPlace("the legacy administrator does not have an eligible email and password") from None


def _registration_in(file: Path) -> str:
    try:
        web = json.loads(_words_of(file))["web"]
        return json.dumps({"client": str(web["client_id"]), "secret": str(web["client_secret"])})
    except (ValueError, KeyError, TypeError):
        raise WrongPlace(f"{file} is not the file Google gives for a web application") from None


def _words_of(file: Path) -> str:
    try:
        return file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        # Not passed on with its cause: the error can carry what the file holds.
        raise WrongPlace(f"{file} cannot be read as a file of settings") from None


def let_in(folder: Path, email: str) -> str:
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise WrongPlace("that is not an email address")
    known = accounts.Accounts.in_folder(folder, locking.find(folder / KEY))
    known.let_in(email)
    known.close()
    return "Whoever Google says has that address can now sign in"


def _value_after(words: list[str], flag: str, says: str) -> str:
    given = (words[words.index(flag) + 1:] or [""])[0]
    if not given or given.startswith("--"):
        raise WrongPlace(f"{flag} needs {says} after it")
    return given


def designate_owner(folder: Path, email: str, provider: str) -> str:
    """The owner is this designation and a sign-in through that Google or Microsoft identity, checked on every console operation (4B P2).
    The identity must already have signed in once, with an address its provider confirmed."""
    if provider not in ("google", "microsoft", "password"):
        raise WrongPlace("--provider is google, microsoft or password")
    known = accounts.Accounts.in_folder(folder, locking.find(folder / KEY))
    try:
        if provider == "password":
            # DR-044: the account that signs in with this email address and its password.
            known.designate_password_owner(email)
        else:
            known.designate_owner(email, provider)
    except Failure as refused:
        raise WrongPlace("no account signs in that way with that email address") from refused
    finally:
        known.close()
    if provider == "password":
        return ("That account is now the owner's. Sign in with its email address and password, from any browser, and the Owner console "
                "appears. A change asks for the password again once ten minutes have passed. Restart NM if it is running")
    return "That identity is now the owner's. A console operation needs a live session it opened"


def grant_dollars(folder: Path, email: str, dollars: str, reason: str) -> str:
    """DR-044: dollars for one account on the live route, and the units NM's work needs, given together."""
    if gateway.spending.limits(folder) is None:
        raise WrongPlace("live calls are not on for this data folder: dollars are spent only on the live route")
    known = accounts.Accounts.in_folder(folder, locking.find(folder / KEY),
                                        positions=open_rehearsal_positions(folder) if has_positions(folder) else None)
    known.dollars = gateway.spending.Dollars(folder)
    try:
        account = known.account_by_email(address_of(email))
        if account is None:
            raise WrongPlace("there is no account with that email address")
        standing = known.grant_dollars(account, dollars, reason, authorize=lambda db: "owner at the computer")
    except ValueError as wrong:
        raise WrongPlace(str(wrong)) from None
    finally:
        if known.positions is not None:
            known.positions.close()
        known.close()
    return f"Granted. That account has ${standing['granted'] / 1e6:.2f} in all, and {standing['left']}% left"


def publish_notice(folder: Path, name: str, summary: str, body: str) -> str:
    """A new revision, its full text and what changed. Every account then accepts it before giving NM anything new (FR-70)."""
    if name not in registration.NOTICES:
        raise WrongPlace("--publish-notice is one of: " + ", ".join(registration.NOTICES))
    known = accounts.Accounts.in_folder(folder, locking.find(folder / KEY))
    try:
        revision = known.registration.publish(name, summary, body)
    finally:
        known.close()
    return f"{registration.NOTICES[name]} revision {revision} is published. Each account accepts it before giving NM anything new"


def _key_in(file: Path, called: str) -> str:
    for line in _words_of(file).splitlines():
        name, _, value = line.partition("=")
        if name.strip() == called:
            return value.strip().strip("\"'")
    raise WrongPlace(f"{file} has no line that begins {called}=")


def recovery_for(refused: Failure) -> str | None:
    """The written step for a refusal: by the refusing site's kind where it gave one, else by its code, else none."""
    name = RECOVERY_BY_KIND.get(refused.kind or "") or RECOVERY_BY_CODE.get(refused.code)
    return RECOVERY[name] if name else None


def _custody(read) -> str:
    try:
        read()
    except Failure as missing:
        if missing.code not in ("store.key_missing", "gateway.key_missing"):
            raise
        return "unreadable by this Windows account"
    return "held, protected by Windows for this account"


def _packages() -> tuple[dict[str, str], list[str]]:
    """Each pinned package against the version actually installed in this Python, read from the installed package folders."""
    pinned = {}
    for line in (rehearsal.ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        found = re.match(r"([A-Za-z0-9_.-]+)==([^\s#]+)", line)
        if found:
            pinned[re.sub(r"[-_.]+", "_", found[1]).lower()] = found[2]
    installed = {}
    for place in {sysconfig.get_paths()["purelib"], sysconfig.get_paths()["platlib"]}:
        for info in Path(place).glob("*.dist-info"):
            name, _, version = info.name.removesuffix(".dist-info").rpartition("-")
            installed[re.sub(r"[-_.]+", "_", name).lower()] = version
    # As pip reads a pin: a pin without a local label is met by the same version with one (a local build such as +cpu).
    return pinned, sorted(name for name, version in pinned.items()
                          if installed.get(name) != version and ("+" in version or installed.get(name, "").split("+")[0] != version))


def _bytes_in(folder: Path) -> int:
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())


def _links_in(folder: Path) -> bool:
    """Whether the data folder holds a link, a junction or a file with a second name. Nothing is followed to find out."""
    waiting = [folder]
    while waiting:
        with os.scandir(waiting.pop()) as entries:
            for entry in entries:
                if entry.is_symlink() or entry.is_junction():
                    return True
                if entry.is_dir(follow_symlinks=False):
                    waiting.append(Path(entry.path))
                elif os.stat(entry.path, follow_symlinks=False).st_nlink != 1:
                    return True
    return False


SPACE_CHECK_MARK = ".nm-space-check"
SPACE_BASIS = ("local estimate: the stores and files copied whole twice beside the data folder; the real package format, the PostgreSQL "
               "restore and production volume and timing are measured at the target (S32)")


def measure_space(folder: Path) -> dict[str, int]:
    """Measured, never assumed: a consistent copy of the stores and files is made beside the data folder, as a package, and restored into a
    second copy, and what both occupy at once is counted with the live stores. Both copies are removed before this returns."""
    scratch = folder.parent / f".{folder.name}.space-check"
    if scratch.exists() or scratch.is_symlink():
        if scratch.is_symlink() or scratch.is_junction() or not (scratch / SPACE_CHECK_MARK).is_file():
            raise WrongPlace(f"{scratch} is in the way of the space check and is not one of its own copies; move it elsewhere first")
        # An interrupted check's own copies of the stores: removed before measuring again, so no copy outlives the check.
        shutil.rmtree(scratch)
    working = _bytes_in(folder)
    try:
        scratch.mkdir()
        (scratch / SPACE_CHECK_MARK).touch()
        package, restored = scratch / "package", scratch / "restored"
        for copy_to, copy_from in ((package, folder), (restored, package)):
            copy_to.mkdir(parents=True)
            for name in REHEARSAL_SHAPES:
                database.copy_whole(copy_from / name, copy_to / name)
            shutil.copytree(copy_from / FILES, copy_to / FILES)
        package_bytes, peak = _bytes_in(package), _bytes_in(scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if scratch.exists():
        raise WrongPlace(f"the space check could not remove {scratch}")
    return {"working_bytes": working, "package_bytes": package_bytes, "restore_peak_bytes": peak,
            "free_bytes": shutil.disk_usage(folder).free, "basis": SPACE_BASIS}


def qualify(folder: Path, address: str | None = None) -> dict:
    """S17: what this installation actually runs and holds, by role, and whether it is safe to start. It is printed for the operator and
    kept with the evidence, never in the records. It holds no secret, key, address or matter. A failed check names its recovery step."""
    checks: dict[str, bool] = {}
    linked = folder.is_symlink() or folder.is_junction()
    folder = folder.resolve(strict=True)
    manifest = folder / rehearsal.MANIFEST
    expected = None
    if manifest.is_file():
        try:
            expected = json.loads(manifest.read_text(encoding="utf-8"))
            if not isinstance(expected, dict) or not isinstance(expected.get("builds"), list):
                raise ValueError
        except (OSError, UnicodeError, ValueError):
            raise WrongPlace("this installation's manifest cannot be read; restore it with the stores from the latest verified package") from None
    checks["privilege"] = not locking.running_elevated()
    checks["address"] = address is None or ADDRESS.fullmatch(address) is not None
    pinned, differing = _packages()
    checks["packages"] = not differing
    build = rehearsal.build_id()
    if expected is not None:
        checks["build"] = build in expected.get("builds", [])
        checks["contracts"] = expected.get("compatible") == rehearsal.compatible(REHEARSAL_SHAPES)
    key = None
    try:
        key = locking.find(folder / KEY)
    except Failure as missing:
        if missing.code != "store.key_missing":
            raise
    checks["store key"] = key is not None
    # The records file carries the key's check only in a rehearsal; an installed store never locks its records.
    protected = REHEARSAL_PROTECTED if expected is not None else frozenset({matters.NAME, accounts.NAME})
    stores = {name: {"shape": [shape.holds, shape.version],
                     "fits": key is not None and database.matches_shape(folder / name, shape, key if name in protected else None)}
              for name, shape in REHEARSAL_SHAPES.items()}
    checks["stores"] = all(store["fits"] for store in stores.values())
    # Space is measured on stopped stores only: a store still being written belongs to a running pair.
    checks["stopped"] = not any((folder / (name + "-wal")).is_file() and (folder / (name + "-wal")).stat().st_size for name in REHEARSAL_SHAPES)
    checks["links"] = not (linked or _links_in(folder))
    measurable = checks["stores"] and checks["stopped"] and checks["links"]
    space = measure_space(folder) if measurable else {}
    if measurable:
        checks["space"] = space["free_bytes"] >= space["restore_peak_bytes"]
    custody = {"store key": "held, protected by Windows for this account" if key else "absent or unreadable"}
    for service in gateway.keys.SERVICES:
        custody[service] = _custody(lambda: gateway.keys.find(folder, service)) if gateway.keys.held(folder, service) else "absent"
    checks["service keys"] = not any(state.startswith("unreadable") for state in custody.values())
    google = custody["google"].startswith("held") and address is not None and checks["address"]
    failed = [name for name, passed in checks.items() if not passed]
    return {
        "result": "refused" if failed else "qualified",
        "versions": {"code": CODE_VERSION, "build": build, "release": rehearsal.release(), "python": platform.python_version(),
                     "database engine": database.engine(), "packages pinned": len(pinned),
                     "requirements digest": hashlib.sha256((rehearsal.ROOT / "requirements.txt").read_bytes()).hexdigest(),
                     "packages differing": differing},
        "stores": stores,
        "space": space,
        "custody": custody,
        "settings": {"installation": f"rehearsal ({expected['mode']})" if expected else "installed",
                     "joining open": bool(expected and expected.get("joining")),
                     "admitted builds": list(expected.get("builds", [])) if expected else [],
                     "public address": ("refused" if address and not checks["address"] else "this computer only" if address is None
                                        else "given, this computer" if address.startswith("http://localhost:") else "given, https"),
                     "sign-in": (["invented provider (scripted rehearsal)"] if expected and expected["mode"] == "scripted"
                                 else ["email and password"] + (["google"] if google and not expected else []))},
        "routes": dict(ROUTES_OFF) | _live_routes(folder) | {"basis": "held by code, not observed at run time"},
        "restrictions": list(RESTRICTIONS),
        "checks": {name: "passed" if passed else "failed" for name, passed in checks.items()} | ({} if measurable else {"space": "not measured"}),
        # A rehearsal never starts on unconfirmed writes; an installed store takes them in when it next starts normally.
        "recovery": {name: RECOVERY["stopped, installed" if name == "stopped" and expected is None else name] for name in failed},
    }


def admit_build(folder: Path) -> str:
    """S17 clean upgrade: admit this compatible build to the stopped installation, in place of the build admitted before."""
    admitted = rehearsal.admit(folder, REHEARSAL_SHAPES, REHEARSAL_FILES, KEY, REHEARSAL_PROTECTED)
    retired = [build[:16] for build in admitted["previous"] if build != admitted["admitted"]]
    return (f"Build {admitted['admitted'][:16]} is the only build admitted"
            + (f"; {', '.join(retired)} can no longer start" if retired else "; it already was"))


def _live_routes(folder: Path) -> dict[str, str]:
    try:
        given = gateway.spending.limits(folder)
    except Failure as damaged:
        if damaged.kind != "LiveSettingDamaged":
            raise
        return {"model provider": "off: the owner's live setting is damaged, so NM does not start"}
    if given is None:
        return {}
    return {"model provider": (f"on, the owner's local live route: ${given.allowance / 1e6:.2f} a matter, never more than "
                               f"${given.hard_stop / 1e6:.2f}, a lost call stops its matter until settled"),
            "paper intake": "on: text PDFs, checked by this computer's on-access protection" if given.papers else "off"}


def live_local(folder: Path, words: list[str]) -> str:
    """The owner's local live route (nm/gateway/spending.py): turn it on, see what each matter has spent, or settle a lost call."""
    if (folder / rehearsal.MANIFEST).exists():
        raise WrongPlace("a rehearsal never calls the real model")
    if "--live-local" in words:
        try:
            chosen = gateway.spending.turn_on(folder, _value_after(words, "--allowance", "dollars for each matter"),
                                              _value_after(words, "--overrun", "a percentage") if "--overrun" in words else "0",
                                              papers="--no-papers" not in words)
        except ValueError as wrong:
            raise WrongPlace(str(wrong)) from None
        return (f"Live calls are on for this data folder: ${chosen.allowance / 1e6:.2f} a matter, never more than "
                f"${chosen.hard_stop / 1e6:.2f}; papers {'on' if chosen.papers else 'off'}. Restart NM to take it up")
    given = gateway.spending.limits(folder)
    if given is None:
        raise WrongPlace("live calls are not on for this data folder")
    ledger = gateway.spending.Spending(folder, given)
    if "--settle-unknown" in words:
        try:
            dollars = Decimal(_value_after(words, "--cost", "the dollars the provider's usage page shows for that call"))
            settled = ledger.reconcile(_value_after(words, "--settle-unknown", "the lost call's number"), int(dollars * 1_000_000))
        except (ValueError, InvalidOperation) as wrong:
            raise WrongPlace(str(wrong) or "the cost is a number of dollars") from None
        return f"Settled. That matter has now used ${settled['used'] / 1e6:.4f}"
    return json.dumps([row | {"used": f"${row['used'] / 1e6:.4f}"} for row in ledger.report()], indent=2)


def work(words: list[str]) -> str:
    folder = folder_given(words)
    if "--qualify" in words:
        if "--data" not in words:
            raise WrongPlace("say which data folder to qualify with --data FOLDER")
        given = None
        if "--address" in words:
            given = (words[words.index("--address") + 1:] or [""])[0]
            if not given or given.startswith("--"):
                raise WrongPlace("--address needs the public address after it")
        return json.dumps(qualify(folder, given), indent=2)
    if "--admit-build" in words:
        return admit_build(folder)
    if "--protected-positions" in words:
        if "--data" not in words or not (folder / KEY).exists():
            raise WrongPlace("say which of NM's data folders with --data FOLDER")
        return protected_positions(folder)
    if "--seal-library" in words:
        if "--data" not in words or not (folder / KEY).exists():
            raise WrongPlace("say which of NM's data folders with --data FOLDER")
        from nm.authority_sources.library import APPROVED_EDITIONS, SEALED, seal_library
        edition = seal_library(Path(_value_after(words, "--seal-library", "the folder that holds legal_database")), folder / SEALED)
        return (f"Sealed as {edition}. " + ("The owner has approved this edition. Restart NM to use it" if edition in APPROVED_EDITIONS else
                "The owner's approval of this edition must be recorded in APPROVED_EDITIONS before NM uses it"))
    if "--grant-dollars" in words:
        if "--data" not in words or not (folder / KEY).exists():
            raise WrongPlace("say which of NM's data folders with --data FOLDER")
        return grant_dollars(folder, _value_after(words, "--to", "the account's email address"),
                             _value_after(words, "--grant-dollars", "the dollars to grant, such as 5"),
                             _value_after(words, "--reason", "why, in a few words"))
    if {"--open-joining", "--close-joining"} & set(words):
        if "--data" not in words or not (folder / KEY).exists():
            raise WrongPlace("say which of NM's data folders with --data FOLDER")
        return set_joining(folder, "--open-joining" in words)
    if {"--live-local", "--spending", "--settle-unknown"} & set(words):
        if "--data" not in words or not (folder / KEY).exists():
            raise WrongPlace("say which of NM's data folders with --data FOLDER")
        return live_local(folder, words)
    if {"--key", "--allow-norton", "--let-in", "--upgrade-accounts", "--upgrade-matters", "--upgrade-records", "--import-owner", "--designate-owner", "--publish-notice"} & set(words):
        if not (folder / KEY).exists():
            raise WrongPlace(f"there is no store of NM's in {folder}")
    if "--key" in words:
        return take_key(folder, words[words.index("--key") + 1], Path(words[words.index("--from") + 1]) if "--from" in words else None)
    if "--let-in" in words:
        return let_in(folder, words[words.index("--let-in") + 1])
    if "--import-owner" in words:
        return import_owner(folder, Path(words[words.index("--import-owner") + 1]))
    if "--designate-owner" in words:
        return designate_owner(folder, _value_after(words, "--designate-owner", "the owner's email address"),
                               _value_after(words, "--provider", "google or microsoft") if "--provider" in words else "")
    if "--publish-notice" in words:
        if "--summary" not in words or "--text" not in words:
            raise WrongPlace("give the full revised notice with --text TEXT and say what changed with --summary TEXT")
        return publish_notice(folder, _value_after(words, "--publish-notice", "the notice's name"),
                              _value_after(words, "--summary", "what changed"),
                              _value_after(words, "--text", "the full revised notice"))
    if "--upgrade-matters" in words:
        key = locking.find(folder / KEY)
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.PRIOR_SHAPE, matters.ROTATION_SHAPE,
                                                (matters.ROTATION_TABLE,), key=key)
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
            changed = False
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.ROTATION_SHAPE, matters.DELETION_SHAPE,
                                                matters.DELETION_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.DELETION_SHAPE, matters.PRESENTATION_SHAPE,
                                                matters.PRESENTATION_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.PRESENTATION_SHAPE, matters.FOLDER_SHAPE,
                                                matters.FOLDER_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.FOLDER_SHAPE, matters.RENDITION_SHAPE,
                                                matters.RENDITION_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.RENDITION_SHAPE, matters.STANDING_SHAPE,
                                                matters.STANDING_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.STANDING_SHAPE, matters.FEEDBACK_SHAPE,
                                                matters.FEEDBACK_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.FEEDBACK_SHAPE, matters.EFFORT_SHAPE,
                                                matters.EFFORT_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.EFFORT_SHAPE, matters.REVIEW_LIMIT_SHAPE,
                                                matters.REVIEW_LIMIT_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.REVIEW_LIMIT_SHAPE, matters.ISSUE_ACCOUNT_SHAPE,
                                                matters.ISSUE_ACCOUNT_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        try:
            changed = database.Database.upgrade(folder / matters.NAME, matters.ISSUE_ACCOUNT_SHAPE, matters.SHOWN_FIRST_SHAPE,
                                                matters.SHOWN_FIRST_TABLES, key=key) or changed
        except Failure as later:
            if later.code != "store.version_unknown":
                raise
        changed = database.Database.upgrade(folder / matters.NAME, matters.SHOWN_FIRST_SHAPE, matters.SHAPE,
                                            matters.PAPER_LIST_TABLES, key=key) or changed
        return "The matters file was updated" if changed else "The matters file is already current"
    if "--upgrade-accounts" in words:
        changed = accounts.upgrade(folder, locking.find(folder / KEY))
        return "The accounts file was updated" if changed else "The accounts file is already current"
    if "--upgrade-records" in words:
        if "--data" not in words:
            raise WrongPlace("say which stopped data folder to upgrade with --data FOLDER")
        wal = folder / (records.NAME + "-wal")
        if wal.exists() and wal.stat().st_size:
            raise WrongPlace("stop NM cleanly before upgrading records")
        key = locking.find(folder / KEY) if (folder / rehearsal.MANIFEST).exists() else None
        changed = records.upgrade(folder, key)
        return "The records file was updated" if changed else "The records file is already current"
    if "--allow-norton" in words:
        gateway.allow_norton(folder)
        return "NM now allows the connections that Norton opens on this computer, and no other's (DR-026)"
    check_place(folder)
    make_store(folder)
    return f"NM's store is made, in {folder}"


if __name__ == "__main__":
    try:
        said = work(sys.argv)
    except WrongPlace as problem:
        raise SystemExit(f"Nothing was done: {problem}.") from problem
    except Failure as refused:
        step = recovery_for(refused)
        raise SystemExit(f"Nothing was done: {refused.code}." + (f" {step}" if step else "")) from refused
    print(said)
    if "--qualify" in sys.argv and json.loads(said)["result"] != "qualified":
        sys.exit(1)
