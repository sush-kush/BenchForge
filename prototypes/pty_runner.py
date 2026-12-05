"""Minimal Linux PTY feasibility prototype for BenchForge.

This is intentionally outside Click. It exercises the operating-system pieces a
future CliRunner backend would need: a controlling PTY, terminal sizing,
combined output, input, timeout handling, and deterministic cleanup.
``run_pty`` launches an argv subprocess; ``run_click_command_pty`` additionally
uses POSIX fork to invoke an in-memory Click command and demonstrates the
process-boundary limits on Click's Result metadata.
"""

from __future__ import annotations

from dataclasses import dataclass
import errno
import fcntl
import io
import os
import pickle
import select
import signal
import struct
import subprocess
import sys
import termios
import time
from typing import Mapping, Sequence


@dataclass(frozen=True)
class PtyResult:
    """Captured result from a PTY child process."""

    output: str
    returncode: int | None
    timed_out: bool
    encoding: str
    return_value: object | None = None
    exception_type: str | None = None
    exception_message: str | None = None
    metadata_complete: bool = False


def _set_size(fd: int, columns: int, rows: int) -> None:
    if columns <= 0 or rows <= 0:
        raise ValueError("columns and rows must be positive")
    winsize = struct.pack("HHHH", rows, columns, 0, 0)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)


def run_pty(
    argv: Sequence[str],
    *,
    input_bytes: bytes = b"",
    env: Mapping[str, str] | None = None,
    timeout: float = 5.0,
    columns: int = 80,
    rows: int = 24,
    encoding: str = "utf-8",
) -> PtyResult:
    """Run ``argv`` with stdin/stdout/stderr attached to one Linux PTY.

    The parent drains output with ``select`` so a verbose child cannot block on
    a full PTY buffer. On timeout the child process group receives SIGKILL and
    all descriptors are closed before returning.
    """
    if not argv:
        raise ValueError("argv must not be empty")
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    if os.name != "posix":
        raise OSError("the feasibility prototype requires a POSIX PTY")

    master, slave = os.openpty()
    _set_size(slave, columns, rows)
    child_env = None if env is None else dict(env)
    process: subprocess.Popen[bytes] | None = None
    chunks: list[bytes] = []
    # Ctrl-D is interpreted as EOF by a PTY in its default canonical mode.
    # Sending it after the requested bytes lets commands that read stdin finish
    # without closing the master (which would also lose output draining).
    pending_input = memoryview(input_bytes + b"\x04")
    timed_out = False

    try:
        process = subprocess.Popen(
            list(argv),
            stdin=slave,
            stdout=slave,
            stderr=slave,
            env=child_env,
            start_new_session=True,
            close_fds=True,
        )
        os.close(slave)
        slave = -1
        deadline = time.monotonic() + timeout
        input_closed = False

        while True:
            if process.poll() is not None and input_closed:
                # Drain any bytes already buffered by the PTY before exiting.
                readable, _, _ = select.select([master], [], [], 0)
                if not readable:
                    break

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                os.killpg(process.pid, signal.SIGKILL)
                break

            readable, writable, _ = select.select(
                [master], [] if input_closed else [master], [], min(remaining, 0.05)
            )
            if master in writable and not input_closed:
                try:
                    written = os.write(master, pending_input)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    written = len(pending_input)
                pending_input = pending_input[written:]
                if not pending_input:
                    input_closed = True

            if master in readable:
                try:
                    chunk = os.read(master, 65536)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        chunk = b""
                    else:
                        raise
                if chunk:
                    chunks.append(chunk)
                elif process.poll() is not None:
                    break

        if timed_out and process.poll() is None:
            process.wait(timeout=1)
        else:
            process.wait(timeout=max(0.1, timeout))
    finally:
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=1)
        if slave != -1:
            os.close(slave)
        os.close(master)

    return PtyResult(
        output=b"".join(chunks).decode(encoding, errors="backslashreplace"),
        returncode=process.returncode if process is not None else None,
        timed_out=timed_out,
        encoding=encoding,
    )


