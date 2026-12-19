"""Group D tests. Use isolated SQLite databases; never modify the user's collection."""
import tempfile
import unittest
from datetime import datetime, date
from pathlib import Path
from unittest.mock import patch, Mock
import pandas as pd

from app.backend import customization, collection_history as h, builder_settings, import_handler
from app.backend import import_lookup, import_cache, variant_entries


def source(quantities):
    return pd.DataFrame([
        {"Card ID": cid, "Card Value": "100" if cid == "2" else "95",
         "owned": qty, "FirstName": "Same", "LastName": "Player",
         "Year": "2026", "Position": "1", "Card Type": "1",
         "//Card Title": f"Same Player card {cid}", "Contact": "75"}
        for cid, qty in quantities.items()
    ])


class CollectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db = self.root / "persist.db"
        for p in (
            patch.multiple(customization, DB_PATH=self.db, OLD_DB_PATH=self.root/"absent.db"),
            patch.multiple(variant_entries, DB_PATH=self.db, OLD_DB_PATH=self.root/"absent.db"),
            patch.multiple(import_lookup, RAW_IMPORT_PATH=self.root/"legacy.csv",
                           IMPORT_PATH=self.root/"legacy.xlsx", _import_df=None, _import_signature=None),
            patch.multiple(import_handler, PROJECT_ROOT=self.root),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.time = datetime(2026, 12, 18, 10, 0)

    def commit(self, quantities, time=None, reverse=False):
        raw = source(quantities)
        if reverse:
            raw = raw.iloc[::-1]
        raw, cards = h.normalize_source(raw)
        scored = raw.assign(Score_Best=100)
        return h.commit_import(raw, cards, scored, self.root/"export.csv", "2026-12-18T09:00:00",
                               now=time or self.time)

    def test_baseline_and_persistent_cache(self):
        self.assertIsNone(h.read_state())
        self.assertEqual(h.recent_days(None, self.time.date())[0][1], "Not tracked")
        state = self.commit({"1":"0","2":"2","3":"1"})
        self.assertTrue(state["latest"]["baseline"])
        self.assertIsNone(state["meaningful"])
        self.assertEqual((state["owned_count"], state["catalog_count"], state["total_copies"]), (2,3,3))
        self.assertEqual(h.read_state(), state)
        self.assertEqual(h.read_tracked_raw()["owned"].tolist(), ["0","2","1"])
        self.assertEqual(import_cache.load_import_cache()["Score_Best"].tolist(), [100]*3)
        self.assertEqual(import_lookup.load_import_data().loc["2","owned"], "2")
        self.assertEqual(h.recent_days(state,self.time.date())[0][1], "Baseline")

    def test_all_change_categories_and_retention(self):
        self.commit({"1":"0","2":"1","3":"4","4":"2","5":"1","6":"0"})
        state = self.commit({"1":"1","2":"0","3":"2","4":"4","6":"0","7":"1","8":"0"})
        by_id = {r["id"]: r for r in state["latest"]["changes"]}
        self.assertEqual(by_id["1"]["category"], "Newly owned")
        self.assertEqual(by_id["2"]["category"], "No longer owned")
        self.assertEqual((by_id["3"]["before"], by_id["3"]["after"]), (4,2))
        self.assertEqual((by_id["4"]["before"], by_id["4"]["after"]), (2,4))
        self.assertEqual(by_id["5"]["category"], "Missing from source")
        self.assertIsNone(by_id["5"]["after"])
        self.assertEqual(by_id["7"]["category"], "New catalog card (owned)")
        self.assertIsNone(by_id["7"]["before"])
        self.assertEqual(by_id["8"]["category"], "New catalog card (unowned)")
        meaningful = state["meaningful"]
        self.assertEqual(state["latest"]["counts"], {"added":2,"removed":1,"quantity":2,
                        "missing":1,"catalog_new_unowned":1})
        same = self.commit({"1":"1.0","2":"0","3":"2","4":"4","6":"0","7":"1","8":"0"},
                           datetime(2026,12,19,10), reverse=True)
        self.assertFalse(same["latest"]["changes"])
        self.assertEqual(same["meaningful"], meaningful)
        self.assertEqual(h.recent_days(same,date(2026,12,19))[0][1], "Imported — No changes")

    def test_unowned_catalog_changes_preserve_meaningful_report(self):
        self.commit({"1":"0","2":"0"})
        old = self.commit({"1":"1","2":"0"})["meaningful"]
        state = self.commit({"1":"1","3":"0"})
        self.assertEqual(len(state["latest"]["changes"]),2)
        self.assertEqual(state["meaningful"],old)

    def test_daily_accumulation_and_calendar_rollover(self):
        self.commit({"1":"0","2":"0","3":"0"},datetime(2026,12,14,10))
        self.commit({"1":"1","2":"0","3":"0"},datetime(2026,12,15,10))
        state = self.commit({"1":"1","2":"1","3":"0"},datetime(2026,12,15,20))
        self.assertEqual(state["daily"]["2026-12-15"]["added"], 2)
        self.assertEqual(h.recent_days(state,date(2026,12,18))[0][1], "No import")
        self.assertEqual(h.recent_days(state,date(2026,12,18))[3][1], "+2 / -0")
        self.assertEqual(h.recent_days(state,date(2026,12,17))[-1][1], "Not tracked")
        self.assertEqual(h.recent_days(state,date(2026,12,22))[0][1], "No import")

    def test_duplicates_and_identity(self):
        raw = source({"01":"1","1":"2"})
        repeated = pd.concat([raw, raw.iloc[:1]], ignore_index=True)
        normalized,cards = h.normalize_source(repeated)
        self.assertEqual(len(normalized),2)
        self.assertEqual(cards["01"]["qty"],1)
        self.assertEqual(cards["1"]["qty"],2)
        conflict = repeated.copy()
        conflict.loc[2,"owned"]="2"
        with self.assertRaisesRegex(ValueError,"Conflicting duplicate"):
            h.normalize_source(conflict)
        raw = source({"1.00":"2"})
        self.assertIn("1",h.normalize_source(raw)[1])
        for invalid in ("", "NaN","-1","1.5","yes"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    h.normalize_source(source({"1":invalid}))

    def test_lookup_card_variations(self):
        state = self.commit({"1":"0","2":"2"})
        results = h.search_cards(state["cards"],"same player")
        self.assertEqual({(r["id"],r["value"],r["qty"]) for r in results}, {("1",95,0),("2",100,2)})
        self.assertEqual(h.search_cards(state["cards"],"same 100")[0]["id"],"2")
        self.assertEqual(h.search_cards(state["cards"],"not in export"),[])

    def test_override_notices_read_only(self):
        customization.save_profile("Silver", {"Batting": {}})
        settings = {"include":["1",None,"2"],"exclude":["3","999",None],"max_card_value":"90"}
        builder_settings.save_settings("Silver", {"Regular": settings})
        self.commit({"1":"1","2":"1","3":"1"})
        state = self.commit({"1":"0","3":"1"})
        notices = {n["id"]: n for n in state["latest"]["notices"]}
        self.assertEqual(set(notices),{"1","2","999"})
        self.assertEqual(notices["1"]["reason"],"Not owned in current import")
        self.assertEqual(notices["2"]["reason"],"Missing from source")
        self.assertEqual(notices["2"]["builder"],"Regular")
        self.assertEqual(builder_settings.load_settings("Silver","Regular"),settings)

    def test_import_failure_cancel_and_transaction(self):
        original = self.commit({"1":"1"})
        rev = h.collection_revision()
        path = self.root/"input.csv"
        settings = Mock(import_path=str(path))
        with patch.object(import_handler,"Settings",return_value=settings):
            source({"1":""}).to_csv(path,index=False)
            self.assertIsNone(import_handler.handle_import()[0])
            source({"1":"2"}).to_csv(path,index=False)
            with patch.object(import_handler,"prepare_raw_pool",side_effect=RuntimeError("scoring failed")):
                self.assertIsNone(import_handler.handle_import()[0])
            with patch.object(import_handler,"prepare_raw_pool",return_value=source({"1":"2"})), \
                 patch.object(h,"override_notices",side_effect=RuntimeError("transaction failed")):
                self.assertIsNone(import_handler.handle_import()[0])
            path.unlink()
            with patch.object(import_handler.filedialog,"askopenfilename",return_value=""):
                self.assertEqual(import_handler.handle_import(),(None,"Import cancelled."))
        self.assertEqual(h.collection_revision(),rev)
        self.assertEqual(h.read_state(),original)
        self.assertEqual(h.read_tracked_raw().loc[0,"owned"],"1")
        settings.save.assert_not_called()

    def test_successful_handler_ignores_legacy_export_failure(self):
        old = self.commit({"1":"0"})
        path = self.root/"input.csv"
        source({"1":"2"}).to_csv(path,index=False)
        settings = Mock(import_path=str(path))
        with patch.object(import_handler,"Settings",return_value=settings), \
             patch.object(import_handler,"prepare_raw_pool",side_effect=lambda raw,**kw: raw.assign(Score_Best=1)), \
             patch.object(import_handler,"_legacy_exports",side_effect=PermissionError("locked")):
            scored,message = import_handler.handle_import()
        self.assertIsNotNone(scored)
        self.assertIn("Compatibility warnings",message)
        self.assertEqual(h.read_state()["owned_count"],1)
        self.assertEqual(import_lookup.load_import_data().loc["1","owned"],"2")

    def test_scored_pool_must_match_source(self):
        original = self.commit({"1":"1","2":"0"})
        raw, cards = h.normalize_source(source({"1":"2","2":"0"}))
        with self.assertRaisesRegex(ValueError,"do not match"):
            h.commit_import(raw,cards,raw.iloc[:1],"source.csv","",now=self.time)
        with self.assertRaisesRegex(ValueError,"duplicated"):
            h.commit_import(raw,cards,pd.concat([raw,raw.iloc[:1]]),"source.csv","",now=self.time)
        self.assertEqual(h.read_state(),original)

    def test_csv_trailing_blank_and_truncation(self):
        path = self.root/"source.csv"
        content = source({"1":"1"}).to_csv(index=False)
        first,second = content.splitlines()
        path.write_text(first+"\n"+second+",\n",encoding="utf8")
        self.assertEqual(h.read_source(path)[1]["1"]["qty"],1)
        path.write_text(first+"\n"+second.rsplit(",",1)[0]+"\n",encoding="utf8")
        with self.assertRaisesRegex(ValueError,"Malformed CSV"):
            h.read_source(path)

    def test_modifier_and_variant_scores_not_comparison_baseline(self):
        original = self.commit({"1":"1"})
        raw = h.read_tracked_raw()
        raw, cards = h.normalize_source(raw)
        boosted = raw.assign(Contact=500, Score_Best=9999, Level="Purple")
        # Only raw catalog data are compared, even if scored output differs.
        state = h.commit_import(raw,cards,boosted,"export.csv","",now=self.time)
        self.assertFalse(state["latest"]["changes"])
        self.assertEqual(h.read_tracked_raw().loc[0,"Contact"],"75")
        self.assertEqual(h.read_tracked_scored().loc[0,"Contact"],500)
        self.assertFalse(original["latest"]["changes"])


if __name__ == "__main__":
    unittest.main()
