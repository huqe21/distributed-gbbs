#!/usr/bin/env python3
"""Independent cross-check of the C++ implementation (test oracle only).

Replays the randomized MIS process centrally in Python, with the same
generator, seeding, priority width and tie-breaking rule as algorithm.h, and
compares MIS size, round count and total payload bits with every row of
results.csv. The numbers must agree exactly.

    python3 assignment1/experiments/reference.py [results.csv]

Needs numpy. The generator is the one of the C++ standard library
(std::mt19937_64 seeded with std::seed_seq{seed, id}); both are specified
exactly by the C++ standard, so they can be recomputed here.

As a by-product it reports which fraction of the remaining edges disappears
in each phase, to compare with Lemma 4.3 of the lecture notes (at least half
in expectation).

This is not the assignment solution: it sees the whole graph at once. It
exists only to test the distributed implementation against a second,
differently structured program.
"""

import csv
import os
import sys
from collections import OrderedDict

import numpy as np

# Random numbers prepared per vertex. A run needs one per phase.
DRAWS = 64

# Vertices handled at once when the generators are seeded (limits memory).
CHUNK = 8192


def seed_seq_words(seed, ids):
    """std::seed_seq{seed, id}.generate() of 624 32-bit words, for all ids.

    Follows [rand.util.seedseq] of the C++ standard. Returns an array of
    shape (624, len(ids)); column j belongs to ids[j].
    """
    u32 = np.uint32
    n, s = 624, 2              # words to produce, length of {seed, id}
    t = 11                     # fixed by the standard for n >= 623
    p = (n - t) // 2
    q = p + t
    values = [np.full(len(ids), seed, dtype=u32), ids.astype(u32)]

    b = np.full((n, len(ids)), 0x8B8B8B8B, dtype=u32)

    for k in range(n):
        x = b[k % n] ^ b[(k + p) % n] ^ b[(k - 1) % n]
        r1 = (x ^ (x >> u32(27))) * u32(1664525)
        if k == 0:
            r2 = r1 + u32(s)
        elif k <= s:
            r2 = r1 + u32(k % n) + values[k - 1]
        else:
            r2 = r1 + u32(k % n)
        b[(k + p) % n] += r1
        b[(k + q) % n] += r2
        b[k % n] = r2

    for k in range(n, 2 * n):
        x = b[k % n] + b[(k + p) % n] + b[(k - 1) % n]
        r3 = (x ^ (x >> u32(27))) * u32(1566083941)
        r4 = r3 - u32(k % n)
        b[(k + p) % n] ^= r3
        b[(k + q) % n] ^= r4
        b[k % n] = r4

    return b


def random_numbers(seed, n):
    """out[i][v] = i-th output of std::mt19937_64 seeded for vertex v.

    Follows [rand.eng.mers] of the C++ standard. Only the first DRAWS outputs
    are computed; for those, one step of the recurrence on the seeded state
    is enough (valid for the first 156 outputs).
    """
    u64 = np.uint64
    upper = u64(0xFFFFFFFF80000000)
    lower = u64(0x000000007FFFFFFF)
    out = np.empty((DRAWS, n), dtype=u64)

    for start in range(0, n, CHUNK):
        stop = min(n, start + CHUNK)
        words = seed_seq_words(seed, np.arange(start, stop)).astype(u64)

        # Two 32-bit words form one 64-bit state word, low half first.
        state = words[0::2] | (words[1::2] << u64(32))

        y = (state[0:DRAWS] & upper) | (state[1:DRAWS + 1] & lower)
        x = state[156:156 + DRAWS] ^ (y >> u64(1))
        x ^= np.where(y & u64(1), u64(0xB5026F5AA96619E9), u64(0))

        # Tempering.
        x ^= (x >> u64(29)) & u64(0x5555555555555555)
        x ^= (x << u64(17)) & u64(0x71D67FFFEDA60000)
        x ^= (x << u64(37)) & u64(0xFFF7EEE000000000)
        x ^= x >> u64(43)

        out[:, start:stop] = x

    return out


def priority_bits(n):
    id_bits = max(1, (n - 1).bit_length())
    return min(64, 4 * id_bits)