def run_click_command_pty(
    cli: object,
    args: Sequence[str],
    *,
    input_bytes: bytes = b"",
    timeout: float = 5.0,
    columns: int = 80,
    rows: int = 24,
    encoding: str = "utf-8",
) -> PtyResult:
    """Fork and invoke an in-memory Click command under a PTY.

    This Linux-only experiment proves the fork architecture can see the
    parent's Click object without serializing the command. It deliberately
    reports only pickleable return values and exception type/message: a full
    Click ``Result`` also contains traceback state and arbitrary Python objects,
    which cannot generally cross the process boundary.
    """
    if os.name != "posix":
        raise OSError("the feasibility prototype requires a POSIX PTY")
    if timeout <= 0:
        raise ValueError("timeout must be positive")

    master, slave = os.openpty()
    _set_size(slave, columns, rows)
    metadata_read, metadata_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(master)
            os.close(metadata_read)
            os.setsid()
            os.dup2(slave, 0)
            os.dup2(slave, 1)
            os.dup2(slave, 2)
            if slave > 2:
                os.close(slave)
            # Fork inherits Python's stream objects, which may still point at
            # the parent test harness. Rebind them after dup2 so Click's
            # text streams observe the PTY rather than the parent's capture.
            sys.stdin = io.TextIOWrapper(os.fdopen(0, "rb", buffering=0), encoding=encoding)
            sys.stdout = io.TextIOWrapper(
                os.fdopen(1, "wb", buffering=0), encoding=encoding, line_buffering=True
            )
            sys.stderr = io.TextIOWrapper(
                os.fdopen(2, "wb", buffering=0), encoding=encoding, line_buffering=True
            )

            metadata: dict[str, object] = {}
            try:
                # Import only in the child so this helper remains usable with
                # the Click source checkout supplied through PYTHONPATH.
                result = cli.main(args=list(args), standalone_mode=False)  # type: ignore[attr-defined]
                metadata["return_value"] = result
                metadata["return_value_pickleable"] = True
            except SystemExit as exc:
                metadata["exception_type"] = type(exc).__name__
                metadata["exception_message"] = str(exc)
                metadata["exit_code"] = exc.code
            except BaseException as exc:  # pragma: no cover - exercised by test
                metadata["exception_type"] = type(exc).__name__
                metadata["exception_message"] = str(exc)
                metadata["exit_code"] = 1

            try:
                payload = pickle.dumps(metadata, protocol=pickle.HIGHEST_PROTOCOL)
            except Exception as exc:
                payload = pickle.dumps(
                    {
                        "metadata_error": f"{type(exc).__name__}: {exc}",
                        "return_value_pickleable": False,
                    },
                    protocol=pickle.HIGHEST_PROTOCOL,
                )
            os.write(metadata_write, payload)
        finally:
            os.close(metadata_write)
            os._exit(0)

    os.close(slave)
    os.close(metadata_write)
    chunks: list[bytes] = []
    pending_input = memoryview(input_bytes + b"\x04")
    input_closed = False
    timed_out = False
    deadline = time.monotonic() + timeout
    status: int | None = None
    try:
        while True:
            waited_pid, status = os.waitpid(pid, os.WNOHANG)
            child_done = waited_pid == pid
            if child_done and input_closed:
                readable, _, _ = select.select([master], [], [], 0)
                if not readable:
                    break

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                try:
                    os.killpg(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                _, status = os.waitpid(pid, 0)
                break

            readable, writable, _ = select.select(
                [master], [] if input_closed else [master], [], min(remaining, 0.05)
            )
            if master in writable and not input_closed:
                try:
                    written = os.write(master, pending_input)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    written = len(pending_input)
                pending_input = pending_input[written:]
                input_closed = not pending_input

            if master in readable:
                try:
                    chunk = os.read(master, 65536)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    chunk = b""
                if chunk:
                    chunks.append(chunk)
                elif child_done:
                    break
    finally:
        if timed_out:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            os.close(master)
        finally:
            pass

    if not timed_out:
        if status is None:
            _, status = os.waitpid(pid, 0)

    metadata_bytes = b""
    while True:
        chunk = os.read(metadata_read, 65536)
        if not chunk:
            break
        metadata_bytes += chunk
    os.close(metadata_read)
    metadata: dict[str, object] = {}
    if metadata_bytes:
        try:
            metadata = pickle.loads(metadata_bytes)
        except Exception as exc:
            metadata = {"metadata_error": f"{type(exc).__name__}: {exc}"}
    exit_code = metadata.get("exit_code")
    returncode = (
        int(exit_code)
        if isinstance(exit_code, int)
        else os.waitstatus_to_exitcode(status if status is not None else 0)
    )
    return PtyResult(
        output=b"".join(chunks).decode(encoding, errors="backslashreplace"),
        returncode=returncode,
        timed_out=timed_out,
        encoding=encoding,
        return_value=metadata.get("return_value"),
        exception_type=(
            str(metadata["exception_type"])
            if "exception_type" in metadata
            else None
        ),
        exception_message=(
            str(metadata["exception_message"])
            if "exception_message" in metadata
            else None
        ),
        metadata_complete=bool(metadata) and "metadata_error" not in metadata,
    )
