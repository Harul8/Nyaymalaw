"""Plan AN.48, D176 (piece 48f13; the owner's decisions of 11 Nov 2026): the hosted main server runs only while NM is used.

It switches itself off after 30 quiet minutes - no advocate's action, no step waiting or at work - after its backup; the graphics
machine after 15 minutes with no scoring. A person pressing Start at the doorman wakes it; a crawler cannot. Proved here offline:
the server's own watch (with a stand-in clock and health), NM's mark of an advocate's action and of its own answers (through the
served app), the wake function (AWS's own client with stubbed answers) and the doorman (run by node with a stand-in origin).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.test_core_served import served  # noqa: F401 - the served fixture

ROOT = Path(__file__).resolve().parents[1]
MINUTE = 60.0


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "operations" / "aws" / f"{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


# --- the machine's own watch ---------------------------------------------------------------------------------------------------

class Machine:
    """A stand-in machine: its clock, how long it has been up, NM's health, and what it was told to run."""

    def __init__(self, tmp_path, *, up_minutes=120.0, last_action_minutes_ago=None, health=None):
        self.now = 1_000_000.0
        self.up = up_minutes * MINUTE
        self.mark = tmp_path / "last-action"
        if last_action_minutes_ago is not None:
            self.mark.write_text("", encoding="utf-8")
            os.utime(self.mark, (self.now - last_action_minutes_ago * MINUTE,) * 2)
        self.said = health
        self.ran = []
        self.backup_exit = 0

    def health(self, url):
        if isinstance(self.said, Exception):
            raise self.said
        return self.said

    def run(self, command, check=False):
        self.ran.append(command)
        return SimpleNamespace(returncode=self.backup_exit if command[0].endswith("backup.sh") else 0)


def watch(machine, *, quiet=30, health="http://127.0.0.1:8000/api/health", before="/opt/nm/aws/backup.sh"):
    idle = module("idle_stop")
    args = argparse.Namespace(quiet_minutes=quiet, last_action=str(machine.mark), health=health, before_stop=before)
    return idle.run_once(args, clock=lambda: machine.now, uptime=lambda: machine.up, health=machine.health, run=machine.run)


IDLE = {"steps": {"mode": "separate", "worker": "alive", "waiting": 0, "working": 0}}


def test_a_quiet_server_is_backed_up_then_switched_off(tmp_path):
    machine = Machine(tmp_path, last_action_minutes_ago=31, health=IDLE)
    assert watch(machine) == "stopping"
    assert machine.ran == [["/opt/nm/aws/backup.sh"], ["systemctl", "poweroff"]], "the backup first, then off"


def test_an_advocates_recent_action_keeps_it_on(tmp_path):
    machine = Machine(tmp_path, last_action_minutes_ago=29, health=IDLE)
    assert watch(machine).startswith("quiet for") and machine.ran == []


@pytest.mark.parametrize("busy", [{"waiting": 1, "working": 0}, {"waiting": 0, "working": 2}])
def test_a_step_waiting_or_at_work_keeps_it_on(tmp_path, busy):
    machine = Machine(tmp_path, last_action_minutes_ago=90, health={"steps": {"mode": "separate", **busy}})
    assert "step" in watch(machine) and machine.ran == []


@pytest.mark.parametrize("health", [OSError("refused"), ValueError("not json"), {"runtime": "ready"}])
def test_it_is_never_switched_off_while_nm_cannot_say_what_it_is_doing(tmp_path, health):
    machine = Machine(tmp_path, last_action_minutes_ago=90, health=health)
    assert "not answering" in watch(machine) and machine.ran == []


def test_a_mark_from_before_the_machine_started_does_not_count(tmp_path):
    machine = Machine(tmp_path, up_minutes=10, last_action_minutes_ago=600, health=IDLE)
    assert watch(machine).startswith("quiet for 600") and machine.ran == [], "just started: up the whole quiet time"
    fresh = tmp_path / "unmarked"
    fresh.mkdir()
    unmarked = Machine(fresh, up_minutes=40, health=IDLE)
    assert watch(unmarked) == "stopping", "nothing marked since it started 40 minutes ago"


def test_a_failed_backup_is_said_and_the_machine_still_switches_off(tmp_path, caplog):
    machine = Machine(tmp_path, last_action_minutes_ago=45, health=IDLE)
    machine.backup_exit = 1
    assert watch(machine) == "stopping" and machine.ran[-1] == ["systemctl", "poweroff"]
    assert any("backup" in record.getMessage() for record in caplog.records)


