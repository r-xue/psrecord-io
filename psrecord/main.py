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


import argparse
import json
import os
import socket
import sys
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

import psutil

from ._version import __version__
from .convert import convert_main, summary_main
from .output import BYTES_PER_GIB, BYTES_PER_MIB, format_header, format_row, save_plot

children = []

# Characters that mean a command has to be run through a shell rather than
# being split into arguments and executed directly
SHELL_CHARS = "|&;<>()$`\\\"'*?[]{}~#\n"


def all_children(pr):
    global children

    try:
        children_of_pr = pr.children(recursive=True)
    except Exception:  # pragma: no cover
        return children

    for child in children_of_pr:
        if child not in children:
            children.append(child)

    return children


def get_unique_path_mmap_rss(proc):

    unique_mappings = {}

    try:
        # memory_maps(grouped=False) gives us the detailed list
        for m in proc.memory_maps(grouped=False):
            # If the same file path appears with the same RSS, we check if it's redundant
            # In some applications, large files are mapped in chunks.
            if m.path not in unique_mappings:
                unique_mappings[m.path] = m.rss
            else:
                # Logic: If it's a different part of the same file, we might sum it,
                # but if it's the exact same mapping, we try a rough/conservative update
                unique_mappings[m.path] = max(unique_mappings[m.path], m.rss)

        total_rss_mib = sum(unique_mappings.values()) / (1024**2)
        return total_rss_mib
    except (psutil.AccessDenied, psutil.NoSuchProcess, AttributeError):
        # memory_maps() is unavailable on some platforms (e.g. macOS)
        return 0.0


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] == "convert":
            convert_main(sys.argv[2:])
            return
        if sys.argv[1] == "summary":
            summary_main(sys.argv[2:])
            return

    parser = argparse.ArgumentParser(
        description="Record CPU and memory usage for a process",
        epilog="Subcommands:\n"
        "  psrecord convert <input.jsonl>   Convert JSONL logs to CSV, plain text, or a plot\n"
        "  psrecord summary <input.jsonl>   Print summary statistics from a JSONL log",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument("process_id_or_command", type=str, help="the process id or command.")

    parser.add_argument(
        "--log",
        type=str,
        help="output the statistics to a file. If neither "
        "--log nor --plot are specified, print to standard output.",
    )

    parser.add_argument(
        "--log-format",
        type=str,
        default="plain",
        help='the format of the log file, can be one of "plain", "csv", or "jsonl"',
    )

    parser.add_argument("--plot", type=str, help="output the statistics to a plot.")

    parser.add_argument(
        "--duration",
        type=float,
        help="how long to record for (in seconds). If not "
        "specified, the recording is continuous until "
        "the job exits.",
    )

    parser.add_argument(
        "--interval",
        type=float,
        help="how long to wait between each sample (in "
        "seconds). By default the process is sampled "
        "as often as possible.",
    )

    parser.add_argument(
        "--include-children",
        help="include sub-processes in statistics (results in a slower maximum sampling rate).",
        action="store_true",
    )

    parser.add_argument("--include-io", help="include I/O stats", action="store_true")

    parser.add_argument("--use-timestamp", help="use UTC timestamp instead of elapsed time", action="store_true")

    parser.add_argument(
        "--include-cache",
        action="store_true",
        help="include pagecache/mmap_rss stats.",
    )

    parser.add_argument(
        "--include-dir",
        action="append",
        dest="include_dir",
        type=str,
        help="include directory disk usage in statistics; can be specified multiple times "
        "(results in a slower maximum sampling rate).",
    )

    args = parser.parse_args()

    include_children = args.include_children

    # Attach to process
    try:
        pid = int(args.process_id_or_command)
        print(f"Attaching to process {pid}")
        sprocess = None
        command = None
    except Exception:
        import shlex
        import subprocess

        command = args.process_id_or_command
        print(f"Starting up command '{command}' and attaching to process")
        if sys.platform == "win32":
            sprocess = subprocess.Popen(command)
        elif any(char in command for char in SHELL_CHARS):
            # Running through a shell means the monitored process is the shell
            # itself, so child processes must be included for meaningful stats.
            sprocess = subprocess.Popen(command, shell=True)
            if not include_children:
                print("Command requires a shell, including child processes in statistics")
                include_children = True
        else:
            sprocess = subprocess.Popen(shlex.split(command))
        pid = sprocess.pid

    monitor(
        pid,
        logfile=args.log,
        plot=args.plot,
        duration=args.duration,
        interval=args.interval,
        include_children=include_children,
        include_io=args.include_io,
        log_format=args.log_format,
        include_dir=args.include_dir,
        include_cache=args.include_cache,
        use_timestamp=args.use_timestamp,
        command=command,
    )

    if sprocess is not None:
        if args.duration is None:
            # Wait rather than poll(): psutil can detect exit before waitpid() reaps it (macOS)
            rc = sprocess.wait()
        else:
            rc = sprocess.poll()
            if rc is None:
                sprocess.kill()
                sprocess.wait()
                rc = 0
        if rc != 0:
            sys.exit(rc)


def _normalize_dirs(include_dir: str | Path | Sequence[str | Path] | None) -> list[str]:
    if include_dir is None:
        return []
    if isinstance(include_dir, (str, Path)):
        return [str(include_dir)]
    return [str(d) for d in include_dir]


def _get_dir_size_bytes(path: str) -> int:
    total = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except (FileNotFoundError, OSError):
                        continue
        except (FileNotFoundError, OSError):
            continue
    return total


def monitor(
    pid,
    logfile=None,
    plot=None,
    duration=None,
    interval=None,
    include_children=False,
    include_io=False,
    log_format="plain",
    include_dir=None,
    include_cache=None,
    use_timestamp=False,
    command=None,
):

    global children
    children = []  # Reset at start of monitoring

    if log_format not in ("plain", "csv", "jsonl"):
        raise ValueError(
            f"Unknown log format: '{log_format}', should be 'plain', 'csv', or 'jsonl'"
        )

    dirs = _normalize_dirs(include_dir)
    pr = psutil.Process(pid)

    # Record start time
    start_time = time.time()
    start_mono = time.monotonic()

    f = None
    if logfile is None and plot is None:
        f = sys.stdout
        logfile = "<stdout>"
    elif logfile is not None:
        f = open(logfile, "w", encoding="utf-8")

    if logfile:
        if log_format in ("plain", "csv"):
            f.write(
                format_header(
                    log_format,
                    use_timestamp=use_timestamp,
                    include_io=include_io,
                    include_dir=bool(dirs),
                    include_cache=bool(include_cache),
                )
                + "\n"
            )
        elif log_format == "jsonl":
            if command is None:
                try:
                    cmdline = pr.cmdline()
                    command = " ".join(cmdline) if cmdline else None
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    command = None
            meta_record = {
                "type": "meta",
                "schema_version": 1,
                "psrecord_version": __version__,
                "pid": pid,
                "command": command,
                "started_at": datetime.fromtimestamp(start_time, tz=timezone.utc).isoformat(),
                "platform": sys.platform,
                "hostname": socket.gethostname(),
                "cpu_count": os.cpu_count(),
                "total_mem_bytes": psutil.virtual_memory().total,
                "interval_s": interval,
                "duration_s": duration,
                "include_children": bool(include_children),
                "include_io": bool(include_io),
                "include_cache": bool(include_cache),
                "include_dir": dirs,
            }
            f.write(json.dumps(meta_record, separators=(",", ":")) + "\n")
            f.flush()

    log = {}
    log["times"] = []
    log["cpu"] = []
    log["mem_real"] = []
    log["mem_virtual"] = []

    if include_io:
        log["read_count"] = []
        log["write_count"] = []
        log["read_bytes"] = []
        log["write_bytes"] = []
        log["read_mb"] = []
        log["write_mb"] = []
    if dirs:
        log["dir_size_mb"] = []
    if include_cache:
        log["mmap_rss_mb"] = []
        log["cache_size_gb"] = []

    try:
        # Start main event loop
        while True:

            with pr.oneshot():

                # Find current time
                current_time = time.time()
                elapsed_time = time.monotonic() - start_mono
                if use_timestamp:
                    time_stamp = datetime.fromtimestamp(current_time, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")

                try:
                    pr_status = pr.status()
                except psutil.NoSuchProcess:  # pragma: no cover
                    break

                # Check if process status indicates we should exit
                if pr_status in [psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD]:
                    print(f"Process finished ({elapsed_time:.2f} seconds)")
                    break

                # Check if we have reached the maximum time
                if duration is not None and elapsed_time > duration:
                    break

                # Get current CPU and memory
                try:
                    current_cpu = pr.cpu_percent()
                    # on macOS, memory_full_info() doesn't provide process-specific swap info
                    # and might also introduce latency.
                    if sys.platform == "linux":
                        current_mem = pr.memory_full_info()
                    else:
                        current_mem = pr.memory_info()
                except Exception:
                    break
                current_mem_real_bytes = current_mem.rss
                current_mem_virtual_bytes = current_mem.vms
                current_mem_swap_bytes = getattr(current_mem, "swap", 0)
                if include_cache:
                    try:
                        # Sum up the RSS for all memory-mapped files
                        current_mmap_rss = get_unique_path_mmap_rss(pr)
                    except (FileNotFoundError, OSError):
                        current_mmap_rss = 0.0

                if include_io:
                    counters = pr.io_counters()
                    read_count = counters.read_count
                    write_count = counters.write_count
                    read_bytes = counters.read_bytes
                    write_bytes = counters.write_bytes

                n_proc = 1
                children_details = []

                # Get information for children
                if include_children:
                    for child in all_children(pr):
                        with child.oneshot():
                            try:
                                child_cpu = child.cpu_percent()
                                current_cpu += child_cpu
                                if sys.platform == "linux":
                                    current_mem = child.memory_full_info()
                                else:
                                    current_mem = child.memory_info()
                                current_mem_real_bytes += current_mem.rss
                                current_mem_virtual_bytes += current_mem.vms
                                # macOS uses a compressed memory system and unified paging,
                                # so per-process swap is not easy to get
                                # on macOS, current.swap doesn't exist
                                current_mem_swap_bytes += getattr(current_mem, "swap", 0)
                                if include_cache:
                                    current_mmap_rss += get_unique_path_mmap_rss(child)
                                if include_io:
                                    counters = child.io_counters()
                                    read_count += counters.read_count
                                    write_count += counters.write_count
                                    read_bytes += counters.read_bytes
                                    write_bytes += counters.write_bytes
                                if log_format == "jsonl":
                                    children_details.append(
                                        {
                                            "pid": child.pid,
                                            "name": child.name(),
                                            "cpu_pct": child_cpu,
                                            "rss_bytes": current_mem.rss,
                                        }
                                    )
                                n_proc += 1
                            except (psutil.NoSuchProcess, psutil.AccessDenied):
                                continue

            current_mem_real = current_mem_real_bytes / BYTES_PER_MIB
            current_mem_virtual = current_mem_virtual_bytes / BYTES_PER_MIB
            current_mem_swap = current_mem_swap_bytes / BYTES_PER_MIB

            dir_sizes_bytes = {d: _get_dir_size_bytes(d) for d in dirs} if dirs else {}
            current_dir = sum(dir_sizes_bytes.values()) / BYTES_PER_MIB

            if include_cache:
                try:
                    vm = psutil.virtual_memory()
                    # System view of page cached memory
                    current_cache_bytes = getattr(vm, "cached", 0)
                except (FileNotFoundError, OSError):
                    current_cache_bytes = 0
                current_cache = current_cache_bytes / BYTES_PER_GIB
            else:
                current_cache_bytes = 0
                current_cache = 0.0

            if logfile:
                if log_format in ("plain", "csv"):
                    if use_timestamp:
                        time_str = time_stamp
                    elif log_format == "plain":
                        time_str = f"{elapsed_time:12.3f}"
                    else:
                        time_str = f"{elapsed_time}"

                    row = format_row(
                        log_format,
                        time_str=time_str,
                        n_proc=n_proc,
                        cpu_pct=current_cpu,
                        mem_real_mb=current_mem_real,
                        mem_virtual_mb=current_mem_virtual,
                        mem_swap_mb=current_mem_swap,
                        include_io=include_io,
                        read_count=read_count if include_io else 0,
                        write_count=write_count if include_io else 0,
                        read_mb=(read_bytes / BYTES_PER_MIB) if include_io else 0.0,
                        write_mb=(write_bytes / BYTES_PER_MIB) if include_io else 0.0,
                        include_dir=bool(dirs),
                        dir_size_mb=current_dir,
                        include_cache=bool(include_cache),
                        mmap_rss_mb=current_mmap_rss if include_cache else 0.0,
                        cache_size_gb=current_cache,
                    )
                    f.write(row + "\n")
                elif log_format == "jsonl":
                    mem_obj: dict[str, int] = {
                        "rss_bytes": current_mem_real_bytes,
                        "vms_bytes": current_mem_virtual_bytes,
                        "swap_bytes": current_mem_swap_bytes,
                    }
                    if include_cache:
                        mem_obj["mmap_rss_bytes"] = int(round(current_mmap_rss * BYTES_PER_MIB))
                    sample_record: dict[str, object] = {
                        "type": "sample",
                        "ts": datetime.fromtimestamp(current_time, tz=timezone.utc).isoformat(),
                        "elapsed_s": elapsed_time,
                        "nproc": n_proc,
                        "cpu_pct": current_cpu,
                        "mem": mem_obj,
                    }
                    if include_io:
                        sample_record["io"] = {
                            "read_count": read_count,
                            "write_count": write_count,
                            "read_bytes": read_bytes,
                            "write_bytes": write_bytes,
                        }
                    if dirs:
                        sample_record["dirs"] = dir_sizes_bytes
                    if include_cache:
                        sample_record["sys"] = {"page_cache_bytes": current_cache_bytes}
                    if include_children:
                        sample_record["children"] = children_details
                    f.write(json.dumps(sample_record, separators=(",", ":")) + "\n")
                f.flush()

            if interval is not None:
                time.sleep(interval)

            # If plotting, record the values
            if plot:
                log["times"].append(elapsed_time)
                log["cpu"].append(current_cpu)
                log["mem_real"].append(current_mem_real)
                log["mem_virtual"].append(current_mem_virtual)
                if include_io:
                    log["read_count"].append(read_count)
                    log["write_count"].append(write_count)
                    log["read_bytes"].append(read_bytes)
                    log["write_bytes"].append(write_bytes)
                    log["read_mb"].append(read_bytes / BYTES_PER_MIB)
                    log["write_mb"].append(write_bytes / BYTES_PER_MIB)
                if dirs:
                    log["dir_size_mb"].append(current_dir)
                if include_cache:
                    log["mmap_rss_mb"].append(current_mmap_rss)
                    log["cache_size_gb"].append(current_cache)

    except KeyboardInterrupt:  # pragma: no cover
        pass
    finally:
        # close the logfile, if it's not stdout
        if logfile and logfile != "<stdout>" and f is not None:
            f.close()

    if plot:
        save_plot(log, plot)
