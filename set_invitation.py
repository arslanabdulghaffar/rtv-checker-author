"""Arslan's local date setter; do not start the clock before an invitation is sent."""

import argparse
from datetime import date, timedelta
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
START = "<!-- AUTHOR_SCHEDULE_START -->"
END = "<!-- AUTHOR_SCHEDULE_END -->"


def update(invitation, extension_approval=None):
    path = ROOT / "AUTHOR_SCHEDULE.json"
    value = json.loads(path.read_bytes().decode("utf-8"))
    invited = date.fromisoformat(invitation)
    if value["invitation_date"] not in (None, invited.isoformat()):
        raise ValueError("The invitation date is already recorded; do not restart the clock")
    value["invitation_date"] = invited.isoformat()
    if extension_approval:
        if value["extension_approval"] not in (None, extension_approval):
            raise ValueError("Only one seven-day extension is available")
        value.update(extension_days=7, extension_approval=extension_approval)
    original = invited + timedelta(days=value["duration_days"])
    due = original + timedelta(days=value["extension_days"])
    checkin = invited + timedelta(days=value["checkin_day"])
    value.update(
        original_due_at=original.isoformat() + "T23:59:00+09:00",
        due_at=due.isoformat() + "T23:59:00+09:00",
        checkin_date=checkin.isoformat(),
    )
    text = (
        f"Invitation date: **{invited.isoformat()} KST**.\n\n"
        f"Short progress check-in: **{checkin.isoformat()} KST** (day {value['checkin_day']}).\n\n"
        f"Submission due: **{due.isoformat()} at 23:59 KST (Asia/Seoul, UTC+09:00)**.\n\n"
        f"Approved extension days used: **{value['extension_days']}**."
    )
    readme = ROOT / "README.md"
    before, remaining = readme.read_bytes().decode("utf-8").split(START, 1)
    _, after = remaining.split(END, 1)
    readme.write_bytes((before + START + "\n" + text + "\n" + END + after).encode("utf-8"))
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
    return value


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--invitation-date", required=True, help="Actual invitation date, YYYY-MM-DD, in KST"
    )
    parser.add_argument(
        "--extension-approval", help="Arslan's dated approval of the single seven-day extension"
    )
    parser.add_argument(
        "--freeze",
        action="store_true",
        help="Arslan: refresh hashes after reviewing the dated handoff",
    )
    args = parser.parse_args()
    print(json.dumps(update(args.invitation_date, args.extension_approval), indent=2))
    if args.freeze:
        from verify_package import main

        main(freeze=True)
