"""Read-only integration tests for Phase 3.5 dashboard queries against DuckDB."""

import unittest

from dashboard import data_access


class DashboardWarehouseQueries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data_access.check_schema()
        cls.start, cls.end = data_access.date_bounds()
        cls.filters = {"start_date": cls.start, "end_date": cls.end, "categories": [], "statuses": [], "states": []}

    def test_kpis_match_direct_warehouse_sql(self):
        dashboard_kpis = data_access.sales_kpis(self.filters)
        direct = data_access.query_df("""SELECT COUNT(DISTINCT order_id) total_orders,
            SUM(revenue) gross_revenue, SUM(revenue)/COUNT(DISTINCT order_id) average_order_value
            FROM fact_sales""").iloc[0]
        direct_review = data_access.query_df("SELECT AVG(review_score) average_review_score FROM fact_review").iloc[0]
        self.assertEqual(int(dashboard_kpis["total_orders"]), int(direct.total_orders))
        self.assertAlmostEqual(float(dashboard_kpis["gross_revenue"]), float(direct.gross_revenue), places=2)
        self.assertAlmostEqual(float(dashboard_kpis["average_order_value"]), float(direct.average_order_value), places=2)
        self.assertAlmostEqual(float(dashboard_kpis["average_review_score"]), float(direct_review.average_review_score), places=5)

    def test_fact_queries_preserve_sales_grain(self):
        before = int(data_access.query_df("SELECT COUNT(*) n FROM fact_sales").iloc[0].n)
        self.assertEqual(before, 112650)
        # Dashboard review/payment scope uses EXISTS and never joins their rows to sales rows.
        reviews = data_access.review_distribution(self.filters)
        payments = data_access.payment_methods(self.filters)
        self.assertEqual(int(reviews.review_records.sum()), 99224)
        self.assertEqual(int(payments.payment_records.sum()), 103886)
        after = int(data_access.query_df("SELECT COUNT(*) n FROM fact_sales").iloc[0].n)
        self.assertEqual(after, before)

    def test_bound_filters_return_real_subset(self):
        opts = data_access.filter_options()
        filtered = dict(self.filters)
        filtered["categories"] = [opts["categories"][0]]
        kpis = data_access.sales_kpis(filtered)
        total = data_access.sales_kpis(self.filters)
        self.assertGreater(int(kpis["sales_rows"]), 0)
        self.assertLessEqual(int(kpis["sales_rows"]), int(total["sales_rows"]))
        filtered = dict(self.filters)
        filtered["statuses"] = [opts["statuses"][0]]
        self.assertLessEqual(int(data_access.sales_kpis(filtered)["sales_rows"]), int(total["sales_rows"]))
        filtered = dict(self.filters)
        filtered["start_date"] = self.end
        filtered["end_date"] = self.end
        self.assertLessEqual(int(data_access.sales_kpis(filtered)["sales_rows"]), int(total["sales_rows"]))

    def test_unknown_geography_baseline_is_transparent(self):
        quality = data_access.quality_indicators(self.filters)
        self.assertEqual(int(quality["unknown_geo_rows"]), 112372)
        self.assertAlmostEqual(100 - quality["geography_coverage_percent"], 99.7532, places=4)

    def test_all_dashboard_analytics_queries_return_real_shapes(self):
        self.assertEqual(len(data_access.monthly_sales(self.filters)), 24)
        self.assertGreater(len(data_access.revenue_by_category(self.filters)), 0)
        self.assertGreater(len(data_access.status_distribution(self.filters)), 0)
        self.assertGreater(len(data_access.customer_insights(self.filters)), 0)
        self.assertGreater(len(data_access.seller_performance(self.filters)), 0)
        self.assertEqual(set(data_access.review_distribution(self.filters).review_score), {1, 2, 3, 4, 5})
        self.assertGreater(len(data_access.payment_methods(self.filters)), 0)
        self.assertIn("Unknown", set(data_access.geography_sales(self.filters).sales_state))


if __name__ == "__main__":
    unittest.main()
