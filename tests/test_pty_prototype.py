import os
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "repos" / "click" / "src"))

import click
from prototypes.pty_runner import run_pty
from prototypes.pty_runner import run_click_command_pty


pytestmark = pytest.mark.skipif(os.name != "posix", reason="requires a POSIX PTY")


def _python(code: str, **kwargs):
    env = dict(os.environ)
    env.update(kwargs.pop("env", {}))
    return run_pty([sys.executable, "-c", code], env=env, **kwargs)


def test_pty_reports_tty_size_and_combines_output():
    result = _python(
        "import os, sys, shutil; "
        "print(f'tty={os.isatty(0)},{os.isatty(1)},{os.isatty(2)}'); "
        "print(f'size={shutil.get_terminal_size().columns}x{shutil.get_terminal_size().lines}'); "
        "print('err', file=sys.stderr)"
    , columns=101, rows=37)

    assert result.returncode == 0
    assert result.timed_out is False
    assert "tty=True,True,True" in result.output
    assert "size=101x37" in result.output
    assert "err" in result.output


def test_pty_sends_input_eof_and_preserves_encoding():
    result = _python(
        "import sys; data=sys.stdin.buffer.read(); print(data.hex())",
        input_bytes="café\n".encode("utf-8"),
    )

    assert result.returncode == 0
    assert "636166c3a90a" in result.output
    assert result.encoding == "utf-8"


def test_pty_timeout_kills_child_process_group():
    result = _python("import time; time.sleep(10)", timeout=0.1)

    assert result.timed_out is True
    assert result.returncode is not None


def test_fork_pty_invokes_an_in_memory_click_command():
    @click.command()
    def cli():
        click.echo(f"tty={click.get_text_stream('stdout').isatty()}")
        return {"answer": 42}

    result = run_click_command_pty(cli, [])

    assert result.returncode == 0
    assert "tty=True" in result.output
    assert result.return_value == {"answer": 42}
    assert result.exception_type is None
    assert result.metadata_complete is True


def test_fork_pty_reports_click_exception_metadata():
    @click.command()
    def cli():
        raise click.ClickException("failure")

    result = run_click_command_pty(cli, [])

    assert result.returncode == 1
    assert result.exception_type == "ClickException"
    assert result.exception_message == "failure"
    assert result.metadata_complete is True
