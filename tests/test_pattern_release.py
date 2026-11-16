"""Release classification boundaries; no credentials or network required."""

import unittest

from destiny_bot.patterns import (
    LAST_WISH_WEAPONS,
    classify_release,
    classify_series,
    exotic_summary,
)


class ReleaseClassificationTests(unittest.TestCase):
    seasons = {
        6: {"hash": 6, "seasonNumber": 6, "displayProperties": {"name": "浪客季節"}},
        19: {"hash": 19, "seasonNumber": 19, "displayProperties": {"name": "熾天季節"}},
    }

    def weapon(self, trait, tier=5):
        return {"traitIds": [trait], "inventory": {"tierType": tier}}

    def test_same_season_merges_rarities(self):
        legendary = classify_release(self.weapon("releases.v630.season"), self.seasons)
        exotic = classify_release(self.weapon("releases.v630.season", 6), self.seasons)
        self.assertEqual(legendary, exotic)
        self.assertEqual(exotic[0], "賽季｜熾天季節")

    def test_annual_release_is_dlc(self):
        for tier in (5, 6):
            self.assertEqual(
                classify_release(self.weapon("releases.v600.annual", tier), self.seasons)[0],
                "DLC｜黑針巫后",
            )

    def test_unknown_exotic_is_separate(self):
        self.assertEqual(
            classify_release(self.weapon("releases.unknown", 6), self.seasons)[0], "其他異域武器"
        )
        self.assertEqual(
            classify_release(self.weapon("releases.unknown"), self.seasons)[0], "其他傳說武器"
        )

    def test_missing_season_definition_does_not_guess(self):
        self.assertEqual(
            classify_release(self.weapon("releases.v630.season", 6), {})[0], "其他異域武器"
        )

    def test_direct_season_hash_takes_precedence(self):
        weapon = self.weapon("releases.unknown", 6)
        weapon["seasonHash"] = 19
        self.assertEqual(
            classify_release(weapon, self.seasons), ("賽季｜熾天季節", 191, "seasonHash")
        )

    def test_conflicting_traits_do_not_guess(self):
        weapon = self.weapon("releases.v630.season", 6)
        weapon["traitIds"].append("releases.v600.annual")
        self.assertEqual(classify_release(weapon, self.seasons)[0], "其他異域武器")

    def test_raid_precedes_release_classification(self):
        weapon = self.weapon("releases.v600.annual")
        for source in ("來源：「門徒之誓」掠奪任務", "來源：掠奪任務「門徒之誓」。"):
            self.assertEqual(classify_series(weapon, self.seasons, source)[0], "掠奪任務｜門徒之誓")

    def test_last_wish_explicit_hashes(self):
        for h in LAST_WISH_WEAPONS:
            weapon = self.weapon("releases.v710.season")
            weapon["hash"] = h
            self.assertEqual(classify_series(weapon, self.seasons, "")[0], "掠奪任務｜最後遺願")

    def test_non_raid_preserves_season(self):
        weapon = self.weapon("releases.v630.season", 6)
        self.assertEqual(
            classify_series(weapon, self.seasons, "來源：「行動：熾天使之盾」任務")[0],
            "賽季｜熾天季節",
        )

    def test_exotic_summary_includes_mixed_and_singleton_categories(self):
        rows = [
            {"category": "DLC A", "rarity": "異域", "name": "A", "pattern_unlocked": True},
            {"category": "DLC A", "rarity": "傳說", "name": "B"},
            {"category": "賽季 B", "rarity": "異域", "name": "C", "pattern_unlocked": None},
        ]
        summary = exotic_summary(rows)
        self.assertEqual([r["name"] for r in summary], ["A", "C"])
        self.assertTrue(all(r["category"] == "異域任務" for r in summary))
        self.assertEqual(summary[0]["original_category"], "DLC A")
        self.assertTrue(summary[0]["pattern_unlocked"])
        self.assertIsNone(summary[1]["pattern_unlocked"])
        self.assertEqual([r["category"] for r in rows], ["DLC A", "DLC A", "賽季 B"])

    def test_exotic_summary_empty_without_exotics(self):
        self.assertEqual(exotic_summary([]), [])
        self.assertEqual(exotic_summary([{"category": "DLC", "rarity": "傳說"}]), [])

    def test_outbreak_release_is_drifter(self):
        self.assertEqual(
            classify_release(self.weapon("releases.v420.season", 6), self.seasons)[0],
            "賽季｜浪客季節",
        )


if __name__ == "__main__":
    unittest.main()
