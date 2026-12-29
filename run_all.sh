#!/usr/bin/env bash
set -euo pipefail

echo "=== 1/9 Fetching IPEDS R1 Faculty Stocks & New Hires ==="
python src/01_fetch_stocks_ipeds.py "$@"

echo "=== 2/9 Fetching IPEDS Ph.D. Graduation Pools by Discipline (CIP) ==="
python src/02_fetch_flows_ipeds_completions.py "$@"

echo "=== 3/9 Loading Wapman et al. (v2026.08) U.S. Faculty Hiring Network Census ==="
python src/03d_fetch_wapman_networks.py "$@"

echo "=== 4/9 Discovering Multi-Discipline Early-Career Cohorts via OpenAlex ==="
python src/03b_discover_cohort_openalex.py "$@"

echo "=== 5/9 Verifying Tenure-Track Assistant Professor Hires via ORCID ==="
python src/03c_verify_hires_orcid.py "$@"

echo "=== 6/9 Computing Pre-Hire Merit Metrics via OpenAlex ==="
python src/03_fetch_merit_openalex.py "$@"

echo "=== 7/9 Building 2023 Stocks vs. Flows Representation Panel ==="
python src/04_build_cohort_panel.py

echo "=== 8/9 Building Multi-Year IPEDS Panel (2016-2023) ==="
PYTHONPATH=src python src/05_fetch_multiyear_ipeds.py "$@"

echo "=== 9/9 Running Statistical Audit, Methodology Comparison & Charts ==="
python src/06_analyze_and_plot.py
python src/07_compare_replication_vs_expanded.py

echo "Full 9-step pipeline complete. Outputs written to data/processed/ and reports/."
