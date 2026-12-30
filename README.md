# Academic Hiring: Who Is in the Pool, and Who Gets Hired?

Debates over diversity in university hiring often rely on narrow snapshots—like looking only at the small group of candidates who landed top jobs while ignoring everyone else who graduated that year.

This repository builds a transparent, end-to-end data pipeline to check those claims against the full picture. All processed datasets (`data/processed/*.parquet`) and output figures (`reports/`) are committed directly to this repo so you can inspect the numbers or re-run the analysis immediately without scraping APIs—or pass `--force` to rebuild every file from scratch.

It combines four public data sources:
* **NCES IPEDS (2016-2023):** Federal headcounts of who currently holds faculty jobs at all 146 major U.S. research (R1) universities, who those universities hired each year, and who graduated with a Ph.D. in each field.
* **OpenAlex:** Publication, book, and citation records for 4,926 early-career researchers from top departments, strictly cut off *before* their hire date.
* **ORCID:** Self-reported employment histories used to separate verified tenure-track Assistant Professors from postdocs and visiting fellows.
* **Wapman et al. (`v2026.08`):** Network rankings showing which Ph.D. departments produce the most tenure-track hires across U.S. academia.

---

## What the Data Shows

**TL;DR:** Across 4,926 early-career candidates, verified tenure-track hires exhibit substantially higher pre-hire solo and first-author output than non-hires, while aggregate R1 hiring demographics closely track the graduating Ph.D. supply pipeline.

