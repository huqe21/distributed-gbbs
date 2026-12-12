#!/usr/bin/env bash
#
# Assignment 1: experiment runner for the randomized MIS.
#
# Runs the MIS binary on every provided and generated graph with several
# seeds and writes one CSV row per run.
#
# Usage, from the repository root:
#
#   python3 assignment1/experiments/gen_graphs.py     # once
#   bazel build //assignment1:mis
#   ./assignment1/experiments/run_experiments.sh
#
# With arguments, only the given graph files are run, for example the large
# set, which is generated outside the repository:
#
#   python3 assignment1/experiments/gen_graphs.py --set large --out /tmp/large
#   OUT=assignment1/experiments/results_large.csv SEEDS="1 2 3" \
#       ./assignment1/experiments/run_experiments.sh /tmp/large/*
#
# Optional environment variables:
#   SEEDS   space-separated list of seeds   (default: 1 to 10)
#   OUT     output file                     (default: results.csv next to
#                                            this script)
#
# Every run uses "-rounds 1", so GBBS executes the algorithm once instead of
# three times. The script stops at the first run that fails verification.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

EXECUTABLE="$REPO_ROOT/bazel-bin/assignment1/mis"
SEEDS="${SEEDS:-1 2 3 4 5 6 7 8 9 10}"
OUT="${OUT:-$SCRIPT_DIR/results.csv}"

if [[ ! -x "$EXECUTABLE" ]]; then
    echo "[ERROR] Executable not found: $EXECUTABLE" >&2
    echo "        Run: bazel build //assignment1:mis" >&2
    exit 1
fi

shopt -s nullglob

if [[ $# -gt 0 ]]; then
    graphs=("$@")
else
    graphs=(
        "$REPO_ROOT"/assignment1/test_graphs/*
        "$REPO_ROOT"/inputs/rMatGraph_J_5_100
        "$SCRIPT_DIR"/graphs/*
    )
fi

# Extracts the number that follows "<label>:" in the program output.
field() {
    sed -n "s/^ *$1: \([0-9][0-9]*\).*/\1/p" <<<"$output" | head -n 1
}

echo "graph,n,m,seed,mis_size,rounds,max_message_bits,max_edge_bits_per_round,total_bits" >"$OUT"

for graph in "${graphs[@]}"; do

    [[ -f "$graph" ]] || continue

    name="$(basename "$graph")"

    # AdjacencyGraph header: line 2 is n, line 3 the number of directed
    # edges, i.e. twice the number of undirected edges m.
    n="$(sed -n 2p "$graph")"
    directed_edges="$(sed -n 3p "$graph")"
    m=$((directed_edges / 2))

    for seed in $SEEDS; do

        output="$(MIS_SEED="$seed" "$EXECUTABLE" -s -rounds 1 "$graph" 2>&1)"
        exit_code=$?

        if [[ $exit_code -ne 0 ]] ||
           ! grep -q "MIS verification passed!" <<<"$output" ||
           [[ "$(field "MIS seed")" != "$seed" ]]; then

            echo "[FAIL] $name seed=$seed exit code=$exit_code" >&2
            echo "$output" >&2
            exit 1
        fi

        echo "$name,$n,$m,$seed,$(field "MIS size"),$(field "Communication rounds"),$(field "Maximum message size"),$(field "Maximum bits per directed edge per round"),$(field "Total communication")" >>"$OUT"
    done

    echo "[done] $name (n=$n, m=$m)"

done

echo
echo "Wrote $(($(wc -l <"$OUT") - 1)) runs to $OUT"
