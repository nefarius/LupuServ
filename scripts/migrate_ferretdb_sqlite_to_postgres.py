#!/usr/bin/env python3
"""Rehearse or emit a transactional psql import from a FerretDB v1 SQLite snapshot."""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from zoneinfo import ZoneInfo

COLLECTIONS = {
    "AlarmEvent": "Alarm",
    "PerimeterStatusEvent": "PerimeterStatus",
    "SensorStatusEvent": "SensorStatus",
    "ZoneMobilityEvent": "ZoneMobility",
}
COLUMNS = ("created_at, kind, event_type_name, event_type_value, zone_id, sensor_name, username, "
           "raw_message, legacy_timestamp_source, legacy_id")
UTC = timezone.utc
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def int32(value):
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]+", value):
        value = int(value)
    if type(value) is not int or not -(2**31) <= value < 2**31:
        raise ValueError("invalid integer")
    return value


def text(value, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, str) or "\0" in value or (not optional and not value):
        raise ValueError("invalid text")
    return value


def timestamp(value, oid, timezone):
    if type(value) is int:
        return EPOCH + timedelta(milliseconds=value)
    if not isinstance(value, str):
        raise ValueError("unrecognized CreatedAt")
    parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if parsed.tzinfo is not None:
        return parsed.astimezone(UTC)
    # Legacy string dates are local wall time. Use ObjectId time to resolve a DST fold.
    reference = EPOCH + timedelta(seconds=int(oid[:8], 16))
    candidates = {parsed.replace(tzinfo=timezone, fold=fold).astimezone(UTC) for fold in (0, 1)}
    valid = [item for item in candidates if item.astimezone(timezone).replace(tzinfo=None) == parsed]
    if not valid:
        raise ValueError("nonexistent local CreatedAt")
    return min(valid, key=lambda dt: (abs(dt - reference), dt))


def parse(kind, payload, timezone):
    doc = json.loads(payload)
    if not isinstance(doc["$s"]["p"], dict):
        raise ValueError("invalid SJSON schema")
    oid = doc["_id"]
    if not isinstance(oid, str) or not re.fullmatch(r"[a-f0-9]{24}", oid):
        raise ValueError("invalid ObjectId")
    event_type = doc["EventType"] if "EventType" in doc else doc
    zone = doc.get("ZoneId")
    created = doc["CreatedAt"]
    fallback = created == ""
    created_at = (EPOCH + timedelta(seconds=int(oid[:8], 16))) if fallback else timestamp(created, oid, timezone)
    return (
        created_at, kind, text(event_type["Name"]),
        int32(event_type["Value"]), None if zone is None else int32(zone),
        text(doc.get("SensorName"), optional=True), text(doc.get("Username"), optional=True),
        text(doc.get("RawMessage"), optional=True), "objectid" if fallback else None, oid,
    )


def load(snapshot, timezone):
    with sqlite3.connect(snapshot.resolve().as_uri() + "?mode=ro", uri=True) as db:
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite quick_check failed")
        tables = dict(db.execute("SELECT name, table_name FROM _ferretdb_collections"))
        if tables.keys() != COLLECTIONS.keys():
            raise ValueError(f"unexpected collection set: {sorted(tables)}")
        rows = []
        seen = set()
        for collection, kind in COLLECTIONS.items():
            table = '"' + tables[collection].replace('"', '""') + '"'
            for number, (payload,) in enumerate(db.execute(f"SELECT _ferretdb_sjson FROM {table}"), 1):
                try:
                    row = parse(kind, payload, timezone)
                    key = (kind, row[-1])
                    if key in seen:
                        raise ValueError("duplicate legacy identity")
                    seen.add(key)
                    rows.append(row)
                except (KeyError, ValueError, TypeError, OverflowError) as error:
                    raise ValueError(f"{collection} document {number}: {error}") from error
    return sorted(rows, key=lambda row: (row[0], row[-1], row[1]))


def copy_value(value):
    if value is None:
        return r"\N"
    return str(value).replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def emit_sql(rows):
    print(r"\set ON_ERROR_STOP on")
    print("""BEGIN;
SET LOCAL lock_timeout = '10s';
SET LOCAL statement_timeout = '10min';
LOCK TABLE events IN SHARE ROW EXCLUSIVE MODE;
ALTER TABLE events ADD COLUMN IF NOT EXISTS legacy_id text;
ALTER TABLE events ADD COLUMN IF NOT EXISTS legacy_timestamp_source text;
CREATE UNIQUE INDEX IF NOT EXISTS ix_events_legacy_id ON events (kind, legacy_id);
CREATE TEMP TABLE legacy_stage (LIKE events);
ALTER TABLE legacy_stage ALTER COLUMN id DROP NOT NULL;""")
    print(f"COPY legacy_stage ({COLUMNS}) FROM STDIN;")
    for row in rows:
        print("\t".join(map(copy_value, row)))
    print(r"\.")
    print(f"""INSERT INTO events ({COLUMNS})
SELECT {COLUMNS} FROM legacy_stage ORDER BY created_at, legacy_id, kind
ON CONFLICT (kind, legacy_id) DO NOTHING;
DO $$
BEGIN
    IF EXISTS (
        SELECT {COLUMNS} FROM legacy_stage
        EXCEPT
        SELECT {COLUMNS} FROM events WHERE legacy_id IS NOT NULL
    ) OR EXISTS (
        SELECT {COLUMNS} FROM events WHERE legacy_id IS NOT NULL
        EXCEPT
        SELECT {COLUMNS} FROM legacy_stage
    ) THEN
        RAISE EXCEPTION 'Imported events do not match the snapshot';
    END IF;
END $$;
SELECT kind, count(*), min(created_at), max(created_at)
FROM events WHERE legacy_id IS NOT NULL GROUP BY kind ORDER BY kind;
COMMIT;""")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--legacy-timezone", required=True, help="IANA zone for old string-valued dates")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--emit-sql", action="store_true", help="Write SQL for psql to stdout; contains event data")
    args = parser.parse_args()
    rows = load(args.snapshot, ZoneInfo(args.legacy_timezone))
    groups = defaultdict(list)
    for row in rows:
        groups[row[1]].append(row[0])
    for kind in COLLECTIONS.values():
        dates = groups[kind]
        print(f"{kind}: {len(dates)} rows; UTC range {dates[0]} .. {dates[-1]}" if dates
              else f"{kind}: 0 rows", file=sys.stderr)
    print(f"Empty timestamps recovered from ObjectId: {sum(row[-2] == 'objectid' for row in rows)}", file=sys.stderr)
    if args.emit_sql:
        try:
            emit_sql(rows)
            sys.stdout.flush()
        except BrokenPipeError:
            # Keep psql's error visible and still fail the pipeline.
            with open(os.devnull, "w") as sink:
                os.dup2(sink.fileno(), sys.stdout.fileno())
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
