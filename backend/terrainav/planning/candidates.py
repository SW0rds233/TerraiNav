"""Select observed grid members without interpolation, routing or rendering."""

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage


def _representatives(matrix, points, distance, limit):
    if len(points) < 2:
        yield from points
        return

    labels = fcluster(linkage(points, method="single"), t=distance, criterion="distance")
    for label in np.unique(labels):
        members = points[labels == label]
        if len(members) <= 3:
            # A centroid may be unobserved. Break equal distances by score, then row order.
            center = members.mean(axis=0)
            yield min(members, key=lambda p: (np.sum((p - center) ** 2), -matrix[tuple(p)]))
        else:
            scores = matrix[members[:, 0], members[:, 1]]
            yield from members[np.argsort(-scores, kind="stable")[:limit]]


def select_candidates(matrix, quantile=0.65, cluster_threshold=1.4, max_points_per_cluster=3,
                      *, minimum=None):
    """The map supplies its profile minimum. Legacy uploads have no absolute floor."""
    matrix = np.asarray(matrix, dtype=float)
    eligible = np.isfinite(matrix)
    if minimum is not None:
        eligible &= matrix >= minimum
    if not eligible.any():
        return {}

    cutoff = np.quantile(matrix[eligible], quantile)
    winners = np.argwhere(eligible & (matrix >= cutoff))
    selected = _representatives(matrix, winners, cluster_threshold, max_points_per_cluster)
    # A single quantile winner must not suppress other high scores.
    mandatory = np.argwhere(eligible & (matrix >= 70))
    reasons = {(int(r), int(c)): "representative" for r, c in selected}
    for r, c in mandatory:
        reasons.setdefault((int(r), int(c)), "high_score")
    return reasons


def detect_keypoints(matrix, quantile=0.65, cluster_threshold=1.4, max_points_per_cluster=3,
                     *, minimum=None):
    """Coordinate-only interface used by PathPlanner and the legacy CLI."""
    return list(select_candidates(matrix, quantile, cluster_threshold, max_points_per_cluster,
                                  minimum=minimum))
