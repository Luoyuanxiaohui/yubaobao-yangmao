#!/usr/bin/env python3
"""Sanitize 羊毛情报局 list_deals output into public deals.json.

Usage: python3 sync_public.py <raw_list_deals.json>
Accepts {"deals": [...]} or {"data": {"deals": [...]}}.
Writes deals.json next to this script. Public output contains no personal
fields (claimed/favorite/note/id are dropped, source is replaced with
generic text, and personal strings are scrubbed from kept text fields).
Expired deals (deadline timestamp already past, Asia/Hong_Kong) are excluded;
date-only deadlines are kept through the end of that day.
"""
import json
import re
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

HKT = timezone(timedelta(hours=8), name="Asia/Hong_Kong")

KEEP_FIELDS = [
    "name", "category", "grade", "benefit", "conditions", "deadline", "url",
    "original_price", "needs_card", "needs_real_name", "auto_renew",
    "region_limit", "new_user_only", "paid", "permanent", "unverified",
    "found_date",
]

# Personal strings that must never reach the public site.
PERSONAL_PATTERNS = [
    r"Ivy", r"红磡宿舍", r"紅磡宿舍", r"宿舍", r"未经[^；，。]*确认",
    r"未經[^；，。]*確認", r"已接入\s*Muse", r"已领取并在用", r"已領取並在用",
    r"转发人", r"轉發人",
]


def scrub(text):
    if not isinstance(text, str):
        return text
    out = text
    for pat in PERSONAL_PATTERNS:
        out = re.sub(pat, "", out)
    # Tidy punctuation left behind by removals.
    out = re.sub(r"[；;]\s*$", "", out.strip())
    out = re.sub(r"\s{2,}", " ", out)
    out = out.strip(" ；;，,")
    return out


def parse_deadline(value):
    """Return (expiry_datetime, is_date_only) or (None, False)."""
    if not value or not isinstance(value, str):
        return None, False
    value = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        d = datetime.strptime(value, "%Y-%m-%d").date()
        return datetime.combine(d, time(23, 59, 59), tzinfo=HKT), True
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None, False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=HKT)
    return dt.astimezone(HKT), False


def main(argv):
    if len(argv) != 2:
        print("usage: sync_public.py <raw_list_deals.json>", file=sys.stderr)
        return 2
    raw = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
        deals_in = raw["data"].get("deals", [])
    elif isinstance(raw, dict):
        deals_in = raw.get("deals", [])
    else:
        deals_in = []
    if not isinstance(deals_in, list):
        print("error: deals is not a list", file=sys.stderr)
        return 1

    now = datetime.now(HKT)
    deals = []
    skipped_expired = 0
    for item in deals_in:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        expiry, _ = parse_deadline(item.get("deadline"))
        if expiry is not None and expiry < now:
            skipped_expired += 1
            continue
        deal = {}
        for field in KEEP_FIELDS:
            value = item.get(field)
            if isinstance(value, str):
                value = scrub(value)
            deal[field] = value
        # Generic public source; never carry the private source text over.
        deal["source"] = (
            "羊毛三巡公开渠道整理 · 待实测" if item.get("unverified")
            else "羊毛三巡公开渠道整理"
        )
        deals.append(deal)

    grade_rank = {"S": 0, "A": 1, "B": 2, "C": 3}

    def sort_key(deal):
        expiry, _ = parse_deadline(deal.get("deadline"))
        return (
            grade_rank.get(deal.get("grade"), 9),
            expiry is None,
            expiry or datetime.max.replace(tzinfo=HKT),
            deal.get("name") or "",
        )

    deals.sort(key=sort_key)
    payload = {
        "updated_at": now.isoformat(timespec="seconds"),
        "count": len(deals),
        "deals": deals,
    }
    out_path = Path(__file__).resolve().parent / "deals.json"
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {out_path}: {len(deals)} deals "
          f"({skipped_expired} expired excluded) at {payload['updated_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
