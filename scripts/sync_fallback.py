"""Repair a missed scheduled sync from a host outside GitHub Actions."""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SITE = "https://earthquakevisualization.top"
DATASETS = ("site/data/recent-m5.json", "site/data/recent-m3.json")
BEIJING = timezone(timedelta(hours=8))


def due_sync(now):
    # Each fallback check is at :35 Beijing time, 18 minutes after the primary.
    eligible = now.astimezone(BEIJING) - timedelta(minutes=35)
    slot = eligible.replace(hour=eligible.hour // 12 * 12, minute=17, second=0, microsecond=0)
    return slot.astimezone(timezone.utc)


def latest_updates(read_dataset, slot):
    return all(
        read_dataset(path)["updated"] >= int(slot.timestamp() * 1000)
        for path in DATASETS
    )


def online_dataset(path):
    request = Request(
        f"{SITE}/{path.removeprefix('site/')}?sync_check={datetime.now(timezone.utc).timestamp()}",
        headers={"User-Agent": "EarthquakeVisualization-Sync/1.0", "Cache-Control": "no-cache"},
    )
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def git(cwd, *args, check=True):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(
        ("git", *args), cwd=cwd, env=env, check=check, text=True, capture_output=True
    )


def repair(slot):
    remote = git(ROOT, "remote", "get-url", "origin").stdout.strip()
    for attempt in range(2):
        with TemporaryDirectory(prefix="eqviz-fallback-") as tmp:
            checkout = Path(tmp) / "main"
            git(ROOT, "clone", "--depth", "1", "--branch", "main", "--", remote, str(checkout))

            def stored_dataset(path):
                return json.loads((checkout / path).read_text(encoding="utf-8"))

            if latest_updates(stored_dataset, slot):
                print("Remote main already has the required data. Deployment may still be pending.")
                return

            for command in (
                ("scripts/fetch_recent.py",),
                ("scripts/build_web.py", "--prune"),
                ("scripts/update_homepage.py",),
            ):
                subprocess.run([sys.executable, *command], cwd=checkout, check=True)
            if not latest_updates(stored_dataset, slot):
                raise RuntimeError("The refresh did not update both earthquake datasets.")

            git(checkout, "add", "--", "site/data", "site/index.html",
                "site/m5-cluster.html", "site/m5-points.html", "site/m3-points.html",
                "site/download/eqviz-m5-cluster-offline.html")
            git(checkout, "-c", "user.name=Earthquake Sync",
                "-c", "user.email=earthquake-sync@users.noreply.github.com",
                "commit", "-m", "data: recover missed earthquake sync")
            result = git(checkout, "push", "origin", "HEAD:main", check=False)
            if result.returncode == 0:
                print("Fallback data published to main.")
                return
            if attempt or ("fetch first" not in result.stderr and "non-fast-forward" not in result.stderr):
                raise RuntimeError(result.stderr.strip())
            print("Remote main advanced. Rechecking from a fresh checkout.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check freshness without publishing.")
    args = parser.parse_args()
    slot = due_sync(datetime.now(timezone.utc))
    print(f"Checking both datasets for the scheduled slot {slot.isoformat()}.", flush=True)
    try:
        if latest_updates(online_dataset, slot):
            print("Both published datasets are current.")
            return
    except (OSError, ValueError, KeyError) as exc:
        if args.check:
            raise
        print(f"Could not check the public site: {exc}. Checking remote main instead.", flush=True)
    if args.check:
        print("At least one published dataset is overdue.")
    else:
        repair(slot)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        if error.stderr:
            print(error.stderr, file=sys.stderr)
        raise
