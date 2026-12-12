# Changelog (`psrecord-io`)

Forked from [`astrofrog/psrecord`](https://github.com/astrofrog/psrecord) (originally created by Thomas P. Robitaille) at `v1.4` (2024-04-26).
Starting after `v1.5.0`, `psrecord-io` uses CalVer tags (`vYYYY.MM.MICRO`, e.g. `v2026.12.0`) to avoid version-number collisions with upstream `psrecord`.

## v2026.12.2 - 2026-12-11

### What's Changed

* Add `psrecord summary` subcommand (plain text and `--json`) for `.jsonl` logs.
* Extend `--plot` (live and `psrecord convert`) with optional I/O, directory size, and cache subplots.
* Propagate launched command exit codes in `psrecord "<command>"`.
* Launch commands directly without an intermediate shell when possible, and automatically enable `--include-children` when shell syntax is required (ported from `astrofrog/psrecord#94`).
* Pass `bbox_inches="tight"` when saving plots to prevent clipped right-axis labels (ported from `astrofrog/psrecord#81`).
* Speed up directory sizing with `os.scandir()` and use `time.monotonic()` for `elapsed_s`.
* Add top-level title in `README.rst` for PyPI RST rendering and update `pyproject.toml` to SPDX `BSD-2-Clause`.

## v2026.12.1 - 2026-12-11

### What's Changed

* Switch CI publishing to PyPI OIDC Trusted Publishing and Node 24 actions (#6).
* Clean up `README.rst` layout (#6).

## v2026.12.0 - 2026-12-11

### What's Changed

* Add `--log-format jsonl` with run metadata, raw byte units, per-directory sizes, and per-child process details (#5).
* Support specifying `--include-dir` multiple times (#5).
* Add `psrecord convert` subcommand to convert `.jsonl` recordings to `csv`, `plain`, or `--plot` (#5).
* Add `--use-timestamp` option for UTC timestamp logging and include `NProc` in `plain` log output (#4).
* Drop Python 3.9 from CI and tox environments (#4).
* Add Linux-ARM64 (`ubuntu-24.04-arm`) to the CI test matrix (#3).

## v1.5.0

### What's Changed

* Package published as `psrecord-io` (forked from `astrofrog/psrecord` v1.4).
* Use `psutil.Process.oneshot()` to reduce per-sample syscall overhead (#1).
* Add process swap memory (`Swap (MB)` / `mem_swap`) to recordings (#1).
* Add `--include-dir` to record directory disk usage (#1).
* Add `--include-cache` to record memory-mapped file RSS (`MMap_RSS (MB)`) and system page cache (`Sys_Cache (GB)`) (#1).
* Report I/O transfer volume in MB (`read_mb`, `write_mb`) and retain counters for exited child processes (#1).
* Require Python 3.10+ and `psutil >= 5.6`.

---

# Upstream History (`astrofrog/psrecord` through v1.4)

## v1.4 - 2024-04-26

### What's Changed

* FIx CSV output (missing comma) and include number of processes in CSV output by @astrofrog in https://github.com/astrofrog/psrecord/pull/76

**Full Changelog**: https://github.com/astrofrog/psrecord/compare/v1.3...v1.4

## v1.3 - 2024-04-26

### What's Changed

* Updated package infrastructure by @astrofrog in https://github.com/astrofrog/psrecord/pull/73
* setup.py: Add matplotlib by @JohnAZoidberg in https://github.com/astrofrog/psrecord/pull/53
* If neither --log nor --plot is passed, log to stdout. Closes #50 by @CristianCantoro in https://github.com/astrofrog/psrecord/pull/68
* Add Monitor as exposed function by @Vincent-CIRCL in https://github.com/astrofrog/psrecord/pull/54
* Added ability to include I/O stats in output by @astrofrog in https://github.com/astrofrog/psrecord/pull/74
* Add support for csv and modernise code by @astrofrog in https://github.com/astrofrog/psrecord/pull/75

### New Contributors

* @JohnAZoidberg made their first contribution in https://github.com/astrofrog/psrecord/pull/53
* @CristianCantoro made their first contribution in https://github.com/astrofrog/psrecord/pull/68
* @Vincent-CIRCL made their first contribution in https://github.com/astrofrog/psrecord/pull/54

**Full Changelog**: https://github.com/astrofrog/psrecord/compare/v1.2...v1.3

## 1.2 (2020-05-28)

- Fixed compatibility with latest versions of psutil and fixed issue with
  determining CPU usage from child processes. [#56]
  
- Fixed plotting to work on machines where Agg is not the default
  Matplotlib backend. [#44]
  

## 1.1 (2018-06-16)

- Fixed installation via pip if psutil was not installed. [#37]

## 1.0 (2016-12-05)

- Fix compatibility with recent versions of psutil. [#18, #19]
  
- psutil is now properly defined as a dependency in install_requires. [#16]
  

## 0.2 (2014-10-22)

- Recognize zombie processes. [#7]
  
- Improve general reliability.
  
- Allow interval to be a floating-point value.
  
- Fix compatibility with psutil >= 2.0. [#10]
  
- Ensure that log file gets closed and plot gets drawn if process is interrupted. [#13]
  

## 0.1 (2013-12-17)

- Initial release
