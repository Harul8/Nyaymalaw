"""The doorman's hand on NM's main server (plan AN.48, D176, piece 48f13).

An AWS Lambda function behind its own address. The doorman at nyaymalaw.in calls it with the secret both share, to start the main
server when a person presses Start, or to ask how it stands. Its role may read and start that one server (tagged nyaymalaw-role:
main), never stop it: the server stops itself when quiet. No AWS key is kept: it acts by its own role, and reads the shared secret
from AWS's secret store (WAKE_SECRET_ARN). It sees the server's state, nothing of any matter.
    {"action": "start"} -> {"state": "pending"};  {"action": "status"} -> {"state": "running"}
"""
import base64
import hmac
import json
import os

ACTIONS = ("start", "status")
_KEPT = {}


def _answer(status, body):
    return {"statusCode": status, "headers": {"content-type": "application/json", "cache-control": "no-store"},
            "body": json.dumps(body)}


def _secret(environ, secrets):
    if environ.get("WAKE_SECRET"):
        return environ["WAKE_SECRET"]
    arn = environ.get("WAKE_SECRET_ARN", "")
    if arn and arn not in _KEPT:
        if secrets is None:
            import boto3
            secrets = boto3.client("secretsmanager")
        _KEPT[arn] = secrets.get_secret_value(SecretId=arn)["SecretString"]
    return _KEPT.get(arn, "")


def _main(client, environ):
    if environ.get("MAIN_INSTANCE_ID"):
        found = client.describe_instances(InstanceIds=[environ["MAIN_INSTANCE_ID"]])
    else:
        found = client.describe_instances(Filters=[{"Name": "tag:nyaymalaw-role", "Values": ["main"]}, {
            "Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])
    machine = found["Reservations"][0]["Instances"][0]
    return machine["InstanceId"], machine["State"]["Name"]


def handler(event, context, *, client=None, secrets=None, environ=None):
    environ = os.environ if environ is None else environ
    secret = _secret(environ, secrets)
    headers = {str(name).lower(): value for name, value in (event.get("headers") or {}).items()}
    given = str(headers.get("authorization", ""))
    if not secret or not hmac.compare_digest(given.encode("utf-8"), f"Bearer {secret}".encode("utf-8")):
        return _answer(401, {"error": "not permitted"})
    body = event.get("body") or "{}"
    try:
        if event.get("isBase64Encoded"):
            body = base64.b64decode(body).decode("utf-8")
        action = json.loads(body).get("action")
    except (ValueError, AttributeError):
        return _answer(400, {"error": "unreadable"})
    if action not in ACTIONS:
        return _answer(400, {"error": "unknown action"})
    if client is None:
        import boto3
        client = boto3.client("ec2")
    from botocore.exceptions import BotoCoreError, ClientError
    try:
        instance, state = _main(client, environ)
        if action == "start" and state == "stopped":
            client.start_instances(InstanceIds=[instance])
            state = "pending"
    except ClientError as exc:
        return _answer(502, {"error": "aws refused", "code": exc.response.get("Error", {}).get("Code", "")})
    except (BotoCoreError, KeyError, IndexError, TypeError):
        return _answer(502, {"error": "aws not reachable"})
    return _answer(200, {"state": state})
