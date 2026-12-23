"""Audit NDBI and BSI against independently reviewed 20 m cells by season."""

import csv
import sys
from collections import defaultdict

import numpy as np

from analysis.indices import land_signals


def evaluate(rows):
    groups = defaultdict(list)
    seen = set()
    for row in rows:
        key = row["scene"], row["cell"]
        label, season = row["label"], row["season"]
        if not all(value.strip() for value in (*key, season, row["source"])) or key in seen:
            raise ValueError("Missing provenance or repeated scene and cell")
        if label not in ("bare_soil", "built_up"):
            raise ValueError("Expected bare_soil or built_up")
        seen.add(key)
        groups[season, label].append([float(row[band]) for band in ("B04", "B02", "B08", "B11")])

    results = {}
    for group, values in sorted(groups.items()):
        bands = np.array(values, dtype="float32")
        signals = land_signals(*bands.T, np.isfinite(bands).all(axis=1))
        built, soil = signals["ndbi"] > 0, signals["bsi"] > 0
        results[group] = dict(total=len(values), usable=int(np.isfinite(signals["ndbi"]).sum()),
                              positive_ndbi=int(built.sum()), positive_bsi=int(soil.sum()),
                              both_positive=int((built & soil).sum()))
    seasons = {season for season, label in results}
    if len(seasons) < 2 or any(not results.get((season, label), {}).get("usable")
                               for season in seasons for label in ("bare_soil", "built_up")):
        raise ValueError("Need both usable reference classes in each of at least two seasons")
    return results


if __name__ == "__main__":
    with open(sys.argv[1], newline="", encoding="utf-8") as file:
        for (season, label), counts in evaluate(csv.DictReader(file)).items():
            print(season, label, counts)
