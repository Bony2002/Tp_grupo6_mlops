"""Pruebas de reglas de negocio: python -m unittest discover -s tests -p 'test_service.py'."""

from datetime import date, timedelta
import unittest

from app.service import (
    RecommendationRow, history_response, normalize_model,
    recommendations_response, select_date, stats_response,
)


DAY = date(2026, 12, 11)


def row(product="p1", rank=1, model="top_ctr", day=DAY, advertiser="adv1", score=0.5):
    return RecommendationRow(advertiser, model, day, product, rank, score)


class ServiceTests(unittest.TestCase):
    def test_date_policy_and_explicit_date_precedence(self):
        old = DAY-timedelta(days=3)
        self.assertEqual(select_date(DAY, None, "today", old), DAY)
        self.assertEqual(select_date(DAY, None, "latest", old), old)
        self.assertEqual(select_date(DAY, None, "latest", None), DAY)
        self.assertEqual(select_date(DAY, DAY-timedelta(days=2), "latest", old), DAY-timedelta(days=2))
        self.assertEqual(select_date(DAY, None, "latest", DAY+timedelta(days=1)), DAY)

    def test_models_are_case_insensitive_but_not_arbitrary(self):
        self.assertEqual(normalize_model("topctr"), "top_ctr")
        self.assertEqual(normalize_model("TOPPRODUCT"), "top_product")
        with self.assertRaises(ValueError):
            normalize_model("otro")

    def test_recommendations_filter_date_adv_model_and_sort_by_rank(self):
        rows = [row("p2", 2), row("p1", 1), row("old", day=DAY-timedelta(days=1)),
                row("other", advertiser="adv2"), row("product", model="top_product")]
        response = recommendations_response("adv1", "top_ctr", DAY, rows)
        self.assertEqual([p["product_id"] for p in response["recommendations"]], ["p1", "p2"])
        self.assertEqual(response["date"], DAY)

    def test_no_fallback_to_previous_date(self):
        response = recommendations_response("adv1", "top_ctr", DAY, [row(day=DAY-timedelta(days=1))])
        self.assertEqual(response["recommendations"], [])

    def test_history_exact_seven_calendar_days(self):
        rows = [row(day=DAY-timedelta(days=i)) for i in range(9)]
        rows += [row(day=DAY+timedelta(days=1)), row(advertiser="adv2")]
        response = history_response("adv1", DAY, rows)
        self.assertEqual(response["start_date"], date(2026, 12, 5))
        self.assertEqual(len(response["days"]), 7)
        self.assertEqual(response["days"][0]["date"], DAY)
        self.assertEqual(response["days"][-1]["date"], DAY-timedelta(days=6))

    def test_history_keeps_both_models_and_only_present_dates(self):
        rows = [row(), row("p2", model="top_product"), row(day=DAY-timedelta(days=3))]
        response = history_response("adv1", DAY, rows)
        self.assertEqual(len(response["days"]), 2)
        self.assertEqual([m["model"] for m in response["days"][0]["models"]], ["top_ctr", "top_product"])
        self.assertEqual(history_response("unknown", DAY, rows)["days"], [])

    def test_statistics_do_not_count_missing_model_as_zero_overlap(self):
        rows = [row("a", 1), row("b", 2), row("b", 1, "top_product"),
                row("c", 2, "top_product"), row(advertiser="adv2"),
                row(advertiser="old", day=DAY-timedelta(days=1))]
        result = stats_response(DAY, rows)
        self.assertEqual(result["advertiser_count"], 2)
        self.assertEqual(result["recommendation_count"], 5)
        self.assertEqual(result["by_model"]["top_ctr"]["advertiser_count"], 2)
        self.assertEqual(result["by_model"]["top_product"]["recommendation_count"], 2)
        self.assertEqual(len(result["model_overlap"]), 1)
        self.assertEqual(result["model_overlap"][0]["common_products"], 1)
        self.assertAlmostEqual(result["model_overlap"][0]["jaccard"], 1/3)

    def test_empty_stats_have_zero_counts(self):
        result = stats_response(DAY, [])
        self.assertEqual(result["advertiser_count"], 0)
        self.assertEqual(result["recommendation_count"], 0)
        self.assertEqual(result["model_overlap"], [])


if __name__ == "__main__":
    unittest.main()