def read_graph(file_path):
    with open(file_path) as handle:
        tokens = handle.read().split()
    assert tokens[0] == "AdjacencyGraph"
    n, m = int(tokens[1]), int(tokens[2])
    offsets = [int(t) for t in tokens[3:3 + n]] + [m]
    targets = [int(t) for t in tokens[3 + n:3 + n + m]]
    return [targets[offsets[v]:offsets[v + 1]] for v in range(n)]


def simulate(adjacency, seed):
    """Returns (mis_size, rounds, total_bits, edges at the start of each phase)."""
    n = len(adjacency)
    shift = 64 - priority_bits(n)
    priority_message = 1 + priority_bits(n)

    numbers = random_numbers(seed, n)
    priority = [0] * n
    active = [True] * n
    remaining = n

    mis_size = rounds = total_bits = phase = 0
    edges_per_phase = []
    winners = []

    while remaining > 0:
        # ANNOUNCE round: neighbors of last phase's winners drop out.
        rounds += 1
        for w in winners:
            for u in adjacency[w]:
                if active[u]:
                    active[u] = False
                    remaining -= 1
        if remaining == 0:
            break

        vertices = [v for v in range(n) if active[v]]
        edges_per_phase.append(
            sum(1 for v in vertices for u in adjacency[v] if active[u]) // 2)

        # A vertex that is still active has drawn once in every phase so
        # far, so all of them use output number `phase` of their generator.
        assert phase < DRAWS, "increase DRAWS"
        drawn = (numbers[phase] >> np.uint64(shift)).tolist()
        phase += 1

        for v in vertices:
            priority[v] = drawn[v]
            total_bits += len(adjacency[v]) * priority_message

        # DECIDE round: local minima of (priority, id) join and notify.
        rounds += 1
        winners = []
        for v in vertices:
            key = (priority[v], v)
            if all((priority[u], u) > key for u in adjacency[v] if active[u]):
                winners.append(v)
        for w in winners:
            active[w] = False
            remaining -= 1
            total_bits += len(adjacency[w])
        mis_size += len(winners)

    return mis_size, rounds, total_bits, edges_per_phase


def find_graph(name, here):
    repo = os.path.dirname(os.path.dirname(here))
    for directory in (os.path.join(here, "graphs"),
                      os.path.join(repo, "assignment1", "test_graphs"),
                      os.path.join(repo, "inputs")):
        candidate = os.path.join(directory, name)
        if os.path.isfile(candidate):
            return candidate
    return None


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "results.csv")

    rows = OrderedDict()
    with open(path, newline="") as handle:
        for row in csv.DictReader(handle):
            rows.setdefault(row["graph"], []).append(row)

    checked = mismatches = 0
    skipped = []

    print("%-20s %5s  %s" % ("graph", "runs",
                             "mean fraction of edges removed in phase 1, 2, ..."))

    for name, graph_rows in rows.items():
        file_path = find_graph(name, here)
        if file_path is None:
            skipped.append(name)
            continue

        adjacency = read_graph(file_path)
        removed = []  # removed[i] = list of fractions observed in phase i + 1

        for row in graph_rows:
            mis_size, rounds, total_bits, edges = simulate(adjacency, int(row["seed"]))
            checked += 1

            expected = (int(row["mis_size"]), int(row["rounds"]), int(row["total_bits"]))
            if (mis_size, rounds, total_bits) != expected:
                mismatches += 1
                print("  MISMATCH %s seed=%s: reference %s, C++ %s"
                      % (name, row["seed"], (mis_size, rounds, total_bits), expected))

            edges.append(0)
            for i in range(len(edges) - 1):
                if edges[i] > 0:
                    while len(removed) <= i:
                        removed.append([])
                    removed[i].append(1.0 - edges[i + 1] / edges[i])

        fractions = " ".join("%.2f" % (sum(f) / len(f)) for f in removed)
        print("%-20s %5d  %s" % (name, len(graph_rows), fractions or "-"))

    print()
    print("%d runs cross-checked, mismatches: %d" % (checked, mismatches))
    if skipped:
        print("skipped (graph file not found): %s" % ", ".join(skipped))
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
