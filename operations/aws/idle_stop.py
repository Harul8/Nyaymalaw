"""A machine of NM's hosted installation switches itself off when quiet (plan AN.48, D176, pieces 48f13 and 48f10; the owner's
decisions of 11 Nov 2026).

Run every minute by the machine's own timer. On the main server: off after 30 minutes with no advocate's action (the file NM marks:
NM_LAST_ACTION_FILE, nm/app/api.py) and no step waiting or at work (NM's own health) - after the backup the owner asked for at
each switch-off. On the graphics machine: off after 15 minutes with no scoring (the file the reranker service marks). Each machine
is launched to stop, not to end, when it shuts down, so its disk and all on it stay; a visit (the doorman) or a message (NM) starts
it again.

Never stopped while it cannot tell: NM's health not answering, a step waiting or at work. A mark older than the machine's own start
belongs to an earlier run and does not count: a machine just started stays up the whole quiet time.

    python3 idle_stop.py --quiet-minutes 30 --last-action /var/lib/nm/last-action \\
        --health http://127.0.0.1:8000/api/health --before-stop /opt/nm/aws/backup.sh
    python3 idle_stop.py --quiet-minutes 15 --last-action /var/lib/nm/last-use

Standard library only. Logs one line a run, no content.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import time
import urllib.request

log = logging.getLogger("nm.idle")


def machine_uptime() -> float:
    with open("/proc/uptime", encoding="ascii") as uptime:
        return float(uptime.read().split()[0])


def health_of(url: str):
    with urllib.request.urlopen(url, timeout=5) as answer:  # noqa: S310 - the machine's own address, set by its setup
        return json.loads(answer.read().decode("utf-8"))


def quiet_seconds(last_action: str, now: float, uptime: float) -> float:
    """Seconds since the last action, or since the machine started where nothing was marked since then."""
    started = now - uptime
    try:
        marked = os.stat(last_action).st_mtime
    except FileNotFoundError:
        marked = started
    return now - max(marked, started)


def steps_busy(said) -> bool | None:
    """Whether a step waits or is at work, from NM's health; None where that cannot be read (then nothing is stopped)."""
    try:
        steps = said["steps"]
        return int(steps.get("waiting", 0)) + int(steps.get("working", 0)) > 0
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def run_once(args, *, clock=time.time, uptime=machine_uptime, health=health_of, run=subprocess.run) -> str:
    """One look: 'stopping', or why not. Stops the machine where it is quiet."""
    quiet = quiet_seconds(args.last_action, clock(), uptime())
    if quiet < args.quiet_minutes * 60:
        return f"quiet for {quiet:.0f} s of {args.quiet_minutes * 60} s"
    if args.health:
        try:
            busy = steps_busy(health(args.health))
        except (OSError, ValueError):
            busy = None
        if busy is None:
            return "NM's health is not answering; not stopping"
        if busy:
            return "a step is waiting or at work; not stopping"
    if args.before_stop:
        done = run([args.before_stop], check=False)
        if done.returncode != 0:
            # The machine still stops: everything stays on its disk, and the next backup takes it (the daily one, the weekly
            # snapshot). Said, never hidden.
            log.error("The backup before switching off failed (exit %s); switching off all the same.", done.returncode)
    run(["systemctl", "poweroff"], check=False)
    return "stopping"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--quiet-minutes", type=float, required=True)
    parser.add_argument("--last-action", required=True, help="the file marked at each action")
    parser.add_argument("--health", help="NM's health address on this machine (the main server)")
    parser.add_argument("--before-stop", help="a command run before switching off (the backup)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    log.info(run_once(args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
