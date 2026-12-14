#!/usr/bin/env python3
"""Overlap check and free-slot suggestion for user-facing scheduled jobs.

Why this exists: notifications that need a person's attention must not
pile up at the same time. Two jobs that both occupy the person overlap
even if their start times differ, because each occupies a duration.
Jobs that run unattended in the background never occupy the person, so
they are excluded from the overlap judgement by design; counting them
would produce false alarms and train the reader to ignore the report.

Input is a plain JSON file so the checker does not depend on any one
scheduler's job-definition format:

  {
    "jobs": [
      {"id": "morning-check", "title": "Morning check",
       "actor": "user", "est_min": 10,
       "schedule": {"kind": "daily", "time": "09:00"}},
      {"id": "weekly-report", "title": "Weekly report",
       "actor": "agent", "est_min": 0,
       "schedule": {"kind": "weekly", "time": "20:30",
                    "dow": ["Mon", "Thu"]}},
      {"id": "one-off", "title": "One-off task",
       "actor": "user", "est_min": 15,
       "schedule": {"kind": "once", "at": "2000-01-01T14:00"}}
    ],
    "busy": [
      {"title": "External appointment",
       "start": "2000-01-01T10:00", "end": "2000-01-01T11:00"}
    ]
  }

- "actor": "user" means the job synchronously occupies the person for
  "est_min" minutes from its start. "agent" means it runs unattended.
- "busy" lists externally managed busy blocks (for example exported
  from a calendar) for the days being checked. They are data, not job
  definitions, so any source can feed them in the same shape.
- A missing "actor" is inferred from "est_min" and reported as a
  warning, because a silent guess would hide a definition mistake.
- A missing "est_min" for a user job falls back to a default and is
  reported as a warning, for the same reason.

Usage:
  reminder_schedule.py --jobs jobs.json day YYYY-MM-DD [--json]
  reminder_schedule.py --jobs jobs.json slot --date YYYY-MM-DD \
      --start HH:MM --est N [--exclude JOB_ID] [--json]

Exit codes: day returns 2 when an overlap exists, else 0.
slot returns 2 when the requested start had to move, else 0.
"""
import argparse
import json
import sys
from datetime import date, datetime, time, timedelta

DEFAULT_EST = 10
DOW_MAP = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}


