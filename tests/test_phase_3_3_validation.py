"""Validation tests against the real Phase 3.3 outputs and source files.

These are data-integrity tests, not fixture-based tests: they create no mock
data and write no files.
"""

import csv
import json
from pathlib import Path
import unittest

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]


def latest_manifest_path() -> Path:
    candidates = list((ROOT / "data" / "staging").glob("phase_3_3_*/transformation_manifest.json"))
    if not candidates:
        raise FileNotFoundError("Run python -m src.etl.run_etl before these output validation tests.")
    return max(candidates, key=lambda path: path.stat().st_mtime)


def count_csv_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        next(reader, None)
        return sum(1 for _ in reader)


class Phase33OutputValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest_path = latest_manifest_path()
        cls.manifest = json.loads(cls.manifest_path.read_text(encoding="utf-8"))
        cls.outputs = {item["source_name"]: ROOT / item["output_path"] for item in cls.manifest["outputs"]}

    def test_all_outputs_reconcile_to_source_rows(self) -> None:
        self.assertEqual(self.manifest["status"], "success")
        self.assertTrue(self.manifest["validation"]["passed"])
        self.assertEqual(self.manifest["checks"]["rows_dropped"], 0)
        for item in self.manifest["outputs"]:
            output = ROOT / item["output_path"]
            self.assertTrue(output.is_file(), item["output_path"])
            self.assertEqual(count_csv_rows(output), item["source_row_count"], item["source_name"])

    def test_item_and_payment_candidate_grains_remain_unique(self) -> None:
        items = pd.read_csv(self.outputs["olist_order_items_dataset.csv"], usecols=["order_id", "order_item_id"], dtype="string")
        payments = pd.read_csv(self.outputs["olist_order_payments_dataset.csv"], usecols=["order_id", "payment_sequential"], dtype="string")
        self.assertFalse(items.duplicated(["order_id", "order_item_id"]).any())
        self.assertFalse(payments.duplicated(["order_id", "payment_sequential"]).any())
        self.assertNotIn("fact_sales", self.outputs)

    def test_review_rows_and_missing_comments_are_preserved(self) -> None:
        raw = pd.read_csv(ROOT / "data/raw/olist_order_reviews_dataset.csv", usecols=["review_comment_title", "review_comment_message"], dtype="string")
        out = pd.read_csv(self.outputs["olist_order_reviews_dataset.csv"], usecols=["review_comment_title", "review_comment_message"], dtype="string")
        self.assertEqual(len(raw), len(out))
        self.assertEqual(int(raw["review_comment_title"].isna().sum()), int(out["review_comment_title"].isna().sum()))
        self.assertEqual(int(raw["review_comment_message"].isna().sum()), int(out["review_comment_message"].isna().sum()))

    def test_postal_prefix_text_is_preserved(self) -> None:
        for filename, column in (
            ("olist_customers_dataset.csv", "customer_zip_code_prefix"),
            ("olist_sellers_dataset.csv", "seller_zip_code_prefix"),
        ):
            raw = pd.read_csv(ROOT / "data/raw" / filename, usecols=[column], dtype={column: "string"}, encoding="utf-8-sig")
            out = pd.read_csv(self.outputs[filename], usecols=[column], dtype={column: "string"}, encoding="utf-8-sig")
            self.assertTrue(raw[column].equals(out[column]), filename)

    def test_holiday_coverage_is_limited_to_2018(self) -> None:
        holidays = pd.read_csv(self.outputs["Nager.Date public holidays 2018"], dtype={"date": "string", "countryCode": "string"})
        self.assertEqual(len(holidays), 14)
        self.assertTrue(holidays["date"].str.startswith("2018-").all())
        self.assertTrue((holidays["countryCode"] == "BR").all())
        self.assertEqual(set(holidays["coverage_year"]), {2018})

    def test_ibge_remains_state_level_and_unjoined(self) -> None:
        ibge = pd.read_csv(self.outputs["IBGE SIDRA population 2018 state-level"], dtype="string")
        self.assertEqual(len(ibge), 27)
        self.assertEqual(set(ibge["reference_year"]), {"2018"})
        self.assertEqual(set(ibge["variable_code"]), {"9324"})
        self.assertEqual(set(ibge["geography_scope"]), {"state_level_only"})

    def test_known_chronology_anomalies_are_in_report_and_quarantine(self) -> None:
        quality_path = ROOT / self.manifest["data_quality_report_path"]
        quality = pd.read_csv(quality_path)
        metrics = dict(zip(quality["metric"], quality["count"]))
        self.assertEqual(int(metrics["chronology:order_delivered_carrier_date_before_order_purchase_timestamp"]), 166)
        self.assertEqual(int(metrics["chronology:order_delivered_customer_date_before_order_delivered_carrier_date"]), 23)
        quarantine_path = ROOT / self.manifest["quarantine"]["path"]
        quarantine = pd.read_csv(quarantine_path, dtype="string")
        self.assertTrue((quarantine["reason"] == "invalid_timestamp_sequence").any())

    def test_geolocation_ambiguity_is_not_randomly_resolved(self) -> None:
        geo = pd.read_csv(self.outputs["olist_geolocation_dataset.csv"], dtype={"geolocation_zip_code_prefix": "string"})
        self.assertEqual(len(geo), 1_000_163)
        ambiguous = geo["geography_resolution_status"] == "unknown_ambiguous_prefix"
        self.assertTrue(geo.loc[ambiguous, ["resolved_latitude", "resolved_longitude", "resolved_city", "resolved_state"]].isna().all().all())


if __name__ == "__main__":
    unittest.main()

