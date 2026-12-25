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
import time
from contextlib import closing, contextmanager
from datetime import timedelta
from pathlib import Path

import psycopg
from psycopg import sql

from nm.front_door import accounts
from nm.matter_store import shape as matters
from nm.records import shape as records
from nm.shared import clock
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
            _validate_shapes(db)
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
                        ADD COLUMN act_no bigint NOT NULL DEFAULT 0, ADD COLUMN case_no bigint NOT NULL DEFAULT 0,
                        ADD COLUMN calculation_no bigint NOT NULL DEFAULT 0, ADD COLUMN supplied_no bigint NOT NULL DEFAULT 0;
                    UPDATE matter m SET message_no=coalesce((SELECT max(number) FROM entry WHERE matter=m.id),0),
                        dispute_no=coalesce((SELECT max(number) FROM dispute WHERE matter=m.id),0),
                        act_no=coalesce((SELECT max(number) FROM passage WHERE matter=m.id AND kind='P'),0),
                        case_no=coalesce((SELECT max(number) FROM passage WHERE matter=m.id AND kind='J'),0),
                        calculation_no=coalesce((SELECT max(number) FROM passage WHERE matter=m.id AND kind='C'),0),
                        supplied_no=coalesce((SELECT max(number) FROM passage WHERE matter=m.id AND kind='S'),0);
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


_EPHEMERAL = (("accounts", "restricted_session"), ("accounts", "opened_by"), ("accounts", "security_challenge"),
              ("accounts", "sign_in_check"), ("accounts", "deletion_selection"),
              ("accounts", "session"), ("accounts", "device"), ("accounts", "email_code"),
              ("matters", "browser_view"))


