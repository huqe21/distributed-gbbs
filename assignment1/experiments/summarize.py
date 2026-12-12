#!/usr/bin/env python3
"""Summarize results.csv: one line per graph, aggregated over the seeds.

    python3 assignment1/experiments/summarize.py [results.csv]

Also checks every run against the message size the implementation should
report: 1 + min(64, 4 * ceil(log2 n)) bits for a priority message.
"""

import csv
import math
import os
import sys
from collections import OrderedDict


def expected_message_bits(n, m):
    if m == 0:
        return 0  # no edges, so no message is ever sent
    id_bits = max(1, (n - 1).bit_length())  # ceil(log2 n), at least 1
    return 1 + min(64, 4 * id_bits)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "results.csv")

    runs = OrderedDict()
    with open(path, newline="") as handle:
        for row in csv.DictReader(handle):
            runs.setdefault(row["graph"], []).append(row)

    header = ("graph", "n", "m", "seeds", "log2 n", "rounds mean",
              "min-max", "MIS mean", "min-max", "msg bits",
              "total bits mean", "bits/edge/round")
    print("%-20s %7s %7s %5s %6s %11s %7s %9s %13s %8s %15s %15s" % header)

    mismatches = 0
    for graph, rows in sorted(runs.items(), key=lambda kv: (int(kv[1][0]["n"]), kv[0])):
        n = int(rows[0]["n"])
        m = int(rows[0]["m"])
        rounds = [int(r["rounds"]) for r in rows]
        sizes = [int(r["mis_size"]) for r in rows]
        total = [int(r["total_bits"]) for r in rows]
        message_bits = {int(r["max_message_bits"]) for r in rows}
        edge_bits = {int(r["max_edge_bits_per_round"]) for r in rows}

        expected = expected_message_bits(n, m)
        if message_bits != {expected} or edge_bits != {expected}:
            mismatches += 1
            print("  MISMATCH %s: reported %s / %s, expected %d"
                  % (graph, sorted(message_bits), sorted(edge_bits), expected))

        # Average load of a directed edge in one round, over the whole run.
        mean_rounds = sum(rounds) / len(rounds)
        mean_total = sum(total) / len(total)
        load = mean_total / (2 * m * mean_rounds) if m > 0 else 0.0

        print("%-20s %7d %7d %5d %6.1f %11.2f %7s %9.1f %13s %8d %15.0f %15.2f" % (
            graph, n, m, len(rows), math.log2(n) if n > 1 else 0.0,
            mean_rounds, "%d-%d" % (min(rounds), max(rounds)),
            sum(sizes) / len(sizes), "%d-%d" % (min(sizes), max(sizes)),
            max(message_bits), mean_total, load))

    print()
    print("%d graphs, %d runs, message-size mismatches: %d"
          % (len(runs), sum(len(r) for r in runs.values()), mismatches))
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