### 1. Current Faculty vs. New Hires vs. the Ph.D. Pipeline (2016-2023)
To understand university demographics, you have to separate **legacy faculty** (hired 15-30 years ago) from **new hires** (who can only be drawn from today's graduating Ph.D.s):

* **Legacy faculty turn over slowly:** Across all 146 R1 universities in 2023, tenured Full Professors are still **74.49% White** and **3.36% Black** (among U.S. citizens and permanent residents).
* **New hires closely match the graduating Ph.D. pool:** In 2023, R1 new instructional hires (**59.33% White, 12.01% Black, 12.36% Hispanic/Latino, 12.70% Asian**) line up almost identically with the graduating Ph.D. pool in fields like Sociology (**63.58% White, 12.00% Black, 13.26% Hispanic/Latino**) and Psychology (**62.81% White, 12.45% Black, 13.56% Hispanic/Latino**).
* **Different fields have vastly different pipelines:** You cannot compare total university hiring against a single department. Among domestic Ph.D. graduates in 2023, **Asian scholars make up 24.31% of Computer Science Ph.D.s and 17.19% of Economics Ph.D.s**, whereas **White scholars make up 80.00% of Linguistics Ph.D.s, 78.88% of Philosophy Ph.D.s, 77.04% of English Ph.D.s, and 75.36% of History Ph.D.s**.

![2023 U.S. R1 Faculty Stocks vs. New Hiring Flows vs. Discipline Ph.D. Supply](reports/fig2_stocks_vs_flows_2023.png)

![R1 Faculty Stocks vs. Hiring Flows vs. Sociology Ph.D. Supply (2016-2023)](reports/fig3_multiyear_stocks_flows_2016_2023.png)

---

### 2. What Predicts Getting Hired Across 4,926 Candidates?
Tracking **4,926 early-career researchers** across top-25 departments in 9 fields (Biology, Computer Science, Economics, History, Linguistics, Philosophy, Political Science, Psychology, and Sociology) shows why looking at the *entire* graduating cohort matters:

* **Solo and lead-authored work sets tenure-track hires apart:** Among the **311 candidates verified via ORCID as Assistant Professor hires**, pre-hire **solo-authored works** (median **2.0** vs. **1.0**, *p* < 0.0001) and **first-author works** (median **3.0** vs. **2.0**, *p* < 0.0001) are significantly higher than among the remaining **4,615** researchers in the cohort.
* **Raw citation counts are misleading across fields:** In Biology and Computer Science, graduates often spend years in postdocs racking up citations on large lab papers. In History, Philosophy, and Linguistics, graduates move directly into Assistant Professor roles with solo articles and book chapters that accumulate citations much more slowly. Pooling raw citations across all fields without adjusting for discipline norms flips the numbers upside down (median **54.0** citations for verified hires vs. **94.0** for non-hires).
* **Looking only at winners hides how the filter works:** When you drop unplaced candidates and study *only* the **311** people who already landed tenure-track jobs, the spread in pre-hire article counts shrinks (standard deviation drops from **3.87** in the full cohort to **3.20** among hires).

![Early-Career OpenAlex Cohort: Pre-Hire Output by Transition Status](reports/fig1_cohort_prehire_merit.png)

![Mean Pre-Hire Articles by Discipline & Placement Status](reports/fig4_merit_by_discipline.png)

---

### 3. Why "Hired-Only" Top-50 Studies Break Down Across Every Field
To see what happens when you follow the exact sampling design of recent commentary (dropping everyone who wasn't hired and looking *only* at candidates who already landed jobs at Top-50 departments) we can run a test across seven fields (`src/08_replicate_wsj_hired_only_by_discipline.py`):

* **Within Top-50 hires, article counts stop predicting department prestige in every field:** Among scholars who already cleared the Top-50 hiring bar, the correlation (*ρ*) between pre-hire articles and hiring department prestige is indistinguishable from zero across **Sociology & Political Science** (*ρ* = +0.012, *p* = 0.92), **Biology** (*ρ* = -0.024, *p* = 0.81), **Philosophy** (*ρ* = -0.028, *p* = 0.82), **History** (*ρ* = -0.114, *p* = 0.39), **Linguistics** (*ρ* = +0.131, *p* = 0.34), and **Computer Science** (*ρ* = -0.172, *p* = 0.19).
* **In Economics, published articles actually point in the negative direction:** Among Top-50 Economics hires (`n = 64`), *more* published journal articles correlate with *lower*-prestige placements (*ρ* = -0.267, *p* = 0.033)—because top Economics graduates go directly on the market with unpublished job-market working papers, whereas candidates who spend extra years in pre-docs or visiting roles accumulate more published articles before landing at lower-ranked departments.

![Hired-Only Top-50 Sample: Pre-Hire Output vs. Placement Prestige Across 7 Fields](reports/fig5_hired_only_top50_rho.png)

> **How to read this chart:** Every person in this chart already landed a Top-50 job. Bars pointing **right (+)** mean more pre-hire publications corresponded to landing at a more prestigious department (closer to Rank #1); bars near **0.0** mean publication counts did not separate Rank #5 from Rank #40. Across the *full* graduating pool (`n = 4,926`, Figure 1), solo and first-author publications strongly separate who gets hired from who doesn't. Once you throw away everyone who wasn't hired and look only at Top-50 winners, range restriction flattens that relationship across every discipline—creating the false impression that research output doesn't drive hiring.

---

### 4. Do Ph.D. Cohorts With Higher Minority Shares Get Hired at Different Rates?
Because public IPEDS files do not release individual names, we cannot merge race onto individual OpenAlex profiles. However, we can match all **top 53 Ph.D.-granting universities** (`n = 3,911` candidates) to their exact **2019-2023 self-reported IPEDS Ph.D. graduation demographics** (`src/09_join_cohort_ipeds_demographics.py`) to test whether departments graduating higher shares of underrepresented minority (Black, Hispanic/Latino, Native American, and Pacific Islander) Ph.D.s had different tenure-track placement rates:

* **No statistically significant difference in any field:** Across all seven disciplines, the correlation (*ρ*) between a department's underrepresented minority Ph.D. share and its verified tenure-track placement rate is statistically indistinguishable from zero (*p* = 0.16 to 0.92).
* **Placement rates look similar across above- and below-median cohorts:** In **Sociology & Political Science** (`n = 510`), placement rates are **7.3%** for above-median URM departments vs. **8.4%** for below-median departments (*p* = 0.49). In **Linguistics** (`n = 710`), they are **7.7%** vs. **7.4%** (*p* = 0.73), and in **Biology** (`n = 561`), **3.1%** vs. **1.9%** (*p* = 0.92).
* **Pre-hire article counts are also flat across cohorts:** Department URM graduation shares show no significant correlation with pre-hire article output in any discipline (*p* = 0.07 to 0.75).

![Tenure-Track Placement Rate by Ph.D. Department URM Share](reports/fig6_cohort_urm_placement.png)

---

## Limitations & Caveats

* **Individual race and ethnicity are not tracked in OpenAlex, ORCID, or Wapman et al.:** Unlike the *WSJ* opinion piece—where the authors manually coded perceived race and gender from faculty photos, bios, and names—none of the public bibliometric or employment databases used here record individual race. Rather than guessing candidate demographics using error-prone name-classification algorithms, this pipeline relies exclusively on **self-reported federal IPEDS filings** for aggregate demographic comparisons (Section 1) and uses individual-level records to test how hired-only sample selection distorts research-output metrics across disciplines (Sections 2-4). Public IPEDS files report aggregated headcounts by university, rank, and field rather than individual names (due to federal statistical privacy rules), so IPEDS demographics cannot be directly merged onto individual OpenAlex or ORCID profiles.
* **IPEDS faculty counts are institution-wide, not department-specific:** NCES reports Ph.D. graduations (`C_A`) by exact 6-digit academic field, but reports faculty stocks (`S_IS`) and new hires (`S_NH`) by university and rank without breaking them down by department. Comparing R1-wide new hires against individual Ph.D. fields shows how discipline mix affects aggregate demographics, not exact department-by-department hire rates.
* **No internal applicant or shortlist records:** Public datasets capture who graduated and who got hired, not who applied, made interview shortlists, or turned down offers.
* **ORCID coverage is voluntary:** Only a subset of early-career scholars maintain up-to-date ORCID employment profiles (`311` verified Assistant Professor hires out of `4,926` discovered candidates), so scholars without ORCID entries are grouped in the comparison baseline even if some also took tenure-track jobs.
* **Bibliometrics do not capture the full hiring file:** Pre-hire publications, books, and citations omit teaching evaluations, dissertation quality, recommendation letters, and specific subfield openings (such as searches targeting particular methods or areas).

## How to Run It Yourself

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Fast mode: uses the pre-built Parquet files in data/processed/ (finishes in ~3 seconds)
chmod +x run_all.sh
./run_all.sh

# Full rebuild from scratch (optional: add a free OpenAlex API key from openalex.org)
export OPENALEX_API_KEY="your_key_here"
./run_all.sh --force
```

## What Each Script Does

| Step | Script | What It Does |
| :--- | :--- | :--- |
| `1/10` | `src/01_fetch_stocks_ipeds.py` | Downloads federal IPEDS faculty headcounts (`S_IS`), new hires (`S_NH`), and university directories (`HD`). |
| `2/10` | `src/02_fetch_flows_ipeds_completions.py` | Pulls Ph.D. graduation counts (`awlevel == 17`) across 10 fields by race and citizenship. |
| `3/10` | `src/03d_fetch_wapman_networks.py` | Loads Wapman et al. (`v2026.08`) faculty hiring network rankings to identify top Ph.D.-producing departments. |
| `4/10` | `src/03b_discover_cohort_openalex.py` | Finds early-career researchers across the top 25 departments in each field using OpenAlex. |
| `5/10` | `src/03c_verify_hires_orcid.py` | Checks ORCID employment profiles to confirm who actually started a tenure-track Assistant Professor job and when. |
| `6/10` | `src/03_fetch_merit_openalex.py` | Counts pre-hire articles, books, solo works, lead-author works, and citations strictly *before* each person's hire year. |
| `7/10` | `src/04_build_cohort_panel.py` | Compares 2023 R1 faculty headcounts, new hires, and Ph.D. graduation pools side by side. |
| `8/10` | `src/05_fetch_multiyear_ipeds.py` | Tracks those same R1 hiring and Ph.D. supply trends year by year from 2016 to 2023. |
| `9/10` | `src/08_replicate_wsj_hired_only_by_discipline.py` & `src/09_join_cohort_ipeds_demographics.py` | Tests the hired-only Top-50 design across 7 fields and matches 53/53 universities to 2019-2023 IPEDS department Ph.D. demographics. |
| `10/10` | `src/07_compare_replication_vs_expanded.py` & `src/06_analyze_and_plot.py` | Runs the statistical audits, collider-bias comparisons, and saves all tables and PNG charts (`fig1`-`fig6`) to `reports/`. |

## License

* **Code (`src/`, `run_all.sh`):** Licensed under the [MIT License](LICENSE).
* **Processed Datasets & Figures (`data/processed/`, `reports/`):** Licensed under [CC BY 4.0](https://creativecommons.org) (derived from public NCES IPEDS, OpenAlex, ORCID, and Wapman et al. data).