def _inventory(db, *, omit_ephemeral=False):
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
        SELECT 1 FROM matters.turn t LEFT JOIN matters.entry e ON t.matter=e.matter AND t.entry=e.number
         WHERE e.id IS NULL OR e.turn<>t.id OR e.whose<>'message' OR t.entry<>(
             SELECT min(number) FROM matters.entry WHERE matter=t.matter AND turn=t.id AND whose='message')
        UNION ALL
        SELECT 1 FROM matters.entry e LEFT JOIN matters.inbox i ON i.matter=e.matter AND i.entry=e.number
         WHERE e.whose='message' AND (i.entry IS NULL OR i.turn<>e.turn)
        UNION ALL
        SELECT 1 FROM matters.inbox i JOIN matters.entry e ON e.matter=i.matter AND e.number=i.entry
         WHERE e.whose<>'message' OR i.turn<>e.turn
        UNION ALL
        SELECT 1 FROM matters.step s JOIN matters.turn t ON s.turn=t.id WHERE s.matter<>t.matter
        UNION ALL
        SELECT 1 FROM matters.progress p JOIN matters.turn t ON p.turn=t.id WHERE p.matter<>t.matter
        UNION ALL
        SELECT 1 FROM matters.shown s JOIN matters.turn t ON s.turn=t.id WHERE s.matter<>t.matter
        UNION ALL
        SELECT 1 FROM matters.review_assessment r JOIN matters.turn t ON r.turn=t.id WHERE r.matter<>t.matter
        UNION ALL
        SELECT 1 FROM matters.reply r JOIN matters.entry e ON (r.matter,r.number)=(e.matter,e.number)
         WHERE (e.whose='question')<>(r.form='question') OR e.whose NOT IN ('reply','question')
        UNION ALL
        SELECT 1 FROM matters.entry a LEFT JOIN matters.entry q ON q.matter=a.matter AND q.number=a.answers
         WHERE a.answers IS NOT NULL AND (a.whose<>'message' OR q.whose IS DISTINCT FROM 'question' OR q.number>=a.number)
        UNION ALL
        SELECT 1 FROM matters.entry WHERE answers IS NOT NULL GROUP BY matter,answers HAVING count(*)>1
        UNION ALL
        SELECT 1 FROM matters.checked_answer c
          LEFT JOIN matters.entry q ON (q.matter,q.number)=(c.matter,c.question)
          LEFT JOIN matters.entry a ON (a.matter,a.number)=(c.matter,c.answer)
          LEFT JOIN matters.entry e ON (e.matter,e.number)=(c.matter,c.reply)
          LEFT JOIN matters.reply r ON (r.matter,r.number)=(c.matter,c.reply)
         WHERE q.whose IS DISTINCT FROM 'question' OR a.whose IS DISTINCT FROM 'message'
            OR e.id IS NULL OR e.whose NOT IN ('reply','question') OR r.projection IS NULL
            OR c.question>=c.answer OR c.answer>=c.reply
            OR EXISTS (SELECT 1 FROM matters.entry linked WHERE linked.matter=c.matter AND linked.answers=c.question)
            OR NOT EXISTS (SELECT 1 FROM matters.review_assessment proof
                            WHERE proof.matter=c.matter AND proof.turn=e.turn AND proof.revision>=c.answer AND proof.revision<c.reply)
               AND NOT EXISTS (SELECT 1 FROM matters.later_reading l WHERE l.matter=c.matter AND l.entry=c.reply AND l.receipt IS NULL)
        UNION ALL
        SELECT 1 FROM matters.dispute d
          LEFT JOIN matters.reply r ON (r.matter,r.number)=(d.matter,d.reply)
          LEFT JOIN matters.entry e ON (e.matter,e.number)=(d.matter,d.reply)
         WHERE d.version<1 OR (d.priority IS NOT NULL AND (
               d.version<2 OR d.state='proposed' OR d.standing IS NULL OR r.projection IS NULL OR e.id IS NULL
               OR e.whose NOT IN ('reply','question')
               OR NOT EXISTS (SELECT 1 FROM matters.review_assessment proof
                               WHERE proof.matter=d.matter AND proof.turn=e.turn AND proof.revision<d.reply)))
        UNION ALL
        SELECT 1 FROM matters.dispute d JOIN matters.matter m ON m.id=d.matter WHERE m.state<>'deleted'
         GROUP BY d.matter,d.number HAVING min(d.version)<>1 OR max(d.version)<>count(*)
        UNION ALL
        SELECT 1 FROM matters.passage p LEFT JOIN matters.review_assessment r ON p.qualified_review=r.receipt AND p.matter=r.matter
          LEFT JOIN matters.entry e ON e.matter=r.matter AND e.turn=r.turn AND e.whose IN ('reply','question')
         WHERE p.qualified_review IS NOT NULL AND (p.kind<>'S' OR r.receipt IS NULL OR e.id IS NULL)
        UNION ALL
        SELECT 1 FROM matters.recovery_revision x LEFT JOIN matters.entry e ON e.matter=x.matter AND e.number=x.revision
         WHERE (x.state='missing')<>(x.resupplied_at IS NULL)
            OR (x.state='resupplied' AND (e.id IS DISTINCT FROM x.entry_id OR e.at IS DISTINCT FROM x.accepted_at
                OR e.whose IS DISTINCT FROM 'message' OR ('M'||e.answers::text) IS DISTINCT FROM x.answers))
        UNION ALL
        SELECT 1 FROM matters.paper_intake p LEFT JOIN matters.matter m ON p.matter=m.id
          LEFT JOIN accounts.account a ON a.id=p.account
         WHERE a.id IS NULL OR p.ordinal<1 OR p.state NOT IN ('started','received','cleared','submitted','cancelled','infected')
            OR (p.matter<>'new' AND (m.id IS NULL OR m.account<>p.account))
            OR (p.state='submitted' AND (p.matter='new' OR p.packet IS NULL OR p.order_no IS NULL OR p.order_no<1))
            OR (p.state<>'submitted' AND p.order_no IS NOT NULL)
            OR (p.state IN ('started','received','cleared') AND p.packet IS NULL)
            OR (p.state IN ('cancelled','infected') AND p.packet IS NOT NULL)
        UNION ALL
        SELECT 1 FROM matters.paper_intake WHERE state='submitted' GROUP BY matter HAVING min(order_no)<>1 OR max(order_no)<>count(*)
        UNION ALL
        SELECT 1 FROM matters.paper_intake GROUP BY bundle
         HAVING min(ordinal)<>1 OR max(ordinal)<>count(*) OR count(DISTINCT account)<>1
             OR count(DISTINCT matter)<>1 OR count(DISTINCT binding)<>1
        UNION ALL
        SELECT 1 FROM matters.browser_view v LEFT JOIN matters.matter m ON v.matter=m.id
          LEFT JOIN accounts.account a ON a.id=v.account
         WHERE a.id IS NULL OR v.generation<1 OR (v.matter<>'new' AND (m.id IS NULL OR m.account<>v.account))
        UNION ALL
        SELECT 1 FROM matters.turn WHERE state<>'done' GROUP BY in_line HAVING count(*)>1 OR in_line<1
        UNION ALL
        SELECT 1 FROM matters.matter m WHERE m.state<>'deleted' AND (
            m.message_no<>coalesce((SELECT max(number) FROM matters.entry WHERE matter=m.id),0)
            OR m.dispute_no<>coalesce((SELECT max(number) FROM matters.dispute WHERE matter=m.id),0)
            OR m.act_no<>coalesce((SELECT max(number) FROM matters.passage WHERE matter=m.id AND kind='P'),0)
            OR m.case_no<>coalesce((SELECT max(number) FROM matters.passage WHERE matter=m.id AND kind='J'),0)
            OR m.calculation_no<>coalesce((SELECT max(number) FROM matters.passage WHERE matter=m.id AND kind='C'),0)
            OR m.supplied_no<>coalesce((SELECT max(number) FROM matters.passage WHERE matter=m.id AND kind='S'),0))
        UNION ALL
        SELECT 1 FROM matters.queue_position
         WHERE last_value + CASE WHEN is_called THEN 1 ELSE 0 END
                <= (SELECT coalesce(max(in_line),0) FROM matters.turn)
        UNION ALL
        SELECT 1 FROM records.evaluation_attempt a JOIN records.evaluation_setting s
          ON (a.trial,a.role,a.revision)=(s.trial,s.role,s.revision)
          JOIN records.outgoing o ON o.number=a.id
         WHERE a.digest<>s.digest OR s.state<>'approved' OR a.turn<>o.belongs_to OR a.step<>o.step OR a.at<>o.at
        UNION ALL
        SELECT 1 FROM records.evaluation_attempt a JOIN records.evaluation_attempt p ON a.previous=p.id
          LEFT JOIN records.evaluation_retry r ON r.previous=p.id AND r.revision=a.revision
         WHERE (a.trial,a.role,a.account,a.matter,a.turn,a.step,a.digest,a.input_fingerprint) <>
               (p.trial,p.role,p.account,p.matter,p.turn,p.step,p.digest,p.input_fingerprint)
            OR r.previous IS NULL OR a.at<p.at OR a.at<r.at
    """).fetchone():
        raise Failure("store.backup_failed")
    inventory = {}
    tables = db.execute("SELECT schemaname, tablename FROM pg_tables WHERE schemaname IN ('accounts','matters','records')")
    for area, table in tables.fetchall():
        rows = [] if omit_ephemeral and (area, table) in _EPHEMERAL else db.execute(
            sql.SQL("SELECT * FROM {}.{}").format(sql.Identifier(area), sql.Identifier(table))).fetchall()
        inventory[f"{area}.{table}"] = [len(rows), hashlib.sha256(repr(sorted(map(repr, rows))).encode()).hexdigest()]
    return inventory


def _validate_shapes(db):
    for area, shape in SCHEMAS.items():
        db.execute(sql.SQL("SET LOCAL search_path TO pg_catalog, {}").format(sql.Identifier(area)))
        actual = db.execute("SELECT holds,version,shape,manifest FROM about").fetchall()
        if not restricted(db, area) or actual != [(area, shape.version, shape.fingerprint, manifest(db, area))]:
            raise Failure("store.version_unknown")


def _matched_files(links, files, deleted):
    kept = {}
    for matter, name, digest in links:
        if matter in deleted:
            continue
        if name not in files or hashlib.sha256(bytes.fromhex(files[name])).hexdigest() != digest:
            raise Failure("store.backup_failed")
        kept[name] = files[name]
    return kept


def _validate_papers(db, store_key):
    """Synthetic custody proof for already submitted packets, without exposing contents."""
    rows = db.execute("""SELECT id,account,matter,packet,order_no FROM matters.paper_intake
                         WHERE state='submitted'""").fetchall()
    if rows and store_key is None:
        raise Failure("store.backup_failed")
    for paper, account, matter, packet, order in rows:
        try:
            contents = json.loads(store_key.unlock(packet, f"{account}/{matter}/{paper}/evidence"))
            pages = contents["pages"]
            if not isinstance(pages, list) or not pages or any(
                    page["anchor"] != f"D{order}.{index}" for index, page in enumerate(pages, 1)):
                raise ValueError
        except (Failure, ValueError, TypeError, KeyError):
            raise Failure("store.backup_failed") from None


def publish(cluster, package, key, files, deletions, *, interrupt=False, store_key=None):
    """Synthetic DR-038 drill, with a test-only table for the later file owner."""
    with tempfile.TemporaryDirectory(dir=package.parent) as work:
        dump = Path(work) / "cutoff"
        with cluster.admin(cluster.database) as db, db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            snapshot = db.execute("SELECT pg_export_snapshot()").fetchone()[0]
            cutoff = clock.written(clock.now())
            _validate_shapes(db)
            inventory = _inventory(db, omit_ephemeral=True)
            _validate_papers(db, store_key)
            # A disaster checkpoint contains no reusable authentication state.
            exclusions = [f"--exclude-table-data={area}.{table}" for area, table in _EPHEMERAL]
            cluster.run("pg_dump", "--snapshot", snapshot, "-Fc", "--no-owner", *exclusions, "-f", dump, cluster.database, admin=True)
            links = db.execute("SELECT * FROM public.test_file").fetchall()
        copied = {p.name: p.read_bytes().hex() for p in files.iterdir()}
        deleted = deletions()
        kept = _matched_files(links, copied, deleted)
        body = dict(dump=dump.read_bytes().hex(), files=kept, inventory=inventory, deleted=deleted, cutoff=cutoff)
        staged = Path(work) / "sealed"
        with staged.open("xb") as handle:
            handle.write(key.lock(json.dumps(body), "synthetic-checkpoint"))
            handle.flush()
            os.fsync(handle.fileno())
        if interrupt:
            raise InterruptedError
        staged.replace(package)


def restore(cluster, package, key, *, store_key=None, positions=None):
    """Restore to another closed target. Only return it after inventory, links and restrictions match."""
    body = json.loads(key.unlock(package.read_bytes(), "synthetic-checkpoint"))
    try:
        cutoff = clock.read(body["cutoff"])
        if not cutoff <= clock.now() < cutoff + timedelta(days=30):
            raise Failure("store.backup_failed")
    except (KeyError, TypeError, ValueError, OverflowError):
        raise Failure("store.backup_failed") from None
    fresh = copy.copy(cluster)
    fresh.database = "nm_test_" + secrets.token_hex(6)
    fresh.create(fresh.database)
    with tempfile.TemporaryDirectory(dir=package.parent) as work:
        dump = Path(work) / "cutoff"
        dump.write_bytes(bytes.fromhex(body["dump"]))
        fresh.run("pg_restore", "--exit-on-error", "--no-owner", "-d", fresh.database, dump, admin=True)
    with fresh.admin(fresh.database) as db, db.transaction():
        _validate_shapes(db)
        if _inventory(db) != body["inventory"]:
            raise Failure("store.backup_failed")
        _validate_papers(db, store_key)
        links = db.execute("SELECT * FROM public.test_file").fetchall()
        kept = _matched_files(links, body["files"], body["deleted"])
        for matter in body["deleted"]:
            db.execute("UPDATE matters.matter SET state='deleted', title=NULL WHERE id=%s", (matter,))
        # Authority from a lost host cannot be inferred from a consistent copy.
        # Keep durable work and its receipts, but require a fresh session and an
        # explicit decision on work whose continuity has not been established.
        for area, table in _EPHEMERAL:
            db.execute(sql.SQL("DELETE FROM {}.{}").format(sql.Identifier(area), sql.Identifier(table)))
        if positions is None:
            db.execute("""UPDATE matters.turn SET state='stopped', code=NULL, worker=NULL,
                          held_until=NULL, hold=hold+1 WHERE state IN ('waiting','running')""")
        db.execute("DELETE FROM matters.paper_intake WHERE state <> 'submitted'")
        db.execute("""INSERT INTO records.evaluation_setting(trial,role,revision,digest,manifest,state,proof,at)
                      SELECT s.trial,s.role,s.revision+1,s.digest,s.manifest,'withdrawn',s.proof,s.at
                      FROM records.evaluation_setting s WHERE s.state='approved' AND s.revision=(
                        SELECT max(revision) FROM records.evaluation_setting WHERE trial=s.trial AND role=s.role)""")
        for name, encoded in kept.items():
            if not re.fullmatch("[a-z0-9]+", name):
                raise Failure("store.backup_failed")
            (package.parent / (fresh.database + "-" + name)).write_bytes(bytes.fromhex(encoded))
    fresh.admit()
    if positions is not None:
        # A physically restored candidate is still unserved. Reconcile once,
        # before either process can authenticate or claim the target.
        from nm import records as record_api
        from nm.matter_store.store import MatterStore
        from nm.records.book import Book
        with closing(Book.on_target("worker", fresh.target("records"), package.parent, positions=positions, restored=True)) as restored_book:
            prior = record_api._book
            record_api._book = restored_book
            try:
                with closing(MatterStore.on_target(fresh.target("matters"), store_key, positions=positions, restored=True)), \
                        closing(accounts.Accounts.on_target(fresh.target("accounts"), store_key, positions=positions)):
                    pass
            finally:
                record_api._book = prior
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
        active, self.active = self.active, []
        for one, opened in active:
            opened.close()
        dirty = []
        for one, opened in active:
            try:
                _nothing_left(one, opened._target.area)
            except AssertionError as left:
                dirty.append(str(left))  # that database is not used again
                continue
            self.available.append(one)
        assert not dirty, dirty


def _nothing_left(one, area):
    """D5-R1, FX-28: before a test database is used again, the closed store has left no session and no write turn on it."""
    until = time.monotonic() + 3
    while True:
        with one.admin(one.database) as db:
            sessions = db.execute("SELECT count(*) FROM pg_stat_activity WHERE datname=%s AND usename=%s",
                                  (one.database, "nm_" + area)).fetchone()[0]
            locks = db.execute("SELECT count(*) FROM pg_locks WHERE locktype='advisory'"
                               " AND database=(SELECT oid FROM pg_database WHERE datname=%s)", (one.database,)).fetchone()[0]
        if (sessions, locks) == (0, 0) or time.monotonic() > until:
            break
        time.sleep(0.05)
    assert (sessions, locks) == (0, 0), f"a closed {area} store left {sessions} sessions and {locks} advisory locks behind"
