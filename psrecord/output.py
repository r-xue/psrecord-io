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


def _set_positive_ylim(ax, values: list[float]) -> None:
    max_val = max(values) if values else 0.0
    ax.set_ylim(0.0, max_val * 1.2 if max_val > 0.0 else 1.0)


def save_plot(log: dict[str, list[float]], plot: str) -> None:
    """Render recorded time series (CPU, memory, and optional I/O, dir, cache) to an image."""
    if not log["times"]:
        print("Warning: No data points were recorded. Skipping plot generation.")
        return

    # Use non-interactive backend, to enable operation on headless machines.
    # Import matplotlib here so the module can be imported even if matplotlib is absent.
    import matplotlib.pyplot as plt

    has_io = bool(log.get("read_mb")) and bool(log.get("write_mb"))
    has_dir = bool(log.get("dir_size_mb"))
    has_cache = bool(log.get("mmap_rss_mb")) and bool(log.get("cache_size_gb"))
    n_panels = 1 + int(has_io) + int(has_dir) + int(has_cache)

    with plt.rc_context({"backend": "Agg"}):
        fig, axes = plt.subplots(
            n_panels,
            1,
            sharex=True,
            figsize=(8, 4.0 if n_panels == 1 else 3.0 * n_panels),
            squeeze=False,
        )
        panel_idx = 0

        ax = axes[panel_idx, 0]
        panel_idx += 1
        ax.plot(log["times"], log["cpu"], "-", lw=1, color="r")
        ax.set_ylabel("CPU (%)", color="r")
        _set_positive_ylim(ax, log["cpu"])
        ax.grid()

        ax2 = ax.twinx()
        ax2.plot(log["times"], log["mem_real"], "-", lw=1, color="b")
        _set_positive_ylim(ax2, log["mem_real"])
        ax2.set_ylabel("Real Memory (MB)", color="b")

        if has_io:
            ax_io = axes[panel_idx, 0]
            panel_idx += 1
            ax_io.plot(log["times"], log["read_mb"], "-", lw=1, color="g", label="Read (MB)")
            ax_io.plot(log["times"], log["write_mb"], "-", lw=1, color="m", label="Write (MB)")
            ax_io.set_ylabel("I/O (MB)")
            _set_positive_ylim(ax_io, log["read_mb"] + log["write_mb"])
            ax_io.legend(loc="upper left")
            ax_io.grid()

        if has_dir:
            ax_dir = axes[panel_idx, 0]
            panel_idx += 1
            ax_dir.plot(log["times"], log["dir_size_mb"], "-", lw=1, color="c")
            ax_dir.set_ylabel("Dir Size (MB)")
            _set_positive_ylim(ax_dir, log["dir_size_mb"])
            ax_dir.grid()

        if has_cache:
            ax_c = axes[panel_idx, 0]
            ax_c.plot(log["times"], log["mmap_rss_mb"], "-", lw=1, color="tab:orange")
            ax_c.set_ylabel("MMap RSS (MB)", color="tab:orange")
            _set_positive_ylim(ax_c, log["mmap_rss_mb"])
            ax_c.grid()

            ax_c2 = ax_c.twinx()
            ax_c2.plot(log["times"], log["cache_size_gb"], "-", lw=1, color="tab:brown")
            ax_c2.set_ylabel("Sys Cache (GB)", color="tab:brown")
            _set_positive_ylim(ax_c2, log["cache_size_gb"])

        axes[-1, 0].set_xlabel("time (s)")
        fig.tight_layout()
        fig.savefig(plot, bbox_inches="tight")
        plt.close(fig)
