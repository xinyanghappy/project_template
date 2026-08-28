# README for "YOUR PAPER TITLE HERE" (Author A, Author B)

> **How to use this file.** This is a replication-package README in the
> format published by the [Social Science Data Editors][ssde], the
> template used by the AEA journals, Econometrica, the *Review of
> Economic Studies*, and the *Review of Financial Studies*, among others.
> Journals in accounting do not currently ask for it; journals in finance
> and economics increasingly do, and a replicator benefits either way.
>
> Sections below are pre-filled for the pipeline this template ships
> with. Anything in **`<!-- FILL IN -->`** is something only you can
> answer. Delete these instruction blockquotes before you submit, rename
> the file to `README.md` inside the replication package, and include a
> PDF rendering alongside the Markdown — several journals require both.
>
> The canonical template and its guidance live at
> <https://social-science-data-editors.github.io/template_README/>.

[ssde]: https://social-science-data-editors.github.io/template_README/

## Overview

The code in this replication package constructs the analysis sample from
Compustat, CRSP, and the CRSP/Compustat Merged link table, all accessed
through Wharton Research Data Services (WRDS), and produces every table
and figure in the paper. <!-- FILL IN: how many tables and figures -->

A single master script runs everything end to end:

- R: `src/run-all.R`
- Python: `src/run-all.py`

The replicator should expect the full pipeline to run in roughly
<!-- FILL IN: wall-clock time; the download step dominates and depends on
your connection to WRDS -->.

## Data Availability and Provenance Statements

### Statement about Rights

- [ ] I certify that the author(s) of the manuscript have legitimate
      access to and permission to use the data used in this manuscript.
- [ ] I certify that the author(s) of the manuscript have documented
      permission to redistribute/publish the data contained within this
      replication package.

> The second box will normally be **unchecked** for a WRDS-based project.
> Compustat and CRSP are licensed, and the licence does not permit
> redistribution. That is the whole reason this package ships identifiers
> and code rather than data.

### Summary of Availability

- [ ] All data **are** publicly available.
- [x] Some data **cannot be made** publicly available.
- [ ] **No data can be made** publicly available.

The data underlying this study are licensed from S&P Global (Compustat)
and CRSP through WRDS and cannot be redistributed. Any researcher at a
subscribing institution can reconstruct the analysis sample by running
`src/001-download-data.{R,py}` with their own WRDS credentials. To let a
replicator confirm they have rebuilt *exactly* the same sample, this
package includes the identifiers of every observation in the final
regression sample — see `provenance/sample-identifiers.csv`.

### Details on each Data Source

| Source | Accessed via | Files created | Provided here |
|---|---|---|---|
| Compustat Fundamentals Quarterly (`comp.fundq`) | WRDS PostgreSQL | `raw-comp.parquet` | No — licensed |
| CRSP Daily Stock File (`crsp.dsf`) | WRDS PostgreSQL | `raw-crsp.parquet` | No — licensed |
| CRSP/Compustat Merged link table (`crsp.ccmxpf_lnkhist`) | WRDS PostgreSQL | `raw-ccm.parquet` | No — licensed |

<!-- FILL IN: the exact sample period you download, and the date on which
you downloaded it. Journal policies ask for download dates because
WRDS data are restated over time and a rerun years later will not
reproduce the same raw extract. -->

Access to WRDS requires an institutional subscription; see
<https://wrds-www.wharton.upenn.edu/>. Credentials are read from the
operating-system keyring, never from code or from `.env`.

## Dataset list

| Data file | Source | Notes | Provided |
|---|---|---|---|
| `raw-comp.parquet`, `raw-crsp.parquet`, `raw-ccm.parquet` | WRDS | Raw extracts, written by step 001 | No |
| `regdata.parquet` | Derived | Analysis sample, written by step 002 | No |
| `figure-data.parquet` | Derived | Event-window panel for the CAR figure, written by step 002 | No |
| `provenance/sample-identifiers.csv` | Derived | `gvkey`, `permno`, `rdq`, `datadate`, `fyearq`, `fqtr` for every observation in the final sample | **Yes** |

## Computational requirements

### Software Requirements

<!-- FILL IN: delete whichever language you did not use. -->

