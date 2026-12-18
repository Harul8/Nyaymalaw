"""S40 only. The synthetic cluster is local to one test session, never a running installation."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import secrets
import socket
import sqlite3
import subprocess
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path

import psycopg
from psycopg import sql

from nm.front_door import accounts
from nm.matter_store import shape as matters
from nm.records import shape as records
from nm.shared.failures import Failure
from nm.shared.postgres import AREAS, Postgres, Target, VERSION, manifest, restricted

SCHEMAS = {one.holds: one for one in (accounts.SHAPE, matters.SHAPE, records.SHAPE)}


class Cluster:
    def __init__(self, folder: Path):
        self.folder = folder
        self.bin = Path(os.environ["NM_TEST_PG_BIN"]).resolve(strict=True)
        self.credentials = {role: secrets.token_urlsafe(32) for role in ("bootstrap", *AREAS)}
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
        with closing(socket.socket()) as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        self.database = "nm_test_" + secrets.token_hex(6)

    def run(self, program, *args, admin=False):
        env = self.env.copy()
        if admin:
            env.update(PGHOST="127.0.0.1", PGSSLMODE="disable", PGGSSENCMODE="disable",
                        PGPORT=str(self.port), PGUSER="bootstrap", PGPASSWORD=self.credentials["bootstrap"])
        stream = subprocess.DEVNULL if program == "pg_ctl" else subprocess.PIPE
        try:
            return subprocess.run([self.bin / (program + ".exe"), *args], env=env, check=True, text=True, errors="replace",
                                  stdout=stream, stderr=stream, timeout=60,
                                  creationflags=subprocess.CREATE_NO_WINDOW).stdout
        except subprocess.CalledProcessError as error:
            if program != "initdb":
                raise
            detail = "\n".join((error.stdout or "", error.stderr or ""))
            for credential in self.credentials.values():
                detail = detail.replace(credential, "[redacted]")
            raise RuntimeError(f"initdb failed ({error.returncode}): {detail[-2048:]}") from None

    def start(self):
        assert self.run("postgres", "--version").strip().endswith(" 17.12")
        with tempfile.NamedTemporaryFile(dir=self.folder.parent, delete_on_close=False) as p:
            p.write(self.credentials["bootstrap"].encode() + b"\n")
            p.close()
            self.run("initdb", "-D", self.folder, "-U", "bootstrap", "--pwfile", p.name, "-A", "scram-sha-256",
                     "--locale=C", "-E", "UTF8")
        self.run("pg_ctl", "-D", self.folder, "-l", self.folder / "test.log", "-w", "start",
                 "-o", f"-p {self.port} -h 127.0.0.1 -c shared_buffers=16MB -c deadlock_timeout=150ms")

    def stop(self):
        self.run("pg_ctl", "-D", self.folder, "-w", "stop", "-m", "fast")

    def admin(self, database="postgres"):
        return psycopg.connect(host="127.0.0.1", hostaddr="127.0.0.1", user="bootstrap", port=self.port,
                               password=self.credentials["bootstrap"], dbname=database, autocommit=True,
                               sslmode="disable", gssencmode="disable")

    def provision(self):
        with self.admin() as db:
            assert db.info.server_version == VERSION
            assert db.execute("SHOW listen_addresses").fetchone() == ("127.0.0.1",)
            for area in AREAS:
                db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier("nm_" + area), sql.Literal(self.credentials[area])))
            for existing in ("postgres", "template1"):
                db.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(sql.Identifier(existing)))

    def create(self, name):
        with self.admin() as db:
            db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            db.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(name)))
        with self.admin(name) as db:
            db.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")

    def admit(self):
        name = self.database
        with self.admin(name) as db, db.transaction():
            for area in AREAS:
                db.execute(sql.SQL("SET LOCAL search_path TO pg_catalog, {}").format(sql.Identifier(area)))
                if not restricted(db, area) or db.execute("SELECT manifest FROM about").fetchall() != [(manifest(db, area),)]:
                    raise Failure("store.version_unknown")
            for area in AREAS:
                db.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(name), sql.Identifier("nm_" + area)))

    def target(self, area):
        return Target(self.port, self.database, area, self.credentials[area])

    def open(self, area, key):
        return Postgres(self.target(area), SCHEMAS[area], key)


def _grant_runner_access(folder: Path):
    """Allow the same hosted runner user to initialise its own disposable cluster."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    sid = os.environ.get("NM_TEST_RUNNER_SID", "")
    if not re.fullmatch(r"S-1-5-21-(?:\d+-){3}\d+", sid):
        raise RuntimeError("Missing authenticated Windows runner user SID")
    icacls = Path(os.environ["SystemRoot"]) / "System32" / "icacls.exe"
    subprocess.run([icacls, folder.resolve(strict=True), "/grant", f"*{sid}:(OI)(CI)M"],
                   check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


@contextmanager
def temporary_cluster():
    with tempfile.TemporaryDirectory(prefix="nm-pg-") as tmp:
        _grant_runner_access(Path(tmp))
        cluster = Cluster(Path(tmp) / "data")
        cluster.start()
        try:
            cluster.provision()
            yield cluster
        finally:
            cluster.stop()


def _ddl(shape):
    # Translate the pinned source schema, not caller-supplied SQL.
    tables = re.sub(r"CREATE TRIGGER .*?END;", "", shape.tables, flags=re.DOTALL)
    tables = tables.replace(" STRICT;", ";").replace(" BLOB", " BYTEA").replace(" INTEGER", " BIGINT")
    tables = tables.replace("BIGINT PRIMARY KEY AUTOINCREMENT", "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY")
    return "CREATE TABLE about (holds text PRIMARY KEY, version bigint, shape text, key_check bytea);" + tables


def import_synthetic(cluster, folder):
    """One closed SQLite cutoff. No untrusted names or versions. Validate every table before use."""
    cluster.create(cluster.database)
    with cluster.admin(cluster.database) as db, db.transaction():
        for area, shape in SCHEMAS.items():
            schema, login = sql.Identifier(area), sql.Identifier("nm_" + area)
            db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
            db.execute(sql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(schema))
            db.execute(_ddl(shape))
            source = (folder / (area + ".db")).as_uri() + "?mode=ro"
            with closing(sqlite3.connect(source, uri=True)) as old:
                assert old.execute("SELECT holds,version,shape FROM about").fetchall() == [(area, shape.version, shape.fingerprint)]
                for table in ["about", *re.findall(r"CREATE TABLE (\w+)", shape.tables)]:
                    rows = old.execute(f'SELECT * FROM "{table}" ORDER BY rowid').fetchall()
                    if rows:
                        insert = sql.SQL("INSERT INTO {} VALUES ({})").format(
                            sql.Identifier(table), sql.SQL(",").join([sql.Placeholder()] * len(rows[0])))
                        with db.cursor() as cursor:
                            cursor.executemany(insert, rows)
                    actual = db.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(table))).fetchall()
                    assert sorted(map(repr, actual)) == sorted(map(repr, rows)), table
            if area == "records":
                for table in ("event", "outgoing"):
                    db.execute(f"ALTER TABLE {table} ADD COLUMN rowid bigint GENERATED ALWAYS AS IDENTITY")
            if area == "accounts":
                db.execute("SELECT setval(pg_get_serial_sequence('access_attempt','id'), "
                           "coalesce(max(id),0)+1, false) FROM access_attempt")
            if area == "matters":
                db.execute("""
                    ALTER TABLE matter ADD COLUMN rowid bigint GENERATED ALWAYS AS IDENTITY,
                        ADD COLUMN message_no bigint NOT NULL DEFAULT 0, ADD COLUMN dispute_no bigint NOT NULL DEFAULT 0,
                        ADD COLUMN act_no bigint NOT NULL DEFAULT 0, ADD COLUMN case_no bigint NOT NULL DEFAULT 0;
                    UPDATE matter m SET message_no=coalesce((SELECT max(number) FROM entry WHERE matter=m.id),0),
                        dispute_no=coalesce((SELECT max(number) FROM dispute WHERE matter=m.id),0),
                        act_no=coalesce((SELECT max(number) FROM passage WHERE matter=m.id AND kind='P'),0),
                        case_no=coalesce((SELECT max(number) FROM passage WHERE matter=m.id AND kind='J'),0);
                    CREATE SEQUENCE queue_position;
                    SELECT setval('queue_position', coalesce(max(in_line),0)+1, false) FROM turn;
                    CREATE FUNCTION immutable_entry() RETURNS trigger LANGUAGE plpgsql AS $$
                      BEGIN
                        IF TG_OP='DELETE' AND EXISTS (SELECT 1 FROM matters.matter WHERE id=OLD.matter AND state='deleted')
                          THEN RETURN OLD; END IF;
                        RAISE EXCEPTION 'immutable entry';
                      END $$;
                    CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON entry FOR EACH ROW EXECUTE FUNCTION immutable_entry()
                """)
            db.execute("ALTER TABLE about ADD COLUMN manifest text NOT NULL DEFAULT ''")
            db.execute("UPDATE about SET manifest=%s", (manifest(db, area),))
            db.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(schema, login))
            db.execute(sql.SQL("GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA {} TO {}").format(schema, login))
            db.execute(sql.SQL("REVOKE INSERT,UPDATE,DELETE ON about FROM {}").format(login))
            db.execute(sql.SQL("GRANT USAGE ON ALL SEQUENCES IN SCHEMA {} TO {}").format(schema, login))

        _inventory(db)
    cluster.admit()


