from unittest import TestCase

from experiments.baselines import Score, evaluate


class EvaluationTests(TestCase):
    def test_same_number_of_groups_can_hide_a_merge_and_split(self):
        score = evaluate("AAAB", "1122")
        self.assertEqual(score, Score(groups=2, correct=1, joined_in_error=1, missed=2))
        self.assertAlmostEqual(score.f1, 0.4)

    def test_cluster_names_are_irrelevant(self):
        self.assertEqual(evaluate("AABB", "9922").f1, 1)

    def test_missing_predictions_cannot_inflate_score(self):
        with self.assertRaises(ValueError):
            evaluate("ABC", "12")