- **R** <!-- FILL IN: version, e.g. 4.5.1 -->
  - Packages are loaded through `pacman::p_load()` at the top of each
    script and installed on first run.
  - <!-- FILL IN: for an exact-version record, run `sessionInfo()` and
       paste the output here, or ship a `renv.lock`. The `.Rout` logs
       under `log/` record the R version but not package versions. -->
- **Python** <!-- FILL IN: version, e.g. 3.12 -->
  - Dependencies are declared in `pyproject.toml` and pinned exactly in
    `uv.lock`. Run `uv sync` to reproduce the environment.
- **Stata** <!-- FILL IN: version --> (only if you used the Stata
  analysis step)
  - `reghdfe`, `estout`

### Controlled Randomness

- [x] No pseudo-random number generator is used in the analysis described
      here.

> This holds for the pipeline as shipped. If you add bootstrapping,
> simulation, random sampling, or cross-validation, uncheck this box and
> record the seed and the line that sets it.

### Memory, Runtime, and Storage Requirements

- Wall-clock time: <!-- FILL IN -->
- Peak memory: <!-- FILL IN -->
- Disk space for raw and derived data: <!-- FILL IN -->

The download step streams WRDS query results to parquet in bounded-memory
chunks, so peak memory is governed by the transform and analysis steps
rather than by the size of the raw extract.

## Description of programs/code

Scripts are numbered in execution order and exist in parallel R and
Python implementations. Each writes a plain-text log to `log/`.

| Step | Script | What it does |
|---|---|---|
| 001 | `001-download-data.{R,py}` | Downloads Compustat, CRSP, and the CCM link table from WRDS to parquet |
| 002 | `002-transform-data.{R,py}` | Merges the sources, builds analysis variables, applies sample filters, computes event-window buy-and-hold abnormal returns |
| 003 | `003-figures.{R,py}` | Produces the figures |
| 004 | `004-analyze-data.{R,py,do}` | Produces the tables: sample selection, descriptives, correlations, main regressions |
| 005 | `005-data-provenance.{R,py}` | Writes sample identifiers, seeds the exhibit map, and records a SHA256 inventory of every raw, derived, and output file |

### License for Code

The code is licensed under <!-- FILL IN: see LICENSE -->.

## Instructions to Replicators

1. Obtain WRDS credentials from your institution.
2. Clone the repository and run the setup prompt at the top of step 001,
   which writes `.env` with your data paths and stores your WRDS password
   in the OS keyring.
3. Python only: run `uv sync` to install pinned dependencies.
4. Run the whole pipeline with `src/run-all.R` or `src/run-all.py`.
5. Compare `provenance/sample-identifiers.csv` against the copy shipped
   here. An exact row-for-row match confirms the sample was rebuilt
   correctly; any difference localizes the divergence to a specific
   filter or join in step 002 rather than leaving you to guess.

Each step can also be run on its own, in numerical order, provided the
earlier steps have been run at least once.

## List of exhibits and programs

> Step 005 seeds this table for you at
> `provenance/exhibit-map.csv`, listing every file in your output
> directory and which scripts mention it. It cannot know which file is
> "Table 3" in your manuscript — numbering happens in the paper, not the
> pipeline — so fill in the `exhibit` column and paste the result below.
> Your entries survive subsequent pipeline runs.
>
> Two things to check while filling it in. A **blank** `referenced_in`
> means no script mentions that file, which usually means it is a stale
> output you should delete before shipping. **Multiple** entries can mean
> the R and Python versions of one step, or that one script writes the
> file and another consumes it.

The provided code reproduces:

- [ ] All numbers provided in text in the paper
- [ ] All tables and figures in the paper
- [ ] Selected tables and figures in the paper, as explained and
      justified below

| Exhibit | Program | Output file | Note |
|---|---|---|---|
| <!-- FILL IN from provenance/exhibit-map.csv --> | | | |

## References

<!-- FILL IN: cite each data source. Data citations belong in the
manuscript as well as here. For example:

S&P Global Market Intelligence. *Compustat Fundamentals Quarterly*
[dataset]. Accessed via Wharton Research Data Services, YYYY-MM-DD.

Center for Research in Security Prices (CRSP). *CRSP Daily Stock File*
[dataset]. Accessed via Wharton Research Data Services, YYYY-MM-DD.
-->
