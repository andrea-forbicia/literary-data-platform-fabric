"""Apply the schedules of deploy/schedules.json to a workspace (D91 in docs/decisions.md).

fab deploy does not publish schedules, so this script runs after it. For every item
in deploy/schedules.json it lists the schedules of the item with the Fabric CLI,
creates one when there is none and updates it by its ID when there is one. Running
it again leaves one schedule with the same configuration.

Usage, from the root of the repository, after `fab auth login`:

    python deploy/schedule.py --env dev --disable
    python deploy/schedule.py --env main --enable
    python deploy/schedule.py --env dev --enable --test-minutes 10

--enable or --disable is required. --test-minutes N puts the next run N minutes
ahead (today, at that UTC time) to verify the schedule; run the script again
without it to go back to the configuration of the file.
"""

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml  # installed with fabric-cicd

DEPLOY_DIR = Path(__file__).resolve().parent
CONFIG_FILE = DEPLOY_DIR / "config.yml"
SCHEDULES_FILE = DEPLOY_DIR / "schedules.json"

# The Job Scheduler API runs a job at once when the start time is in the past:
# the start is always set a few minutes after now (D91).
START_DELAY = timedelta(minutes=5)
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S"


def fab_command() -> str:
    """The fab executable next to this Python (the .venv), else the one on PATH."""
    scripts_dir = Path(sys.executable).parent
    for name in ("fab.exe", "fab"):
        candidate = scripts_dir / name
        if candidate.exists():
            return str(candidate)
    found = shutil.which("fab")
    if found is None:
        sys.exit("fab not found: install deploy/requirements.txt in the active environment")
    return found


def run_fab(*args: str) -> dict:
    """Run a fab command with JSON output and return the parsed result; stop on failure."""
    completed = subprocess.run(
        [fab_command(), *args, "--output_format", "json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    try:
        output = json.loads(completed.stdout)
    except json.JSONDecodeError:
        sys.exit(
            f"fab {args[0]} {args[1]} returned no JSON (exit code {completed.returncode}):\n"
            f"{completed.stdout}{completed.stderr}"
        )
    if completed.returncode != 0 or output.get("status") != "Success":
        sys.exit(f"fab {args[0]} {args[1]} failed:\n{json.dumps(output, indent=2)}")
    return output.get("result", {})


def list_schedules(item_path: str) -> list[dict]:
    result = run_fab("job", "run-list", item_path, "--schedule")
    return result.get("data") or []  # no "data" when the item has no schedule


def build_configuration(base: dict, test_minutes: int | None) -> dict:
    """Configuration of the file, with a start time in the future."""
    if base.get("localTimeZoneId") != "UTC":
        sys.exit("deploy/schedules.json: localTimeZoneId must be UTC (D91)")
    configuration = dict(base)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0, tzinfo=None)
    configuration["startDateTime"] = (now + START_DELAY).strftime(TIME_FORMAT)
    if test_minutes is not None:
        if test_minutes * 60 <= START_DELAY.total_seconds():
            sys.exit(f"--test-minutes must be more than {START_DELAY} ahead of now")
        test_time = now + timedelta(minutes=test_minutes)
        if test_time.date() != now.date():
            sys.exit("--test-minutes would cross midnight UTC: choose a smaller value")
        configuration["type"] = "Weekly"
        configuration["weekdays"] = [test_time.strftime("%A")]
        configuration["times"] = [test_time.strftime("%H:%M")]
    end = datetime.strptime(configuration["endDateTime"], TIME_FORMAT)
    if end <= datetime.strptime(configuration["startDateTime"], TIME_FORMAT):
        sys.exit(f"endDateTime {configuration['endDateTime']} is not after the start: change deploy/schedules.json")
    return configuration


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env", required=True, help="environment of deploy/config.yml, such as dev or main")
    state = parser.add_mutually_exclusive_group(required=True)
    state.add_argument("--enable", action="store_true", help="turn the schedules on")
    state.add_argument("--disable", action="store_true", help="keep the schedules, turned off")
    parser.add_argument("--test-minutes", type=int, help="next run in N minutes, to verify the schedule")
    args = parser.parse_args()

    workspaces = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8"))["core"]["workspace"]
    if args.env not in workspaces:
        sys.exit(f"unknown environment {args.env!r}: expected one of {', '.join(workspaces)}")
    workspace = workspaces[args.env]
    schedules = json.loads(SCHEDULES_FILE.read_text(encoding="utf-8"))

    for item, base in schedules.items():
        item_path = f"{workspace}.Workspace/{item}"
        payload = json.dumps({
            "enabled": args.enable,
            "configuration": build_configuration(base, args.test_minutes),
        })
        existing = list_schedules(item_path)
        if len(existing) > 1:
            ids = ", ".join(s["id"] for s in existing)
            sys.exit(f"{item_path} has {len(existing)} schedules ({ids}): remove the extra ones with fab job run-rm")
        if existing:
            run_fab("job", "run-update", item_path, "--id", existing[0]["id"], "-i", payload)
            action = "updated"
        else:
            run_fab("job", "run-sch", item_path, "-i", payload)
            action = "created"

        # Read the schedule back: what Fabric stored, not what was sent.
        stored = list_schedules(item_path)[0]
        print(f"{item_path}: schedule {stored['id']} {action}, enabled = {stored['enabled']}")
        print(json.dumps(stored["configuration"], indent=2))


if __name__ == "__main__":
    main()
