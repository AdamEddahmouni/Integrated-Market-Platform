"""Saved column views: named column lists stored beside the registry's own views."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from market_platform_foundation.ui_api.screener_config import ScreenerConfigRepository, validate_view


class Store:
    def __init__(self):
        self.preferences = {}

    def get_preferences(self):
        return self.preferences

    def set_preference(self, key, value):
        self.preferences[key] = value


class SavedViewTests(unittest.TestCase):
    def test_save_rename_and_delete_round_trip(self):
        repository = ScreenerConfigRepository(Store())
        saved = repository.save_view({"name": "Liquid movers", "universe": "US_EQUITIES",
                                      "columns": ["symbol", "price", "rel_volume"]})
        self.assertTrue(saved["id"].startswith("user-view-"))
        self.assertEqual([view["name"] for view in repository.list_views()], ["Liquid movers"])

        renamed = repository.save_view({**saved, "name": "Liquid momentum"})
        self.assertEqual(renamed["id"], saved["id"])
        self.assertEqual([view["name"] for view in repository.list_views()], ["Liquid momentum"])

        self.assertTrue(repository.delete_view(saved["id"]))
        self.assertEqual(repository.list_views(), [])
        self.assertFalse(repository.delete_view(saved["id"]))

    def test_a_view_may_not_shadow_a_registry_view_or_reuse_a_name(self):
        repository = ScreenerConfigRepository(Store())
        with self.assertRaisesRegex(ValueError, "VIEW_NAME_TAKEN"):
            repository.save_view({"name": "Overview", "universe": "US_EQUITIES", "columns": ["symbol", "price"]})
        repository.save_view({"name": "Mine", "universe": "US_EQUITIES", "columns": ["symbol"]})
        with self.assertRaisesRegex(ValueError, "VIEW_NAME_TAKEN"):
            repository.save_view({"name": "mine", "universe": "US_EQUITIES", "columns": ["symbol", "price"]})
        with self.assertRaisesRegex(ValueError, "VIEW_NOT_FOUND"):
            repository.save_view({"id": "user-view-missing", "name": "Gone", "universe": "US_EQUITIES",
                                  "columns": ["symbol"]})

    def test_columns_must_exist_in_the_universe(self):
        with self.assertRaisesRegex(ValueError, "INVALID_VIEW_COLUMNS"):
            validate_view({"name": "Bad", "universe": "US_EQUITIES", "columns": ["not_a_field"]})
        with self.assertRaisesRegex(ValueError, "INVALID_VIEW_COLUMNS"):
            validate_view({"name": "Empty", "universe": "US_EQUITIES", "columns": []})
        with self.assertRaisesRegex(ValueError, "DUPLICATE_VIEW_COLUMN"):
            validate_view({"name": "Dup", "universe": "US_EQUITIES", "columns": ["symbol", "symbol"]})
        with self.assertRaisesRegex(ValueError, "INVALID_VIEW_NAME"):
            validate_view({"name": "   ", "universe": "US_EQUITIES", "columns": ["symbol"]})
        with self.assertRaisesRegex(ValueError, "INVALID_VIEW_NAME"):
            validate_view({"name": "x" * 41, "universe": "US_EQUITIES", "columns": ["symbol"]})

    def test_corrupt_entries_are_dropped_not_fatal(self):
        store = Store()
        store.preferences["screener.s6.views"] = {"version": 1, "views": [
            {"id": "user-view-ok", "version": 1, "name": "Kept", "universe": "US_EQUITIES", "columns": ["symbol"]},
            {"id": "not-a-view", "version": 1, "name": "Dropped", "universe": "US_EQUITIES", "columns": ["symbol"]},
            {"name": "Overview", "universe": "US_EQUITIES", "columns": ["symbol"]},
            "not-a-mapping",
        ]}
        self.assertEqual([view["name"] for view in ScreenerConfigRepository(store).list_views()], ["Kept"])
