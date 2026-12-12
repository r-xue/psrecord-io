import csv
import json
from datetime import datetime
import os
import subprocess
import sys

import psutil
import pytest

from ..main import all_children, main, monitor

TEST_CODE = """
import subprocess
p = subprocess.Popen('sleep 5'.split())
p.wait()
"""


def test_all_children(tmpdir):
    filename = tmpdir.join("test.py").strpath

    with open(filename, "w") as f:
        f.write(TEST_CODE)

    p = subprocess.Popen(f"{sys.executable} {filename}".split())

    import time

    time.sleep(1)

    pr = psutil.Process(p.pid)
    children = all_children(pr)
    assert len(children) > 0
    p.kill()


class TestMonitor:
    def setup_method(self, method):
        self.p = subprocess.Popen("sleep 10", shell=True)

    def teardown_method(self, method):
        self.p.kill()

    def test_simple(self):
        monitor(self.p.pid, duration=3)

    def test_simple_with_interval(self):
        monitor(self.p.pid, duration=3, interval=0.1)

    def test_with_children(self, tmpdir):
        # Test with current process since it has a subprocess (self.p)
        monitor(os.getpid(), duration=3, include_children=True)

    def test_logfile(self, tmpdir):
        filename = tmpdir.join("test_logfile").strpath
        monitor(self.p.pid, logfile=filename, duration=3)
        assert os.path.exists(filename)
        assert len(open(filename).readlines()) > 0

    def test_logfile_csv(self, tmpdir):
        filename = tmpdir.join("test_logfile.csv").strpath
        monitor(self.p.pid, logfile=filename, duration=3, log_format="csv")
        assert os.path.exists(filename)
        assert len(open(filename).readlines()) > 0
        with open(filename) as csvfile:
            data = csv.reader(csvfile)
            assert next(data) == ["elapsed_time", "nproc", "cpu", "mem_real", "mem_virtual", "mem_swap"]

    def test_logfile_timestamp(self, tmpdir):
        filename = tmpdir.join("test_logfile_ts").strpath
        monitor(self.p.pid, logfile=filename, duration=1, interval=0.2, use_timestamp=True)
        with open(filename) as f:
            lines = f.readlines()
        assert len(lines) > 1
        assert "Timestamp" in lines[0]
        assert "NProc" in lines[0]
        parts = lines[1].split()
        assert len(parts) == 6
        datetime.strptime(parts[0], "%Y-%m-%dT%H:%M:%S")

    def test_logfile_csv_timestamp(self, tmpdir):
        filename = tmpdir.join("test_logfile_ts.csv").strpath
        monitor(self.p.pid, logfile=filename, duration=1, interval=0.2, log_format="csv", use_timestamp=True)
        with open(filename) as csvfile:
            rows = list(csv.reader(csvfile))
        assert len(rows) > 1
        assert rows[0] == ["timestamp", "nproc", "cpu", "mem_real", "mem_virtual", "mem_swap"]
        datetime.strptime(rows[1][0], "%Y-%m-%dT%H:%M:%S")

    def test_plot(self, tmpdir):
        pytest.importorskip("matplotlib")
        filename = tmpdir.join("test_plot.png").strpath
        monitor(self.p.pid, plot=filename, duration=6)
        assert os.path.exists(filename)

    def test_main(self):
        sys.argv = [
            "psrecord",
            "--duration=3",
            f'"{sys.executable}" -c "import time; time.sleep(10)"',
        ]
        main()

    def test_main_by_id(self):
        sys.argv = ["psrecord", "--duration=3", str(os.getpid())]
        main()

    def test_main_use_timestamp(self, tmpdir):
        filename = tmpdir.join("test_main_ts.csv").strpath
        sys.argv = [
            "psrecord",
            "--duration=1",
            "--interval=0.2",
            "--use-timestamp",
            "--log-format=csv",
            f"--log={filename}",
            str(os.getpid()),
        ]
        main()
        with open(filename) as csvfile:
            rows = list(csv.reader(csvfile))
        assert len(rows) > 1
        assert rows[0][0] == "timestamp"
        datetime.strptime(rows[1][0], "%Y-%m-%dT%H:%M:%S")

    def test_logfile_jsonl_and_multi_dir(self, tmpdir):
        dir1 = tmpdir.mkdir("d1")
        dir2 = tmpdir.mkdir("d2")
        dir1.join("a.bin").write_binary(b"x" * 1024)
        dir2.join("b.bin").write_binary(b"y" * 2048)

        filename = tmpdir.join("test_logfile.jsonl").strpath
        monitor(
            os.getpid(),
            logfile=filename,
            duration=1,
            interval=0.2,
            log_format="jsonl",
            include_children=True,
            include_dir=[dir1.strpath, dir2.strpath],
        )
        with open(filename, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]

        assert len(records) >= 2
        meta = records[0]
        assert meta["type"] == "meta"
        assert meta["schema_version"] == 1
        assert meta["pid"] == os.getpid()
        assert meta["include_dir"] == [dir1.strpath, dir2.strpath]

        sample = records[1]
        assert sample["type"] == "sample"
        assert "ts" in sample and "elapsed_s" in sample
        assert sample["mem"]["rss_bytes"] > 0
        assert sample["dirs"] == {dir1.strpath: 1024, dir2.strpath: 2048}
        assert isinstance(sample["children"], list)

    def test_cli_multi_include_dir(self, tmpdir):
        dir1 = tmpdir.mkdir("cli_d1")
        dir2 = tmpdir.mkdir("cli_d2")
        dir1.join("a.txt").write("hello")
        dir2.join("b.txt").write("world!")

        filename = tmpdir.join("cli_multi.jsonl").strpath
        sys.argv = [
            "psrecord",
            "--duration=1",
            "--interval=0.2",
            "--log-format=jsonl",
            f"--include-dir={dir1.strpath}",
            f"--include-dir={dir2.strpath}",
            f"--log={filename}",
            str(os.getpid()),
        ]
        main()
        with open(filename, encoding="utf-8") as f:
            meta = json.loads(f.readline())
        assert meta["include_dir"] == [dir1.strpath, dir2.strpath]

    def test_convert_jsonl_cli(self, tmpdir):
        jsonl_path = tmpdir.join("run.jsonl").strpath
        dir_a = tmpdir.mkdir("conv_d1")
        dir_a.join("f.bin").write_binary(b"z" * (1024 * 1024))
        monitor(
            self.p.pid,
            logfile=jsonl_path,
            duration=1,
            interval=0.2,
            log_format="jsonl",
            include_dir=dir_a.strpath,
        )
        # Simulate a truncated trailing line from a hard kill
        with open(jsonl_path, "a", encoding="utf-8") as f:
            f.write('{"type":"sample","truncated":\n')

        csv_out = tmpdir.join("out.csv").strpath
        sys.argv = ["psrecord", "convert", jsonl_path, "-f", "csv", "--use-timestamp", "-o", csv_out]
        main()
        with open(csv_out, encoding="utf-8") as csvfile:
            rows = list(csv.reader(csvfile))
        assert len(rows) > 1
        assert rows[0] == ["timestamp", "nproc", "cpu", "mem_real", "mem_virtual", "mem_swap", "dir_size_mb"]
        datetime.strptime(rows[1][0], "%Y-%m-%dT%H:%M:%S")
        assert float(rows[1][6]) == pytest.approx(1.0)

        plain_out = tmpdir.join("out.txt").strpath
        sys.argv = ["psrecord", "convert", jsonl_path, "-f", "plain", "-o", plain_out]
        main()
        with open(plain_out, encoding="utf-8") as f:
            lines = f.readlines()
        assert len(lines) > 1
        assert "Elapsed time" in lines[0]
        assert "Dir size (MB)" in lines[0]

    def test_convert_jsonl_plot(self, tmpdir):
        pytest.importorskip("matplotlib")
        jsonl_path = tmpdir.join("run_plot.jsonl").strpath
        monitor(self.p.pid, logfile=jsonl_path, duration=1, interval=0.2, log_format="jsonl")
        plot_out = tmpdir.join("conv_plot.png").strpath
        sys.argv = ["psrecord", "convert", jsonl_path, "--plot", plot_out]
        main()
        assert os.path.exists(plot_out)

    def test_convert_jsonl_multipanel_plot(self, tmpdir):
        pytest.importorskip("matplotlib")
        d = tmpdir.mkdir("plot_dir")
        d.join("data.bin").write_binary(b"d" * 4096)
        jsonl_path = tmpdir.join("run_multi_plot.jsonl").strpath
        kwargs = {
            "logfile": jsonl_path,
            "duration": 1,
            "interval": 0.2,
            "log_format": "jsonl",
            "include_dir": d.strpath,
            "include_cache": True,
        }
        if sys.platform != "darwin":
            kwargs["include_io"] = True
        monitor(self.p.pid, **kwargs)
        plot_out = tmpdir.join("conv_multi_plot.png").strpath
        sys.argv = ["psrecord", "convert", jsonl_path, "--plot", plot_out]
        main()
        assert os.path.exists(plot_out)

    def test_summary_jsonl_cli(self, tmpdir, capsys):
        d = tmpdir.mkdir("sum_dir")
        d.join("a.bin").write_binary(b"x" * (512 * 1024))
        jsonl_path = tmpdir.join("sum.jsonl").strpath
        monitor(
            self.p.pid,
            logfile=jsonl_path,
            duration=1,
            interval=0.2,
            log_format="jsonl",
            include_dir=d.strpath,
        )
        sys.argv = ["psrecord", "summary", jsonl_path, "--json"]
        main()
        out = capsys.readouterr().out
        stats = json.loads(out)
        assert stats["samples"] > 0
        assert stats["pid"] == self.p.pid
        assert stats["dir_peak_mb"][d.strpath] == pytest.approx(0.5)

        sys.argv = ["psrecord", "summary", jsonl_path]
        main()
        text_out = capsys.readouterr().out
        assert "Samples" in text_out
        assert "Dir Peak" in text_out

    def test_main_exit_code_propagation(self):
        sys.argv = ["psrecord", f'"{sys.executable}" -c "import sys; sys.exit(3)"']
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 3

    @pytest.mark.skipif(sys.platform == "darwin", reason="Functionality not supported on MacOS")
    def test_io(self, tmpdir):
        monitor(os.getpid(), duration=3, include_io=True)