def test_the_graphics_machine_switches_off_after_fifteen_minutes_without_scoring(tmp_path):
    machine = Machine(tmp_path, last_action_minutes_ago=16)
    assert watch(machine, quiet=15, health=None, before=None) == "stopping"
    assert machine.ran == [["systemctl", "poweroff"]]
    fresh = Machine(tmp_path, last_action_minutes_ago=14)
    assert watch(fresh, quiet=15, health=None, before=None).startswith("quiet for")


# --- NM marks an advocate's action, and its own answers -------------------------------------------------------------------------

def test_an_advocates_action_is_marked_and_a_page_left_open_is_not(served, tmp_path, monkeypatch):  # noqa: F811
    mark = tmp_path / "last-action"
    monkeypatch.setenv("NM_LAST_ACTION_FILE", str(mark))
    assert served.client.get("/api/session").status_code == 200 and not mark.exists(), "a read is not an action"
    assert served.client.post("/api/session/activity").status_code == 200 and mark.exists(), "the page's own activity mark"
    os.utime(mark, (1_000, 1_000))
    assert served.client.get("/api/turn-progress").status_code in (200, 204, 404, 422)
    assert mark.stat().st_mtime == 1_000, "watching progress keeps nothing awake"
    refused = served.client.post("/api/session/activity", headers={"x-nm-csrf": "wrong"})
    assert refused.status_code >= 400 and mark.stat().st_mtime == 1_000, "a refused request is not an action"
    assert served.client.post("/api/session/activity").status_code == 200 and mark.stat().st_mtime > 1_000


