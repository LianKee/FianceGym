import sqlite3
import unittest
from notion_sync import collect, archive


class SyncTest(unittest.TestCase):
    def test_nested_and_versions(self):
        def fetch(path, payload=None):
            if path.startswith("pages/"):
                return dict(properties={}, url=path, last_edited_time="2026-01-01")
            if path.startswith("databases/"):
                return dict(data_sources=[dict(id="source")])
            if payload:
                return dict(results=[dict(object="page", id="monthly")], has_more=False)
            if path.startswith("blocks/root"):
                if "start_cursor" not in path:
                    return dict(results=[dict(type="child_page", child_page={}, id="daily")],
                                has_more=True, next_cursor="more")
                return dict(results=[dict(type="child_database", child_database={}, id="db")], has_more=False)
            return dict(results=[dict(type="paragraph", has_children=False,
                                     paragraph=dict(rich_text=[dict(plain_text="行业变化", href="https://example.org")]))],
                        has_more=False)
        pages = collect("root", fetch)
        self.assertEqual(set(pages), {"root", "daily", "monthly"})
        self.assertEqual(pages["daily"]["blocks"][0][1], "行业变化")
        db = sqlite3.connect(":memory:")
        self.assertEqual(archive(db, pages), 3)
        self.assertEqual(archive(db, pages), 0)
        pages["monthly"]["title"] = "修订"
        self.assertEqual(archive(db, pages), 1)
        self.assertEqual(db.execute("SELECT count(*) FROM snapshots").fetchone()[0], 4)
