"""Formal map candidates and the legacy upload selector share high-score retention."""
import unittest

import numpy as np

from terrainav.planning.candidates import detect_keypoints, select_candidates


class CandidateSelection(unittest.TestCase):
    def test_high_scores_survive_a_single_quantile_winner(self):
        for row in ([70, 100], [80, 100], [50, 80, 100], [70, np.nan, 100]):
            with self.subTest(row=row):
                chosen = detect_keypoints(np.array([row]))
                self.assertCountEqual(chosen, [(0, i) for i, value in enumerate(row) if value >= 70])

    def test_reason_distinguishes_a_representative_from_a_mandatory_addition(self):
        self.assertEqual(select_candidates([[70, 100]], minimum=50),
                         {(0, 1): "representative", (0, 0): "high_score"})

    def test_map_cutoff_does_not_change_legacy_uploads(self):
        row = np.array([[np.nan, 45, np.inf]])
        self.assertEqual(detect_keypoints(row, minimum=50), [])
        self.assertEqual(detect_keypoints(row), [(0, 1)])
        self.assertEqual(detect_keypoints([[50]], minimum=50), [(0, 0)])

    def test_cluster_ties_are_stable_and_never_emit_a_hole_or_duplicate(self):
        tied = [[80, 80, np.nan, 80, 80, 80, 80]]
        self.assertCountEqual(detect_keypoints(tied), [(0, i) for i in (0, 1, 3, 4, 5, 6)])
        self.assertEqual(detect_keypoints([[55, 55, 55, 55]]), [(0, 0), (0, 1), (0, 2)])
        self.assertEqual(detect_keypoints([[np.nan]]), [])
