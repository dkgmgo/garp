import logging

import pytest

import garp
from garp import GarpError


@pytest.fixture
def src(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("1 2\n2 3\n")
    return path


def test_run_writes_output(tools_dir, src, tmp_path):
    out = tmp_path / "b.txt"
    assert garp.run("echo", src, "-o", out) is None
    assert out.read_text() == "1 2\n2 3\n"


def test_run_leaves_logging_alone(tools_dir, src, tmp_path):
    root = logging.getLogger()
    before = list(root.handlers), root.level
    garp.run("echo", src, "-o", tmp_path / "b.txt", "-vv")
    assert (list(root.handlers), root.level) == before


def test_run_unknown_tool(tools_dir):
    with pytest.raises(GarpError, match="did you mean 'echo'") as e:
        garp.run("ecko")
    assert e.value.code == 2


def test_run_bad_arguments(tools_dir, src):
    with pytest.raises(GarpError, match="not allowed with argument") as e:
        garp.run("echo", src, "-v", "-q")
    assert e.value.code == 2


def test_run_missing_input(tools_dir, tmp_path):
    with pytest.raises(GarpError, match="no such file or directory"):
        garp.run("echo", tmp_path / "nope.txt")


def test_run_tool_system_exit_message(tools_dir, src):
    (tools_dir / "quits.py").write_text(
        '"""Quits."""\ndef add_arguments(p): pass\ndef run(args): raise SystemExit("bad graph")\n'
    )
    with pytest.raises(GarpError, match="^bad graph$") as e:
        garp.run("quits")
    assert e.value.code == 1


def test_run_tool_nonzero_return(tools_dir):
    (tools_dir / "fails.py").write_text('"""Fails."""\ndef add_arguments(p): pass\ndef run(args): return 3\n')
    with pytest.raises(GarpError) as e:
        garp.run("fails")
    assert e.value.code == 3


def test_run_tool_crash_keeps_original_exception(tools_dir):
    (tools_dir / "crash.py").write_text('"""Crash."""\ndef add_arguments(p): pass\ndef run(args): raise KeyError("x")\n')
    with pytest.raises(KeyError):
        garp.run("crash")


def test_run_broken_tool_raises(tools_dir):
    (tools_dir / "broken.py").write_text('"""Broken."""\nimport nonexistent_mod_xyz\n')
    with pytest.raises(ModuleNotFoundError):
        garp.run("broken")


def test_run_help_returns(tools_dir, capsys):
    assert garp.run("echo", "-h") is None
    assert "usage: garp echo" in capsys.readouterr().out