def _inventory(db):
    """Check relational links and every stored value without printing any row."""
    if db.execute("""
        SELECT 1 FROM matters.matter m LEFT JOIN accounts.account a ON m.account=a.id WHERE a.id IS NULL
        UNION ALL
        SELECT 1 FROM matters.turn t JOIN matters.matter m ON t.matter=m.id WHERE t.account<>m.account
        UNION ALL
        SELECT 1 FROM matters.entry e LEFT JOIN matters.turn t ON t.id=e.turn AND t.matter=e.matter WHERE t.id IS NULL
        UNION ALL
        SELECT 1 FROM matters.entry GROUP BY matter HAVING min(number)<>1 OR count(*)<>max(number)
        UNION ALL
        SELECT 1 FROM matters.turn t LEFT JOIN matters.entry e ON t.matter=e.matter AND t.entry=e.number WHERE e.id IS NULL
    """).fetchone():
        raise Failure("store.backup_failed")
    inventory = {}
    tables = db.execute("SELECT schemaname, tablename FROM pg_tables WHERE schemaname IN ('accounts','matters','records')")
    for area, table in tables.fetchall():
        rows = db.execute(sql.SQL("SELECT * FROM {}.{}").format(sql.Identifier(area), sql.Identifier(table))).fetchall()
        inventory[f"{area}.{table}"] = [len(rows), hashlib.sha256(repr(sorted(map(repr, rows))).encode()).hexdigest()]
    return inventory


