#!/usr/bin/env python3
"""Generate the experiment graphs for Assignment 1 (randomized MIS).

Writes simple undirected graphs (no self-loops, no parallel edges) in the
symmetric GBBS "AdjacencyGraph" text format, i.e. every undirected edge is
stored in both directions.

    python3 assignment1/experiments/gen_graphs.py                # standard set
    python3 assignment1/experiments/gen_graphs.py --set large    # n = 10^6

The random families use a SplitMix64 generator implemented below, seeded with
a fixed constant per graph. The output therefore does not depend on the Python
version, and anyone can regenerate exactly the same files.
"""

import argparse
import os

MASK64 = (1 << 64) - 1


class SplitMix64:
    """Small deterministic PRNG, independent of Python's random module."""

    def __init__(self, seed):
        self.state = seed & MASK64

    def next(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        return z ^ (z >> 31)

    def below(self, bound):
        """Uniform integer in [0, bound), by rejection sampling."""
        limit = MASK64 - ((MASK64 + 1) % bound)
        while True:
            value = self.next()
            if value <= limit:
                return value % bound


# ------------------------------------------------------------
# Graph families. Each returns (n, list of undirected edges).
# ------------------------------------------------------------

def empty(n):
    return n, []


def path(n):
    return n, [(i, i + 1) for i in range(n - 1)]


def cycle(n):
    return n, [(i, (i + 1) % n) for i in range(n)]


def star(n):
    return n, [(0, i) for i in range(1, n)]


def complete(n):
    return n, [(i, j) for i in range(n) for j in range(i + 1, n)]


def complete_bipartite(a, b):
    return a + b, [(i, a + j) for i in range(a) for j in range(b)]


def grid(rows, cols):
    edges = []
    for r in range(rows):
        for c in range(cols):
            v = r * cols + c
            if c + 1 < cols:
                edges.append((v, v + 1))
            if r + 1 < rows:
                edges.append((v, v + cols))
    return rows * cols, edges


def random_gnm(n, average_degree, seed):
    """Uniform random graph with n * average_degree / 2 distinct edges."""
    rng = SplitMix64(seed)
    target = n * average_degree // 2
    chosen = set()
    while len(chosen) < target:
        u = rng.below(n)
        v = rng.below(n)
        if u == v:
            continue
        if u > v:
            u, v = v, u
        chosen.add(u * n + v)
    return n, [(key // n, key % n) for key in chosen]


def barabasi_albert(n, attach, seed):
    """Preferential attachment: each new vertex links to `attach` old ones."""
    rng = SplitMix64(seed)
    edges = []
    # Every vertex appears in `endpoints` once per incident edge, so a uniform
    # pick from the list is a degree-proportional pick of a vertex.
    endpoints = []
    for u in range(attach + 1):
        for v in range(u + 1, attach + 1):
            edges.append((u, v))
            endpoints += [u, v]
    for v in range(attach + 1, n):
        targets = set()
        while len(targets) < attach:
            targets.add(endpoints[rng.below(len(endpoints))])
        for u in sorted(targets):
            edges.append((u, v))
            endpoints += [u, v]
    return n, edges


def disjoint_union(*graphs):
    total, edges = 0, []
    for n, graph_edges in graphs:
        edges += [(u + total, v + total) for u, v in graph_edges]
        total += n
    return total, edges


# ------------------------------------------------------------
# Output
# ------------------------------------------------------------

def write_adjacency_graph(file_path, n, edges):
    adjacency = [[] for _ in range(n)]
    seen = set()
    for u, v in edges:
        if u == v:
            raise ValueError("self-loop at vertex %d" % u)
        key = (u, v) if u < v else (v, u)
        if key in seen:
            raise ValueError("parallel edge %d-%d" % key)
        seen.add(key)
        adjacency[u].append(v)
        adjacency[v].append(u)

    with open(file_path, "w") as out:
        out.write("AdjacencyGraph\n%d\n%d\n" % (n, 2 * len(edges)))
        offset = 0
        offsets = []
        for neighbors in adjacency:
            offsets.append(offset)
            offset += len(neighbors)
        out.write("".join("%d\n" % o for o in offsets))
        for neighbors in adjacency:
            neighbors.sort()
            out.write("".join("%d\n" % u for u in neighbors))


def standard_set():
    # Name -> function building (n, edges), so graphs are built one at a time.
    graphs = {
        # Corner cases.
        "single_1": lambda: empty(1),
        "isolated_2": lambda: empty(2),
        "mixed_components": lambda: disjoint_union(
            empty(3), path(2), cycle(3), star(6), complete(5), path(7)),
        # Structured families.
        "path_1000": lambda: path(1000),
        "path_10000": lambda: path(10000),
        "path_100000": lambda: path(100000),
        "cycle_1001": lambda: cycle(1001),
        "cycle_100000": lambda: cycle(100000),
        "grid_32x32": lambda: grid(32, 32),
        "grid_100x100": lambda: grid(100, 100),
        "grid_316x316": lambda: grid(316, 316),
        "star_1000": lambda: star(1000),
        "star_10000": lambda: star(10000),
        "complete_200": lambda: complete(200),
        "complete_1000": lambda: complete(1000),
        "bipartite_500_500": lambda: complete_bipartite(500, 500),
        # Random families (fixed generator seeds).
        "gnm_1000_d10": lambda: random_gnm(1000, 10, seed=1001),
        "gnm_10000_d10": lambda: random_gnm(10000, 10, seed=1002),
        "gnm_100000_d10": lambda: random_gnm(100000, 10, seed=1003),
        "gnm_10000_d100": lambda: random_gnm(10000, 100, seed=1004),
        "ba_1000_m5": lambda: barabasi_albert(1000, 5, seed=2001),
        "ba_10000_m5": lambda: barabasi_albert(10000, 5, seed=2002),
        "ba_100000_m5": lambda: barabasi_albert(100000, 5, seed=2003),
    }
    return graphs


def large_set():
    return {
        "gnm_1000000_d10": lambda: random_gnm(1000000, 10, seed=1005),
        "grid_1000x1000": lambda: grid(1000, 1000),
    }


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default=os.path.join(here, "graphs"),
                        help="output directory (default: %(default)s)")
    parser.add_argument("--set", choices=["standard", "large", "all"],
                        default="standard",
                        help="which graphs to generate; 'large' are the two "
                             "graphs with n = 10^6 (default: %(default)s)")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)

    graphs = {}
    if args.set in ("standard", "all"):
        graphs.update(standard_set())
    if args.set in ("large", "all"):
        graphs.update(large_set())

    for name, build in graphs.items():
        n, edges = build()
        write_adjacency_graph(os.path.join(args.out, name), n, edges)
        print("%-22s n=%-8d undirected edges=%d" % (name, n, len(edges)))


if __name__ == "__main__":
    main()