def test_with_no_mark_file_set_nothing_is_marked(served, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.delenv("NM_LAST_ACTION_FILE", raising=False)
    assert served.client.post("/api/session/activity").status_code == 200
    assert not list(tmp_path.glob("last-action*"))


def test_every_answer_says_nm_gave_it(served):  # noqa: F811
    for answer in (served.client.get("/api/health"), served.client.get("/api/session"),
                   served.client.get("/api/chats/not-a-chat"), served.client.post("/api/turn", json={})):
        assert answer.headers.get("x-nm") == "1", answer.status_code


# --- the wake function ----------------------------------------------------------------------------------------------------------

INSTANCE = "i-0aaaabbbbccccdddd"
ENVIRON = {"WAKE_SECRET": "doorman-secret", "MAIN_INSTANCE_ID": INSTANCE}


def stubbed():
    import boto3
    from botocore.config import Config
    from botocore.stub import Stubber
    client = boto3.client("ec2", region_name="ap-south-1", aws_access_key_id="stand-in", aws_secret_access_key="stand-in",
                          config=Config(retries={"max_attempts": 1, "mode": "standard"}))
    return client, Stubber(client)


def described(state):
    return {"Reservations": [{"Instances": [{"InstanceId": INSTANCE, "State": {"Name": state, "Code": 80}}]}]}


def call(body, *, secret="doorman-secret", client=None):
    event = {"headers": {"Authorization": f"Bearer {secret}"}, "body": json.dumps(body), "isBase64Encoded": False}
    answer = module("wake_function").handler(event, None, client=client, environ=ENVIRON)
    return answer["statusCode"], json.loads(answer["body"])


def test_start_starts_the_sleeping_server_and_status_only_reads():
    client, stub = stubbed()
    stub.add_response("describe_instances", described("stopped"), {"InstanceIds": [INSTANCE]})
    stub.add_response("start_instances", {"StartingInstances": [{"InstanceId": INSTANCE, "CurrentState": {"Name": "pending",
                      "Code": 0}, "PreviousState": {"Name": "stopped", "Code": 80}}]}, {"InstanceIds": [INSTANCE]})
    stub.add_response("describe_instances", described("stopped"), {"InstanceIds": [INSTANCE]})
    stub.add_response("describe_instances", described("running"), {"InstanceIds": [INSTANCE]})
    with stub:
        assert call({"action": "start"}, client=client) == (200, {"state": "pending"})
        assert call({"action": "status"}, client=client) == (200, {"state": "stopped"}), "status never starts it"
        assert call({"action": "start"}, client=client) == (200, {"state": "running"}), "a running one is left alone"
    stub.assert_no_pending_responses()


def test_the_wake_function_takes_only_the_doormans_secret_and_its_two_actions():
    client, stub = stubbed()
    with stub:  # nothing reaches AWS
        assert call({"action": "start"}, secret="guessed", client=client)[0] == 401
        assert call({"action": "stop"}, client=client)[0] == 400
        assert module("wake_function").handler({"headers": {}, "body": "{}"}, None, client=client, environ=ENVIRON)["statusCode"] \
            == 401
    stub.assert_no_pending_responses()


def test_with_no_ids_given_it_finds_the_main_server_by_its_tag_and_reads_the_secret_from_the_store():
    import boto3
    from botocore.stub import Stubber
    client, stub = stubbed()
    secrets = boto3.client("secretsmanager", region_name="ap-south-1", aws_access_key_id="stand-in",
                           aws_secret_access_key="stand-in")
    kept = Stubber(secrets)
    arn = "arn:aws:secretsmanager:ap-south-1:111122223333:secret:nyaymalaw/wake-AbCdEf"
    kept.add_response("get_secret_value", {"SecretString": "from-the-store"}, {"SecretId": arn})
    tagged = {"Filters": [{"Name": "tag:nyaymalaw-role", "Values": ["main"]},
                          {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}]}
    stub.add_response("describe_instances", described("running"), tagged)
    event = {"headers": {"authorization": "Bearer from-the-store"}, "body": json.dumps({"action": "status"})}
    wake = module("wake_function")
    with stub, kept:
        answer = wake.handler(event, None, client=client, secrets=secrets, environ={"WAKE_SECRET_ARN": arn})
    assert answer["statusCode"] == 200 and json.loads(answer["body"]) == {"state": "running"}
    stub.assert_no_pending_responses()
    kept.assert_no_pending_responses()


def test_the_wake_function_fits_inline_in_the_setup_template():
    assert len((ROOT / "operations" / "aws" / "wake_function.py").read_text(encoding="utf-8")) < 4096


def test_aws_refusing_is_said_not_hidden():
    client, stub = stubbed()
    stub.add_response("describe_instances", described("stopped"), {"InstanceIds": [INSTANCE]})
    stub.add_client_error("start_instances", service_error_code="InsufficientInstanceCapacity", http_status_code=500,
                          expected_params={"InstanceIds": [INSTANCE]})
    with stub:
        status, said = call({"action": "start"}, client=client)
    assert status == 502 and said["code"] == "InsufficientInstanceCapacity"


# --- the doorman ----------------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def doorman():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run([node, str(ROOT / "tests" / "doorman_cases.mjs")], cwd=ROOT, capture_output=True, text=True,
                          timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_while_nm_is_up_every_request_goes_through_unchanged(doorman):
    assert (doorman["awake"]["status"], doorman["awake"]["body"]) == (200, "the app")
    assert doorman["nm_own_error"]["status"] == 503 and doorman["nm_own_error"]["nm"] == "1", "NM's own error is NM's"
    assert doorman["not_found_passes"]["status"] == 404
    assert all(len(doorman[case]["calls"]) == 1 for case in ("awake", "nm_own_error", "not_found_passes")), "no wake asked"


@pytest.mark.parametrize("case", ["asleep_page", "starting", "unreachable"])
def test_while_nm_sleeps_or_starts_the_page_says_so_with_start(doorman, case):
    shown = doorman[case]
    assert shown["status"] == 503 and "text/html" in shown["type"] and "Nyaymalaw is asleep" in shown["body"]
    assert not any(call["url"].startswith("https://wake.example/") for call in shown["calls"]), "a visit alone wakes nothing"


def test_a_page_script_asking_while_nm_sleeps_is_told_plainly(doorman):
    shown = doorman["asleep_api"]
    assert shown["status"] == 503 and json.loads(shown["body"])["code"] == "nm_asleep"


@pytest.mark.parametrize("case", ["crawler_start", "other_site_start", "get_start"])
def test_only_the_page_itself_can_start_the_server(doorman, case):
    assert doorman[case]["status"] in (403, 405)
    assert not any(call["url"].startswith("https://wake.example/") for call in doorman[case]["calls"])


def test_start_asks_the_wake_function_with_the_shared_secret(doorman):
    started = doorman["page_start"]
    assert started["status"] == 200 and json.loads(started["body"]) == {"state": "pending"}
    asked, = [call for call in started["calls"] if call["url"].startswith("https://wake.example/")]
    assert asked["headers"]["authorization"] == "Bearer doorman-secret" and json.loads(asked["body"]) == {"action": "start"}
    failed = doorman["wake_fails"]
    assert failed["status"] == 502 and json.loads(failed["body"]) == {"state": "unknown"}


def test_the_page_opens_nm_once_nm_itself_answers(doorman):
    assert json.loads(doorman["status_ready"]["body"]) == {"ready": True}
    assert json.loads(doorman["status_starting"]["body"]) == {"ready": False, "state": "pending"}
    assert doorman["page_title"] == "Nyaymalaw is asleep"