def load_data(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("jobs", []), data.get("busy", [])


def parse_hms(value):
    parts = str(value).split(":")
    hh, mm = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
    ss = int(parts[2]) if len(parts) > 2 else 0
    return time(hh, mm, ss)


def occurrence_on(job, day):
    sch = job.get("schedule") or {}
    kind = sch.get("kind")
    if kind == "once":
        try:
            dt = datetime.fromisoformat(str(sch.get("at")))
        except ValueError:
            return None
        return dt if dt.date() == day else None
    if kind == "daily":
        return datetime.combine(day, parse_hms(sch.get("time", "00:00")))
    if kind == "weekly":
        wanted = {DOW_MAP[d] for d in sch.get("dow") or [] if d in DOW_MAP}
        if day.weekday() in wanted:
            return datetime.combine(day, parse_hms(sch.get("time", "00:00")))
        return None
    if kind == "monthly":
        if day.day in {int(d) for d in sch.get("dom") or []}:
            return datetime.combine(day, parse_hms(sch.get("time", "00:00")))
        return None
    return None


def build_timeline(jobs, day):
    entries, silent, warnings = [], [], []
    for job in jobs:
        start = occurrence_on(job, day)
        if start is None:
            continue
        est = job.get("est_min")
        est_known = est is not None
        actor = job.get("actor")
        if actor is None:
            actor = "agent" if (est_known and est == 0) else "user"
            warnings.append(f"actor missing (inferred as {actor}): {job.get('id')}")
        if actor == "agent":
            if est_known and est > 0:
                warnings.append(
                    f"actor is agent but est_min is {est} > 0 "
                    f"(contradiction; should be 0): {job.get('id')}")
            silent.append({"id": job.get("id"), "title": job.get("title") or job.get("id"),
                           "start": start, "end": start, "est": est or 0,
                           "est_known": est_known, "actor": "agent"})
            continue
        if est is None:
            est = DEFAULT_EST
            warnings.append(
                f"est_min missing (using default {DEFAULT_EST}): {job.get('id')}")
        entries.append({"id": job.get("id"), "title": job.get("title") or job.get("id"),
                        "start": start, "end": start + timedelta(minutes=est),
                        "est": est, "est_known": est_known, "actor": "user"})
    entries.sort(key=lambda e: (e["start"], str(e["id"])))
    return entries, silent, warnings


def busy_blocks(busy, day):
    blocks = []
    for item in busy:
        try:
            start = datetime.fromisoformat(str(item["start"])).replace(tzinfo=None)
            end = datetime.fromisoformat(str(item["end"])).replace(tzinfo=None)
        except (KeyError, ValueError):
            continue
        if start.date() != day:
            continue
        blocks.append({"id": "busy", "title": item.get("title", "(untitled)"),
                       "start": start, "end": end, "est": None, "est_known": True})
    blocks.sort(key=lambda b: b["start"])
    return blocks


def find_overlaps(entries, others):
    pool = sorted(entries + others, key=lambda e: (e["start"], str(e["id"])))
    pairs = []
    for i, a in enumerate(pool):
        for b in pool[i + 1:]:
            if b["start"] >= a["end"]:
                break
            if a["id"] == "busy" and b["id"] == "busy":
                continue
            pairs.append((a, b))
    return pairs


def fmt(dt):
    return dt.strftime("%H:%M")


def label(item):
    if item["id"] == "busy":
        return f"busy block '{item['title']}'"
    return str(item["id"])


def cmd_day(args, jobs, busy):
    day = date.fromisoformat(args.date)
    entries, silent, warnings = build_timeline(jobs, day)
    blocks = busy_blocks(busy, day)
    overlaps = find_overlaps(entries, blocks)
    if args.json:
        out = {
            "date": args.date,
            "entries": [{**e, "start": fmt(e["start"]), "end": fmt(e["end"])}
                        for e in entries],
            "busy_blocks": [{"title": b["title"], "start": fmt(b["start"]),
                             "end": fmt(b["end"])} for b in blocks],
            "silent": [{"id": s["id"], "title": s["title"], "start": fmt(s["start"])}
                       for s in silent],
            "overlaps": [{"a": label(a), "b": label(b),
                          "a_range": f"{fmt(a['start'])}-{fmt(a['end'])}",
                          "b_range": f"{fmt(b['start'])}-{fmt(b['end'])}"}
                         for a, b in overlaps],
            "warnings": warnings,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"== user-facing jobs on {args.date} ==")
        for e in entries:
            mark = "" if e["est_known"] else " (est. missing; default used)"
            print(f"{fmt(e['start'])}-{fmt(e['end'])}  {e['title']} [{e['id']}] "
                  f"est {e['est']} min{mark}")
        if blocks:
            print("-- busy blocks --")
            for b in blocks:
                print(f"{fmt(b['start'])}-{fmt(b['end'])}  {b['title']}")
        if silent:
            print("-- unattended (excluded) --")
            for s in silent:
                print(f"{fmt(s['start'])}  {s['title']} [{s['id']}]")
        if overlaps:
            print("-- overlaps --")
            for a, b in overlaps:
                print(f"overlap: {label(a)} ({fmt(a['start'])}-{fmt(a['end'])}) "
                      f"x {label(b)} ({fmt(b['start'])}-{fmt(b['end'])})")
        else:
            print("no overlaps")
        for w in warnings:
            print(f"warning: {w}")
    return 2 if overlaps else 0


def cmd_slot(args, jobs, busy):
    day = date.fromisoformat(args.date)
    entries, _silent, warnings = build_timeline(jobs, day)
    entries = entries + busy_blocks(busy, day)
    if args.exclude:
        entries = [e for e in entries if e["id"] != args.exclude]
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    hh, mm = (int(x) for x in args.start.split(":"))
    want = datetime.combine(day, time(hh, mm))
    est = timedelta(minutes=args.est)
    start = want
    moved = False
    changed = True
    while changed:
        changed = False
        for e in entries:
            if start < e["end"] and e["start"] < start + est:
                start = e["end"]
                moved = True
                changed = True
    result = {"date": args.date, "requested_start": args.start,
              "est_min": args.est, "proposed_start": fmt(start),
              "proposed_end": fmt(start + est), "moved": moved}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif moved:
        print(f"requested {args.start} overlaps; proposed start "
              f"{result['proposed_start']} (ends {result['proposed_end']})")
    else:
        print(f"requested {args.start} fits as-is (ends {result['proposed_end']})")
    return 2 if moved else 0


def main():
    ap = argparse.ArgumentParser(description="Reminder overlap check")
    ap.add_argument("--jobs", required=True, help="JSON file with jobs/busy")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_day = sub.add_parser("day")
    p_day.add_argument("date")
    p_day.add_argument("--json", action="store_true")
    p_slot = sub.add_parser("slot")
    p_slot.add_argument("--date", required=True)
    p_slot.add_argument("--start", required=True)
    p_slot.add_argument("--est", required=True, type=int)
    p_slot.add_argument("--exclude", help="job id to exclude (itself, when moving)")
    p_slot.add_argument("--json", action="store_true")
    args = ap.parse_args()
    jobs, busy = load_data(args.jobs)
    if args.cmd == "day":
        return cmd_day(args, jobs, busy)
    return cmd_slot(args, jobs, busy)


if __name__ == "__main__":
    sys.exit(main())
