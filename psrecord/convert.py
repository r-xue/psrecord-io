# Copyright (c) 2013, Thomas P. Robitaille
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice,
# this list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice,
# this list of conditions and the following disclaimer in the documentation
# and/or other materials provided with the distribution.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any

from .output import BYTES_PER_GIB, BYTES_PER_MIB, format_header, format_row, save_plot


def load_jsonl(path: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Load metadata and sample records from a psrecord JSONL file."""
    meta: dict[str, Any] | None = None
    samples: list[dict[str, Any]] = []

    with open(path, encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                print(
                    f"Warning: Skipping malformed JSON on line {line_no}: {exc}",
                    file=sys.stderr,
                )
                continue

            rec_type = record.get("type")
            if rec_type == "meta":
                meta = record
            elif rec_type == "sample":
                samples.append(record)

    return meta, samples


def _format_sample_time(sample: dict[str, Any], log_format: str, use_timestamp: bool) -> str:
    if use_timestamp:
        ts_raw = sample["ts"]
        if ts_raw.endswith("Z"):
            ts_raw = ts_raw[:-1] + "+00:00"
        return datetime.fromisoformat(ts_raw).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    elapsed = float(sample["elapsed_s"])
    return f"{elapsed:12.3f}" if log_format == "plain" else f"{elapsed}"


def convert_jsonl(
    input_path: str,
    *,
    output_path: str | None = None,
    log_format: str = "csv",
    use_timestamp: bool = False,
    plot: str | None = None,
) -> None:
    """Convert a psrecord JSONL file to CSV, plain text, and/or a PNG plot."""
    if log_format not in ("csv", "plain"):
        raise ValueError(f"Unknown convert format: '{log_format}', should be 'csv' or 'plain'")

    meta, samples = load_jsonl(input_path)
    if not samples:
        print("Warning: No sample records found in input file.", file=sys.stderr)
        if plot:
            save_plot({"times": [], "cpu": [], "mem_real": []}, plot)
        return

    first = samples[0]
    include_io = "io" in first or bool(meta and meta.get("include_io"))
    include_dir = "dirs" in first or bool(meta and meta.get("include_dir"))
    include_cache = (
        "sys" in first
        or "mmap_rss_bytes" in first.get("mem", {})
        or bool(meta and meta.get("include_cache"))
    )

    write_text = output_path is not None or plot is None
    out_file = None
    if write_text:
        out_file = sys.stdout if output_path is None else open(output_path, "w", encoding="utf-8")

    log_plot: dict[str, list[float]] = {"times": [], "cpu": [], "mem_real": []}
    if include_io:
        log_plot["read_mb"] = []
        log_plot["write_mb"] = []
    if include_dir:
        log_plot["dir_size_mb"] = []
    if include_cache:
        log_plot["mmap_rss_mb"] = []
        log_plot["cache_size_gb"] = []

    try:
        if out_file is not None:
            out_file.write(
                format_header(
                    log_format,
                    use_timestamp=use_timestamp,
                    include_io=include_io,
                    include_dir=include_dir,
                    include_cache=include_cache,
                )
                + "\n"
            )

        for sample in samples:
            mem = sample.get("mem", {})
            mem_real_mb = mem.get("rss_bytes", 0) / BYTES_PER_MIB
            mem_virtual_mb = mem.get("vms_bytes", 0) / BYTES_PER_MIB
            mem_swap_mb = (mem.get("swap_bytes") or 0) / BYTES_PER_MIB
            mmap_rss_mb = mem.get("mmap_rss_bytes", 0) / BYTES_PER_MIB

            io = sample.get("io", {})
            read_count = int(io.get("read_count", 0))
            write_count = int(io.get("write_count", 0))
            read_mb = io.get("read_bytes", 0) / BYTES_PER_MIB
            write_mb = io.get("write_bytes", 0) / BYTES_PER_MIB

            dirs = sample.get("dirs", {})
            dir_size_mb = sum(dirs.values()) / BYTES_PER_MIB

            sys_info = sample.get("sys", {})
            cache_size_gb = sys_info.get("page_cache_bytes", 0) / BYTES_PER_GIB

            cpu_pct = float(sample.get("cpu_pct", 0.0))

            if out_file is not None:
                time_str = _format_sample_time(sample, log_format, use_timestamp)
                row = format_row(
                    log_format,
                    time_str=time_str,
                    n_proc=int(sample.get("nproc", 1)),
                    cpu_pct=cpu_pct,
                    mem_real_mb=mem_real_mb,
                    mem_virtual_mb=mem_virtual_mb,
                    mem_swap_mb=mem_swap_mb,
                    include_io=include_io,
                    read_count=read_count,
                    write_count=write_count,
                    read_mb=read_mb,
                    write_mb=write_mb,
                    include_dir=include_dir,
                    dir_size_mb=dir_size_mb,
                    include_cache=include_cache,
                    mmap_rss_mb=mmap_rss_mb,
                    cache_size_gb=cache_size_gb,
                )
                out_file.write(row + "\n")

            if plot is not None:
                log_plot["times"].append(float(sample["elapsed_s"]))
                log_plot["cpu"].append(cpu_pct)
                log_plot["mem_real"].append(mem_real_mb)
                if include_io:
                    log_plot["read_mb"].append(read_mb)
                    log_plot["write_mb"].append(write_mb)
                if include_dir:
                    log_plot["dir_size_mb"].append(dir_size_mb)
                if include_cache:
                    log_plot["mmap_rss_mb"].append(mmap_rss_mb)
                    log_plot["cache_size_gb"].append(cache_size_gb)
    finally:
        if out_file is not None and output_path is not None:
            out_file.close()

    if plot is not None:
        save_plot(log_plot, plot)


def convert_main(argv: list[str] | None = None) -> None:
    """CLI entry point for `psrecord convert`."""
    parser = argparse.ArgumentParser(
        prog="psrecord convert",
        description="Convert a psrecord JSONL log to CSV, plain text, or a plot",
    )
    parser.add_argument("input", type=str, help="path to the input JSONL file")
    parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=None,
        help="output file path (defaults to standard output when --plot is not set)",
    )
    parser.add_argument(
        "-f",
        "--format",
        dest="log_format",
        choices=["csv", "plain"],
        default="csv",
        help="output format ('csv' or 'plain', default: 'csv')",
    )
    parser.add_argument(
        "--use-timestamp",
        action="store_true",
        help="use UTC timestamp instead of elapsed time",
    )
    parser.add_argument(
        "--plot",
        type=str,
        default=None,
        help="output the statistics to a plot image",
    )

    args = parser.parse_args(argv)
    convert_jsonl(
        args.input,
        output_path=args.output,
        log_format=args.log_format,
        use_timestamp=args.use_timestamp,
        plot=args.plot,
    )


def summarize_jsonl(input_path: str) -> dict[str, Any]:
    """Compute summary statistics from a psrecord JSONL recording."""
    meta, samples = load_jsonl(input_path)
    if not samples:
        return {"samples": 0, "meta": meta}

    cpu_vals = [float(s.get("cpu_pct", 0.0)) for s in samples]
    rss_vals = [s.get("mem", {}).get("rss_bytes", 0) / BYTES_PER_MIB for s in samples]
    vms_vals = [s.get("mem", {}).get("vms_bytes", 0) / BYTES_PER_MIB for s in samples]
    swap_vals = [(s.get("mem", {}).get("swap_bytes") or 0) / BYTES_PER_MIB for s in samples]

    summary: dict[str, Any] = {
        "pid": meta.get("pid") if meta else None,
        "command": meta.get("command") if meta else None,
        "samples": len(samples),
        "duration_s": float(samples[-1].get("elapsed_s", 0.0)),
        "max_nproc": max(int(s.get("nproc", 1)) for s in samples),
        "cpu_avg_pct": sum(cpu_vals) / len(cpu_vals),
        "cpu_peak_pct": max(cpu_vals),
        "rss_peak_mb": max(rss_vals),
        "vms_peak_mb": max(vms_vals),
        "swap_peak_mb": max(swap_vals),
    }

    if "io" in samples[0]:
        last_io = samples[-1].get("io", {})
        summary["read_count"] = int(last_io.get("read_count", 0))
        summary["write_count"] = int(last_io.get("write_count", 0))
        summary["read_mb"] = last_io.get("read_bytes", 0) / BYTES_PER_MIB
        summary["write_mb"] = last_io.get("write_bytes", 0) / BYTES_PER_MIB

    if "dirs" in samples[0]:
        dir_peaks: dict[str, float] = {}
        for s in samples:
            for d, size_b in s.get("dirs", {}).items():
                size_mb = size_b / BYTES_PER_MIB
                if d not in dir_peaks or size_mb > dir_peaks[d]:
                    dir_peaks[d] = size_mb
        summary["dir_peak_mb"] = dir_peaks

    if "sys" in samples[0] or "mmap_rss_bytes" in samples[0].get("mem", {}):
        summary["mmap_rss_peak_mb"] = max(
            s.get("mem", {}).get("mmap_rss_bytes", 0) / BYTES_PER_MIB for s in samples
        )
        summary["cache_peak_gb"] = max(
            s.get("sys", {}).get("page_cache_bytes", 0) / BYTES_PER_GIB for s in samples
        )

    return summary


def summary_main(argv: list[str] | None = None) -> None:
    """CLI entry point for `psrecord summary`."""
    parser = argparse.ArgumentParser(
        prog="psrecord summary",
        description="Print summary statistics from a psrecord JSONL log",
    )
    parser.add_argument("input", type=str, help="path to the input JSONL file")
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="output summary as JSON",
    )
    args = parser.parse_args(argv)

    stats = summarize_jsonl(args.input)
    if args.as_json:
        print(json.dumps(stats, indent=2))
        return

    if stats["samples"] == 0:
        print("No sample records found.")
        return

    if stats.get("command"):
        print(f"Command     : {stats['command']}")
    if stats.get("pid") is not None:
        print(f"PID         : {stats['pid']}")
    print(f"Samples     : {stats['samples']} ({stats['duration_s']:.2f} s)")
    print(f"Max NProc   : {stats['max_nproc']}")
    print(f"CPU (%)     : avg {stats['cpu_avg_pct']:.2f}, peak {stats['cpu_peak_pct']:.2f}")
    print(
        f"Memory (MB) : peak RSS {stats['rss_peak_mb']:.2f}, "
        f"VMS {stats['vms_peak_mb']:.2f}, Swap {stats['swap_peak_mb']:.2f}"
    )
    if "read_mb" in stats:
        print(
            f"I/O         : read {stats['read_mb']:.2f} MB ({stats['read_count']} ops), "
            f"write {stats['write_mb']:.2f} MB ({stats['write_count']} ops)"
        )
    if "dir_peak_mb" in stats:
        for d, peak_mb in stats["dir_peak_mb"].items():
            print(f"Dir Peak    : {d} = {peak_mb:.2f} MB")
    if "mmap_rss_peak_mb" in stats:
        print(
            f"Cache       : peak MMap RSS {stats['mmap_rss_peak_mb']:.2f} MB, "
            f"Sys Cache {stats['cache_peak_gb']:.2f} GB"
        )