def _matched_files(links, files, deleted):
    kept = {}
    for matter, name, digest in links:
        if matter in deleted:
            continue
        if name not in files or hashlib.sha256(bytes.fromhex(files[name])).hexdigest() != digest:
            raise Failure("store.backup_failed")
        kept[name] = files[name]
    return kept


def publish(cluster, package, key, files, deletions, *, interrupt=False):
    """Synthetic DR-038 drill, with a test-only table for the later file owner."""
    with tempfile.TemporaryDirectory(dir=package.parent) as work:
        dump = Path(work) / "cutoff"
        with cluster.admin(cluster.database) as db, db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            snapshot = db.execute("SELECT pg_export_snapshot()").fetchone()[0]
            cluster.run("pg_dump", "--snapshot", snapshot, "-Fc", "--no-owner", "-f", dump, cluster.database, admin=True)
            inventory = _inventory(db)
            links = db.execute("SELECT * FROM public.test_file").fetchall()
        copied = {p.name: p.read_bytes().hex() for p in files.iterdir()}
        deleted = deletions()
        kept = _matched_files(links, copied, deleted)
        body = dict(dump=dump.read_bytes().hex(), files=kept, inventory=inventory, deleted=deleted)
        staged = Path(work) / "sealed"
        with staged.open("xb") as handle:
            handle.write(key.lock(json.dumps(body), "synthetic-checkpoint"))
            handle.flush()
            os.fsync(handle.fileno())
        if interrupt:
            raise InterruptedError
        staged.replace(package)


