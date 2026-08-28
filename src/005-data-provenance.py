# ==============================================================================
# 005-data-provenance.py
#
# Purpose:
#   Produce the JAR-style replication artifacts: sample identifiers and
#   a file inventory of RAW_DATA_DIR / DATA_DIR / OUTPUT_DIR with mtime,
#   size, and SHA256 hash for every file.
#
# Inputs (from DATA_DIR):
#   regdata.parquet
#
# Outputs (to ./provenance/, a tracked folder in the repo):
#   sample-identifiers.parquet
#   sample-identifiers.csv
#
# Notes:
#   - sample-identifiers.* land in ./provenance/ (not DATA_DIR) because
#     JAR policy expects the sample-identifier artifacts to ship inside
#     the replication package. DATA_DIR sits outside the repo and is
#     gitignored; provenance/ is small, deterministic, and tracked.
#   - Intended to be run via batch_run() so the printed inventory lands
#     inside the script's .log file. The .log itself becomes the
#     provenance log shipped with the rest of the JAR data package.
#   - Standalone run:
#       uv run python -c "from utils import batch_run; batch_run('src/005-data-provenance.py')"
# ==============================================================================


import hashlib
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import polars as pl
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding="utf-8")

load_dotenv(".env", override=True)
raw_data_dir = os.getenv("RAW_DATA_DIR")
data_dir     = os.getenv("DATA_DIR")
output_dir   = os.getenv("OUTPUT_DIR")

# Run metadata
print(datetime.now())
print(f"raw_data_dir = {raw_data_dir}")
print(f"data_dir     = {data_dir}")
print(f"output_dir   = {output_dir}")


# Export sample identifiers ----------------------------------------------------

# JAR: "whenever feasible, authors should provide the identifiers (e.g.,
# CIK, CUSIP) of all the observations that make up the final sample." A
# replicator with their own WRDS access can use these to verify the
# sample without rerunning scripts 1-2.

regdata = pl.read_parquet(f"{data_dir}/regdata.parquet")

sample_ids = (regdata
    .select("gvkey", "permno", "rdq", "datadate", "fyearq", "fqtr")
    .sort("gvkey", "rdq")
)

# Write into the repo's tracked provenance/ folder so the sample-ids
# ship with the code, not stranded outside the repo in DATA_DIR.
provenance_dir = Path("provenance")
provenance_dir.mkdir(exist_ok=True)
sample_ids.write_parquet(provenance_dir / "sample-identifiers.parquet")
sample_ids.to_pandas().to_csv(provenance_dir / "sample-identifiers.csv", index=False)

# Sample summary
print(f"rows           = {sample_ids.shape[0]:,}")
print(f"distinct gvkey = {sample_ids['gvkey'].n_unique():,}")
print(f"rdq range      = {sample_ids['rdq'].min()} to {sample_ids['rdq'].max()}")


# Exhibit map ------------------------------------------------------------------

# The Social Science Data Editors' README template asks every replication
# package for a "List of tables and programs": a table tying each exhibit
# in the manuscript to the program that produces it and the file it lands
# in. Journals that have adopted that template -- the AEA journals,
# Econometrica, the Review of Economic Studies, the Review of Financial
# Studies -- expect it in the package. JAR does not ask for it, but a
# replicator wants it regardless: it is the difference between handing
# someone eleven files and telling them which one is Table 3.
#
# Two of the three columns can be filled in mechanically. We know what is
# in OUTPUT_DIR, and we can find which scripts mention each file by
# searching the source for its name. The third column -- the exhibit
# number a file carries in the manuscript -- only you know, because
# numbering happens in the paper, not in the pipeline. So the script
# seeds a blank column for you to fill in.
#
# Two patterns in `referenced_in` are worth reading as signals:
#
#   blank      No script mentions this file. Usually it is a stale output
#              left behind by code you have since changed or deleted --
#              delete it before it ships in a replication package.
#   multiple   The file is mentioned in more than one place. Sometimes
#              that is just the R and Python versions of the same step.
#              Sometimes one script writes it and another consumes it --
#              004 embeds two of the 003 figures into the Word document,
#              so those show up under both steps.
#
# One caution, learned the hard way: do not write output filenames
# literally into comments anywhere under src/. This search cannot tell
# code from prose, so a filename mentioned in a comment makes that script
# look like a producer of the file.
#
# Because the pipeline gets re-run constantly, the function merges with
# whatever is already in the CSV instead of overwriting it. Anything you
# typed into `exhibit` or `notes` survives the next run.

