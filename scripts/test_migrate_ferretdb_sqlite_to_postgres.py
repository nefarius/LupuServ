from datetime import UTC, datetime
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from zoneinfo import ZoneInfo

from migrate_ferretdb_sqlite_to_postgres import COLLECTIONS, copy_value, load, parse


class MigrationTests(unittest.TestCase):
    timezone = ZoneInfo("Europe/Vienna")

    def test_flat_alarm_uses_site_timezone(self):
        row = parse("Alarm", json.dumps({
            "$s": {"p": {}}, "_id": "64d7aacf894816e5162835ed",
            "CreatedAt": "2023-08-12 17:52:47.000", "ZoneId": "5",
            "SensorName": "PIR EG", "Name": "Innenbereich Alarm", "Value": "3",
        }), self.timezone)
        self.assertEqual(row[:8], (
            datetime(2023, 8, 12, 15, 52, 47, tzinfo=UTC), "Alarm", "Innenbereich Alarm",
            3, 5, "PIR EG", None, None,
        ))

    def test_snapshot_uses_metadata_and_keeps_milliseconds(self):
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp, "snapshot.sqlite")
            with sqlite3.connect(snapshot) as db:
                db.execute("CREATE TABLE _ferretdb_collections (name TEXT, table_name TEXT) STRICT")
                for index, name in enumerate(COLLECTIONS):
                    table = f"collection_{index}"
                    db.execute("INSERT INTO _ferretdb_collections VALUES (?, ?)", (name, table))
                    db.execute(f"CREATE TABLE {table} (_ferretdb_sjson TEXT) STRICT")
                    document = {
                        "$s": {"p": {}}, "_id": f"{index:024x}", "CreatedAt": 1234,
                        "EventType": {"Name": "Synthetic", "Value": 2},
                    }
                    db.execute(f"INSERT INTO {table} VALUES (?)", (json.dumps(document),))
            rows = load(snapshot, self.timezone)
            self.assertEqual({row[1] for row in rows}, set(COLLECTIONS.values()))
            self.assertTrue(all(row[0].microsecond == 234000 for row in rows))

    def test_copy_text_distinguishes_null_from_literals(self):
        self.assertEqual(copy_value(None), r"\N")
        self.assertEqual(copy_value("\\N\t\n\r"), r"\\N\t\n\r")

    def test_empty_legacy_date_marks_object_id_fallback(self):
        row = parse("ZoneMobility", json.dumps({
            "$s": {"p": {}}, "_id": "64d7aacf894816e5162835ed",
            "CreatedAt": "", "Name": "DC Open", "Value": "1",
        }), self.timezone)
        self.assertEqual(row[0], datetime(2023, 8, 12, 15, 52, 47, tzinfo=UTC))
        self.assertEqual(row[-2], "objectid")


if __name__ == "__main__":
    unittest.main()