def restore(cluster, package, key):
    """Restore to another closed target. Only return it after inventory, links and restrictions match."""
    body = json.loads(key.unlock(package.read_bytes(), "synthetic-checkpoint"))
    fresh = copy.copy(cluster)
    fresh.database = "nm_test_" + secrets.token_hex(6)
    fresh.create(fresh.database)
    with tempfile.TemporaryDirectory(dir=package.parent) as work:
        dump = Path(work) / "cutoff"
        dump.write_bytes(bytes.fromhex(body["dump"]))
        fresh.run("pg_restore", "--exit-on-error", "--no-owner", "-d", fresh.database, dump, admin=True)
    with fresh.admin(fresh.database) as db, db.transaction():
        if _inventory(db) != body["inventory"]:
            raise Failure("store.backup_failed")
        links = db.execute("SELECT * FROM public.test_file").fetchall()
        kept = _matched_files(links, body["files"], body["deleted"])
        for matter in body["deleted"]:
            db.execute("UPDATE matters.matter SET state='deleted', title=NULL WHERE id=%s", (matter,))
        for name, encoded in kept.items():
            if not re.fullmatch("[a-z0-9]+", name):
                raise Failure("store.backup_failed")
            (package.parent / (fresh.database + "-" + name)).write_bytes(bytes.fromhex(encoded))
    fresh.admit()
    return fresh, body["inventory"]


class TestStore(Postgres):
    """Real transactions, with the same deliberate failure control as the SQLite stand-in."""
    def __init__(self, target, shape, key):
        self.next_failures = []
        super().__init__(target, shape, key)

    @contextmanager
    def _transaction(self, mode, remaining):
        if self.next_failures:
            raise Failure(self.next_failures.pop(0))
        with super()._transaction(mode, remaining) as txn:
            yield txn

    def writing(self):
        # Two access tests use a raw one-off write to arrange a prohibited starting state.
        return self._transaction("SERIALIZABLE", 5)


class TestStores:
    """One fresh owner area per fixture. Reuse the cluster and empty tables between tests."""
    def __init__(self, cluster, empty):
        self.cluster, self.empty = cluster, empty
        self.available = []
        self.active = []

    def new(self, area, key):
        if self.available:
            one = self.available.pop()
        else:
            one = copy.copy(self.cluster)
            one.database = "nm_test_" + secrets.token_hex(6)
            import_synthetic(one, self.empty)
        with one.admin(one.database) as db, db.transaction():
            tables = re.findall(r"CREATE TABLE (\w+)", SCHEMAS[area].tables)
            db.execute(sql.SQL("TRUNCATE {} RESTART IDENTITY").format(
                sql.SQL(",").join(sql.Identifier(area, table) for table in tables)))
            if area == "matters":
                db.execute("ALTER SEQUENCE matters.queue_position RESTART WITH 1")
            if key is not None:
                db.execute(sql.SQL("UPDATE {}.about SET key_check=%s").format(sql.Identifier(area)),
                           (key.lock("the key fits", f"{area}/about/key_check"),))
        opened = TestStore(one.target(area), SCHEMAS[area], key)
        self.active.append((one, opened))
        return opened

    def release(self):
        for one, opened in self.active:
            opened.close()
            self.available.append(one)
        self.active.clear()