def build_exhibit_map(output_dir, src_dir="src",
                      map_path=provenance_dir / "exhibit-map.csv"):
    """Seed or refresh provenance/exhibit-map.csv.

    Args:
        output_dir: Directory holding the tables and figures.
        src_dir: Directory holding the pipeline scripts to search.
        map_path: Path to the CSV to write.

    Returns:
        A polars DataFrame of the merged map, or None if OUTPUT_DIR is
        unset, missing, or empty.
    """
    if not output_dir or not Path(output_dir).is_dir():
        print("  (OUTPUT_DIR not set or missing; skipping exhibit map)")
        return None

    # Skip dotfiles (.gitkeep and friends). R's list.files() omits them by
    # default and Python's iterdir() does not, so without this filter the
    # two implementations would emit maps of different lengths -- the kind
    # of quiet cross-language divergence this template exists to teach you
    # to chase down rather than shrug at.
    outputs = sorted(f.name for f in Path(output_dir).iterdir()
                     if f.is_file() and not f.name.startswith("."))
    if not outputs:
        print("  (OUTPUT_DIR is empty; run 003 and 004 before 005)")
        return None

    # Which scripts mention each file? This is a text search, so it
    # finds every reference, not just the write. That is deliberate:
    # guessing which call is the "write" across ggsave(), pdf(),
    # save_kable(), datasummary(output=), savefig(), and esttab would be
    # fragile, and a wrong attribution is worse than an honest list.
    # Read the column as "scripts that mention this file".
    sources = sorted(p for p in Path(src_dir).iterdir()
                     if p.suffix in {".R", ".py", ".do"})
    source_text = {p.name: p.read_text(encoding="utf-8", errors="replace")
                   for p in sources}

    referenced = [
        "; ".join(name for name, text in source_text.items() if out in text)
        for out in outputs
    ]

    fresh = pl.DataFrame({
        "output_file": outputs,
        "referenced_in": referenced,
        "exhibit": [""] * len(outputs),
        "notes": [""] * len(outputs),
    })

    # Carry forward anything already typed in. Files that have since
    # disappeared from OUTPUT_DIR simply drop out of the map.
    if Path(map_path).exists():
        prior = pl.read_csv(map_path, infer_schema_length=0)
        if {"output_file", "exhibit", "notes"} <= set(prior.columns):
            prior_map = {
                row["output_file"]: (row["exhibit"] or "", row["notes"] or "")
                for row in prior.iter_rows(named=True)
            }
            fresh = fresh.with_columns(
                pl.col("output_file")
                  .map_elements(lambda f: prior_map.get(f, ("", ""))[0],
                                return_dtype=pl.String).alias("exhibit"),
                pl.col("output_file")
                  .map_elements(lambda f: prior_map.get(f, ("", ""))[1],
                                return_dtype=pl.String).alias("notes"),
            )

    fresh.write_csv(map_path)
    return fresh


exhibit_map = build_exhibit_map(output_dir)
if exhibit_map is not None:
    with pl.Config(tbl_rows=-1, fmt_str_lengths=60):
        print(exhibit_map)


# File inventory ---------------------------------------------------------------

# Function header below is a docstring — Python's standard for
# function-level documentation (PEP 257). The format we use here is
# Google-style (with explicit `Args:` and `Returns:` sections); NumPy
# style and reStructuredText are also common. IDEs and tools like Sphinx
# render docstrings as in-editor help and as published API docs.

def list_dir(directory):
    """Print a directory listing with mtime, size, and SHA256 hash per file.

    Used to record what was on disk at the time the script ran. Bails out
    cleanly if `directory` is unset or missing so the rest of the script
    can still report what it can find.

    Args:
        directory: Path-like to the directory to inventory. None, empty
            string, or a non-existent path all produce a "skipping"
            message and return early.

    Returns:
        None. Called for the printing side effect.
    """
    if not directory or not Path(directory).is_dir():
        print("  (directory not set or missing; skipping)")
        return

    # iterdir() yields Path objects (not just basenames); sort by name
    # for deterministic order across runs.
    for f in sorted(Path(directory).iterdir(), key=lambda p: p.name):
        if not f.is_file():
            continue  # one-level only; skip subdirectories

        # Stream the file in 1 MB chunks to compute SHA256 without
        # loading multi-GB parquets into RAM.
        h = hashlib.sha256()
        with f.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)

        size_mb = f.stat().st_size / 1e6
        mtime = time.strftime("%Y-%m-%d %H:%M",
                              time.localtime(f.stat().st_mtime))
        # f-string column widths line everything up so the inventory
        # reads like a table.
        print(f"  {f.name:<40s}  {mtime}  {size_mb:>8.1f} MB  sha256={h.hexdigest()}")


# Raw data (RAW_DATA_DIR)
list_dir(raw_data_dir)

# Derived data (DATA_DIR)
list_dir(data_dir)

# Output (OUTPUT_DIR)
list_dir(output_dir)

# Provenance (./provenance, tracked in git)
list_dir(provenance_dir)
