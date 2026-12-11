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

BYTES_PER_MIB = 1024**2
BYTES_PER_GIB = 1024**3


def format_header(
    log_format: str,
    *,
    use_timestamp: bool = False,
    include_io: bool = False,
    include_dir: bool = False,
    include_cache: bool = False,
) -> str:
    """Format the header line for 'plain' or 'csv' log output."""
    if log_format == "plain":
        time_label, time_width = ("Timestamp", 19) if use_timestamp else ("Elapsed time", 12)
        parts = [
            "# {:{}} {:6s} {:12s} {:12s} {:12s} {:12s}".format(
                time_label.center(time_width),
                time_width,
                "NProc".center(6),
                "CPU (%)".center(12),
                "Real (MB)".center(12),
                "Virtual (MB)".center(12),
                "Swap (MB)".center(12),
            )
        ]
        if include_io:
            parts.append(
                "{:12s} {:12s} {:12s} {:12s}".format(
                    "Read count".center(12),
                    "Write count".center(12),
                    "Read (MB)".center(12),
                    "Write (MB)".center(12),
                )
            )
        if include_dir:
            parts.append("{:12s}".format("Dir size (MB)".center(12)))
        if include_cache:
            parts.append("{:12s}".format("MMap_RSS (MB)".center(12)))
            parts.append("{:12s}".format("Sys_Cache (GB)".center(12)))
        return " ".join(parts)

    if log_format == "csv":
        time_col = "timestamp" if use_timestamp else "elapsed_time"
        cols = [time_col, "nproc", "cpu", "mem_real", "mem_virtual", "mem_swap"]
        if include_io:
            cols.extend(["read_count", "write_count", "read_mb", "write_mb"])
        if include_dir:
            cols.append("dir_size_mb")
        if include_cache:
            cols.extend(["mmap_rss_mb", "cache_size_gb"])
        return ",".join(cols)

    raise ValueError(
        f"Unknown log format: '{log_format}', should be 'plain', 'csv', or 'jsonl'"
    )


def format_row(
    log_format: str,
    *,
    time_str: str,
    n_proc: int,
    cpu_pct: float,
    mem_real_mb: float,
    mem_virtual_mb: float,
    mem_swap_mb: float,
    include_io: bool = False,
    read_count: int = 0,
    write_count: int = 0,
    read_mb: float = 0.0,
    write_mb: float = 0.0,
    include_dir: bool = False,
    dir_size_mb: float = 0.0,
    include_cache: bool = False,
    mmap_rss_mb: float = 0.0,
    cache_size_gb: float = 0.0,
) -> str:
    """Format a single sample row for 'plain' or 'csv' log output."""
    if log_format == "plain":
        parts = [
            f"{time_str} {n_proc:6d} {cpu_pct:12.3f}"
            f" {mem_real_mb:12.3f} {mem_virtual_mb:12.3f} {mem_swap_mb:12.3f}"
        ]
        if include_io:
            parts.append(f"{read_count:12d} {write_count:12d} {read_mb:12.3f} {write_mb:12.3f}")
        if include_dir:
            parts.append(f"{dir_size_mb:12.3f}")
        if include_cache:
            parts.append(f"{mmap_rss_mb:12.3f} {cache_size_gb:12.3f}")
        return " ".join(parts)

    if log_format == "csv":
        cols = [
            f"{time_str}",
            f"{n_proc}",
            f"{cpu_pct}",
            f"{mem_real_mb}",
            f"{mem_virtual_mb}",
            f"{mem_swap_mb}",
        ]
        if include_io:
            cols.extend([f"{read_count}", f"{write_count}", f"{read_mb}", f"{write_mb}"])
        if include_dir:
            cols.append(f"{dir_size_mb}")
        if include_cache:
            cols.extend([f"{mmap_rss_mb}", f"{cache_size_gb}"])
        return ",".join(cols)

    raise ValueError(
        f"Unknown log format: '{log_format}', should be 'plain', 'csv', or 'jsonl'"
    )


def save_plot(log: dict[str, list[float]], plot: str) -> None:
    """Render CPU and real memory time series from recorded samples to an image file."""
    if not log["times"]:
        print("Warning: No data points were recorded. Skipping plot generation.")
        return

    # Use non-interactive backend, to enable operation on headless machines.
    # Import matplotlib here so the module can be imported even if matplotlib is absent.
    import matplotlib.pyplot as plt

    with plt.rc_context({"backend": "Agg"}):
        fig = plt.figure()
        ax = fig.add_subplot(1, 1, 1)

        ax.plot(log["times"], log["cpu"], "-", lw=1, color="r")

        ax.set_ylabel("CPU (%)", color="r")
        ax.set_xlabel("time (s)")
        ax.set_ylim(0.0, max(log["cpu"]) * 1.2)

        ax2 = ax.twinx()

        ax2.plot(log["times"], log["mem_real"], "-", lw=1, color="b")
        ax2.set_ylim(0.0, max(log["mem_real"]) * 1.2)

        ax2.set_ylabel("Real Memory (MB)", color="b")

        ax.grid()

        fig.savefig(plot)
        plt.close(fig)
