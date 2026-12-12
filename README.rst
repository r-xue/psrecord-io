===========
psrecord-io
===========

.. note::

    ``psrecord-io`` is a fork of `astrofrog/psrecord
    <https://github.com/astrofrog/psrecord>`__, originally created by
    Thomas P. Robitaille. It provides the same ``psrecord`` CLI and
    Python API, and maintains the BSD-2-Clause license of the original
    project (see ``LICENSE``).

About
=====

``psrecord`` is a small utility that uses the
`psutil <https://github.com/giampaolo/psutil/>`__ library to record the CPU
and memory activity of a process. The package is still under development
and is therefore experimental.

The code is released under a Simplified BSD License, which is given in
the ``LICENSE`` file.

Fork Differences
================

Relative to upstream ``psrecord`` v1.4, ``psrecord-io`` adds:

- Performance improvements via `psutil.Process.oneshot()
  <https://psutil.readthedocs.io/en/latest/#psutil.Process.oneshot>`__
- Process swap usage, MMap RSS / OS PageCache (``--include-cache``),
  and multi-directory disk usage (``--include-dir``)
- ``NProc`` in plain-text logs and UTC timestamps (``--use-timestamp``)
- Structured ``--log-format jsonl`` output with run metadata,
  ``psrecord convert`` (CSV, plain text, multi-panel plots), and
  ``psrecord summary`` (text or ``--json``)
- Launched command exit-code propagation for CI and benchmark wrappers
- CalVer release tags (``vYYYY.MM.MICRO``) after ``v1.5.0`` to avoid
  version collisions with upstream ``psrecord``

Requirements
============

-  Python 3.10 and higher
-  `psutil <https://code.google.com/p/psutil/>`__ 5.6 or later
-  `matplotlib <http://www.matplotlib.org>`__ (optional, used for
   plotting)

Installation
============

To install, simply do::

    pip install psrecord-io

To install with the optional plotting dependencies, do::

    pip install psrecord-io[plot]

Both ``psrecord`` and ``psrecord-io`` provide the ``psrecord`` package
and CLI command, so do not install both in the same Python environment.

Usage
=====

Basics
------

To record the CPU and memory activity of an existing process to a file (use sudo for a root process):

::

    psrecord 1330 --log activity.txt

where ``1330`` is an example of a process ID which you can find with
``ps`` or ``top``. You can also use ``psrecord`` to start up a process
by specifying the command in quotes:

::

    psrecord "hyperion model.rtin model.rtout" --log activity.txt

Plotting
--------

To make a plot of the activity:

::

    psrecord 1330 --plot plot.png

This will produce a plot such as:

.. image:: https://github.com/astrofrog/psrecord/raw/master/screenshot.png

You can combine these options to write the activity to a file and make a
plot at the same time:

::

    psrecord 1330 --log activity.txt --plot plot.png

Duration and intervals
----------------------

By default, the monitoring will continue until the process is stopped.
You can also specify a maximum duration in seconds:

::

    psrecord 1330 --log activity.txt --duration 10

Finally, the process is polled as often as possible by default, but it
is possible to set the time between samples in seconds:

::

    psrecord 1330 --log activity.txt --interval 2

Subprocesses
------------

To include sub-processes in the CPU and memory stats, use:

::

    psrecord 1330 --log activity.txt --include-children

Log formats, timestamps, and extra metrics
------------------------------------------

Select the output format with ``--log-format`` (``plain``, ``csv``, or
``jsonl``), enable UTC ISO-8601 timestamps with ``--use-timestamp``,
or include I/O, cache, and one or more watched directories:

::

    psrecord 1330 --log run.jsonl --log-format jsonl \
        --include-children --include-io --include-cache \
        --include-dir /tmp/a --include-dir /tmp/b

Converting JSONL logs
---------------------

Convert a ``jsonl`` recording to ``csv``, ``plain``, or a PNG plot
(automatically including extra subplots when I/O, directory size, or
cache metrics are present):

::

    psrecord convert run.jsonl -f csv -o run.csv
    psrecord convert run.jsonl -f plain --use-timestamp
    psrecord convert run.jsonl --plot run.png

Summarizing JSONL logs and wrapping commands
--------------------------------------------

Print a compact summary (duration, peak memory, CPU, I/O, and directory
peaks) in plain text or JSON:

::

    psrecord summary run.jsonl
    psrecord summary run.jsonl --json

When launching a command directly, ``psrecord`` executes it without an
intermediate shell when possible (automatically enabling
``--include-children`` when shell syntax is used) and propagates
non-zero exit codes so it can wrap CI or benchmark steps without masking
failures:

::

    psrecord "python train.py" --log run.jsonl --log-format jsonl --include-io
    psrecord summary run.jsonl

Running tests
=============

To run tests, you will need `pytest <https://docs.pytest.org/en/latest/>`_. You can install it with::

    pip install pytest
    
You can then run the tests with::

    pytest psrecord

Reporting issues
================

Please report issues for ``psrecord-io`` in the `psrecord-io issue
tracker <https://github.com/r-xue/psrecord-io/issues>`__. For the
original upstream project, see `astrofrog/psrecord
<https://github.com/astrofrog/psrecord>`__.
