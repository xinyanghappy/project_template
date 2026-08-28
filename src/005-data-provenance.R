# ==============================================================================
# 005-data-provenance.R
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
#     inside the script's .Rout file (R version banner at the top,
#     proc.time() block at the bottom). The .Rout itself becomes the
#     provenance log shipped with the rest of the JAR data package.
#   - Style: leans on R's top-level auto-print so the inventory reads
#     cleanly in the .Rout without the noise of cat() / sprintf().
# ==============================================================================


# Setup ------------------------------------------------------------------------

if (!require("pacman")) install.packages("pacman")
pacman::p_load(dotenv, glue, arrow, dplyr, digest)

options(scipen = 999)

load_dot_env(".env")
raw_data_dir <- Sys.getenv("RAW_DATA_DIR")
data_dir     <- Sys.getenv("DATA_DIR")
output_dir   <- Sys.getenv("OUTPUT_DIR")


# Run metadata -----------------------------------------------------------------

# Wall-clock start (R CMD BATCH appends proc.time() at the end for elapsed).
Sys.time()

# Environment configuration
raw_data_dir
data_dir
output_dir


# Export sample identifiers ----------------------------------------------------

# JAR: "whenever feasible, authors should provide the identifiers (e.g.,
# CIK, CUSIP) of all the observations that make up the final sample." A
# replicator with their own WRDS access can use these to verify the
# sample without rerunning scripts 1-2.

regdata <- read_parquet(glue("{data_dir}/regdata.parquet"))

sample_ids <- regdata |>
  select(gvkey, permno, rdq, datadate, fyearq, fqtr) |>
  arrange(gvkey, rdq)

# Write into the repo's tracked provenance/ folder so the sample-ids
# ship with the code, not stranded outside the repo in DATA_DIR.
provenance_dir <- "provenance"
if (!dir.exists(provenance_dir)) dir.create(provenance_dir)
write_parquet(sample_ids,
              file.path(provenance_dir, "sample-identifiers.parquet"))
write.csv(sample_ids,
          file.path(provenance_dir, "sample-identifiers.csv"),
          row.names = FALSE)

# Sample summary
nrow(sample_ids)              # rows
n_distinct(sample_ids$gvkey)  # distinct gvkeys
range(sample_ids$rdq)         # rdq range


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

#' Seed or refresh `provenance/exhibit-map.csv`.
#'
#' @param output_dir Directory holding the tables and figures.
#' @param src_dir Directory holding the pipeline scripts to search.
#' @param map_path Path to the CSV to write.
#' @return Invisible data frame of the merged map (printed by the caller).
build_exhibit_map <- function(output_dir,
                              src_dir  = "src",
                              map_path = file.path(provenance_dir,
                                                   "exhibit-map.csv")) {
  if (is.null(output_dir) || !nzchar(output_dir) || !dir.exists(output_dir)) {
    message("(OUTPUT_DIR not set or missing; skipping exhibit map)")
    return(invisible())
  }

  outputs <- sort(list.files(output_dir, no.. = TRUE))
  outputs <- outputs[!dir.exists(file.path(output_dir, outputs))]

  if (!length(outputs)) {
    message("(OUTPUT_DIR is empty; run 003 and 004 before 005)")
    return(invisible())
  }

  # Which scripts mention each file? This is a text search, so it finds
  # every reference, not just the write. That is deliberate: guessing
  # which call is the "write" across ggsave(), pdf(), save_kable(),
  # datasummary(output=), savefig(), and esttab would be fragile, and a
  # wrong attribution is worse than an honest list. Read the column as
  # "scripts that mention this file" and confirm before submitting.
  sources <- list.files(src_dir, pattern = "[.](R|py|do)$", full.names = TRUE)
  referenced <- vapply(outputs, function(f) {
    hits <- Filter(
      function(s) any(grepl(f, readLines(s, warn = FALSE), fixed = TRUE)),
      sources
    )
    if (!length(hits)) "" else paste(basename(hits), collapse = "; ")
  }, character(1))

  fresh <- data.frame(
    output_file = outputs,
    referenced_in = unname(referenced),
    exhibit     = "",
    notes       = "",
    stringsAsFactors = FALSE
  )

  # Carry forward anything already typed in. `match()` lines the old rows
  # up with the new ones by filename; files that have since disappeared
  # from OUTPUT_DIR simply drop out of the map.
  if (file.exists(map_path)) {
    prior <- read.csv(map_path, colClasses = "character")
    if (all(c("output_file", "exhibit", "notes") %in% names(prior))) {
      idx  <- match(fresh$output_file, prior$output_file)
      keep <- !is.na(idx)
      fresh$exhibit[keep] <- prior$exhibit[idx[keep]]
      fresh$notes[keep]   <- prior$notes[idx[keep]]
    }
  }

  write.csv(fresh, map_path, row.names = FALSE)
  fresh
}

exhibit_map <- build_exhibit_map(output_dir)
exhibit_map


# File inventory ---------------------------------------------------------------

# Function header below uses roxygen2 syntax (the `#'` prefix). Roxygen2 is
# the de facto standard for documenting R functions — even in non-package
# code it's worth using, because RStudio renders it as in-editor help and
# any reader familiar with R recognizes `@param` / `@return` / `@examples`.

#' Print a directory listing with mtime, size, and SHA256 hash per file.
#'
#' Used to record what was on disk at the time the script ran. Bails out
#' cleanly if `dir` is unset or missing so the rest of the script can
#' still report what it can find.
#'
#' @param dir Path to the directory to inventory. `NULL`, empty string,
#'   or a non-existent path all produce a "skipping" message and an
#'   invisible NULL return.
#' @return Invisible `NULL`. Called for the printing side effect.
#' @examples
#'   list_dir(Sys.getenv("DATA_DIR"))
list_dir <- function(dir) {
  if (is.null(dir) || !nzchar(dir) || !dir.exists(dir)) {
    message("(directory not set or missing; skipping)")
    return(invisible())
  }

  # `no.. = TRUE` excludes "." and ".." from the listing. Sorting keeps
  # the inventory in a deterministic order across runs.
  files <- sort(list.files(dir, no.. = TRUE))

  for (f in files) {
    path <- file.path(dir, f)
    if (dir.exists(path)) next  # one-level only; skip subdirectories

    # `file.info` returns mtime + size in one call. `digest::digest` with
    # `file = path` streams the file from disk so we don't load big
    # parquets into RAM just to hash them.
    info <- file.info(path)
    sha  <- digest::digest(file = path, algo = "sha256")

    # `message()` writes to stderr, which `R CMD BATCH` captures into
    # the .Rout. The column widths in `sprintf` line everything up so
    # the inventory reads like a table.
    message(sprintf("  %-35s  %s  %8.1f MB  sha256=%s",
                    f,
                    format(info$mtime, "%Y-%m-%d %H:%M"),
                    info$size / 1e6,
                    sha))
  }
}

# Raw data (RAW_DATA_DIR)
list_dir(raw_data_dir)

# Derived data (DATA_DIR)
list_dir(data_dir)

# Output (OUTPUT_DIR)
list_dir(output_dir)

# Provenance (./provenance, tracked in git)
list_dir(provenance_dir)