MEMORY_CODE = """
x = [0] * 20_000_000
import time
time.sleep(10)
"""


def max_logged_memory(filename):
    with open(filename) as f:
        rows = [line.split() for line in f.readlines()[1:]]
    return max(float(row[3]) for row in rows)


@pytest.mark.skipif(sys.platform == "win32", reason="Test relies on POSIX commands")
class TestLaunchedCommand:
    # When psrecord launches the command itself, the logged statistics
    # should be those of the command, not of an intermediate shell

    def setup_method(self, method):
        self.original_argv = sys.argv

    def teardown_method(self, method):
        sys.argv = self.original_argv

    def test_simple_command(self, tmpdir):
        script = tmpdir.join("memory.py").strpath
        with open(script, "w") as f:
            f.write(MEMORY_CODE)
        logfile = tmpdir.join("log.txt").strpath
        sys.argv = [
            "psrecord",
            f"{sys.executable} {script}",
            "--log",
            logfile,
            "--duration=3",
            "--interval=0.2",
        ]
        main()
        assert max_logged_memory(logfile) > 100

    def test_command_with_shell_syntax(self, tmpdir):
        script = tmpdir.join("memory.py").strpath
        with open(script, "w") as f:
            f.write(MEMORY_CODE)
        logfile = tmpdir.join("log.txt").strpath
        sys.argv = [
            "psrecord",
            f"sleep 0 && {sys.executable} {script}",
            "--log",
            logfile,
            "--duration=3",
            "--interval=0.2",
        ]
        main()
        assert max_logged_memory(logfile) > 100


def test_get_unique_path_mmap_rss_unsupported():
    from psrecord.main import get_unique_path_mmap_rss

    # Simulate platforms without psutil.Process.memory_maps (e.g. macOS)
    assert get_unique_path_mmap_rss(object()) == 0.0
