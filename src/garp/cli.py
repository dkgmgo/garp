import os
import ast
import sys
import difflib
import logging
import argparse
import importlib
from pathlib import Path

from garp import GarpError, __version__
from garp.common.log import setup_logging

TOOLS_DIR = Path(__file__).parent / "tools"
TOOLS_PKG = "garp.tools"


def discover() -> dict[str, Path]:
    return {
        p.stem.replace("_", "-"): p
        for p in sorted(TOOLS_DIR.glob("*.py"))
        if not p.stem.startswith("_") and p.stem.isidentifier()
    }


def read_meta(path: Path) -> tuple[str, str]:
    """(alias, one-line summary) read from the tool source, without importing it."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as e:
        return "", f"<syntax error: {e.msg}, line {e.lineno}>"
    except UnicodeDecodeError:
        return "", "<not valid utf-8>"
    alias = ""
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "ALIAS" for t in node.targets)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            alias = node.value.value.strip().replace("_", "-")
    doc = ast.get_docstring(tree)
    return alias, doc.strip().splitlines()[0] if doc else ""


def aliases(tools: dict[str, Path], metas: dict[str, tuple[str, str]]) -> dict[str, str]:
    """alias -> tool name. A real tool name always wins over an alias; first alias wins on duplicates."""
    result = {}
    for name, (alias, _) in metas.items():
        if not alias or alias == name:
            continue
        if alias in tools or alias in result:
            print(f"warning: alias '{alias}' of tool '{name}' is already taken, ignored", file=sys.stderr)
            continue
        result[alias] = name
    return result


def print_tool_list(metas: dict[str, tuple[str, str]], alias_of: dict[str, str]) -> None:
    labels = {name: name + (f" ({alias})" if alias_of.get(alias) == name else "") for name, (alias, _) in metas.items()}
    width = max((len(label) for label in labels.values()), default=0)
    print(f"garp {__version__}\n\nusage: garp <tool_name> [params]   (garp <tool_name> -h for details)\n\ntools:")
    for i, (name, (_, doc)) in enumerate(metas.items()):
        print(f"  {i+1}) {labels[name]:<{width}}  {doc}")


def load(name: str):
    module = importlib.import_module(f"{TOOLS_PKG}.{name.replace('-', '_')}")
    for attr in ("add_arguments", "run"):
        if not callable(getattr(module, attr, None)):
            raise SystemExit(f"tool '{name}' is broken: missing function {attr}()")
    return module


class _RaisingParser(argparse.ArgumentParser):
    """Argument errors raise GarpError instead of exiting (embedded mode)."""

    def error(self, message):
        raise GarpError(f"{self.prog}: error: {message}", 2)


def main(argv: list[str] | None = None, *, embedded: bool = False) -> int:
    """CLI entry point. embedded=True is for garp.run(): logging is left to the
    caller, and errors raise (GarpError, or the tool's own exception) instead of exiting.
    """
    argv = sys.argv[1:] if argv is None else argv
    tools = discover()
    metas = {name: read_meta(path) for name, path in tools.items()}
    alias_of = aliases(tools, metas)

    if not argv or argv[0] in ("-h", "--help", "list"):
        print_tool_list(metas, alias_of)
        return 0
    if argv[0] in ("-V", "--version"):
        print(__version__)
        return 0

    name = argv[0].replace("_", "-")
    name = alias_of.get(name, name)
    if name not in tools:
        hint = difflib.get_close_matches(name, [*tools, *alias_of], n=1)
        msg = f"unknown tool '{argv[0]}'" + (f" — did you mean '{hint[0]}'?" if hint else "")
        if embedded:
            raise GarpError(msg, 2)
        print(msg, file=sys.stderr)
        return 2

    try:
        module = load(name)
    except Exception:
        if embedded:
            raise
        setup_logging()
        logging.getLogger(name).exception("tool failed to load")
        return 1
    doc = (module.__doc__ or "").strip()
    parser = (_RaisingParser if embedded else argparse.ArgumentParser)(
        prog=f"garp {name}",
        description=doc,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    # Options shared by every tool, defined once here. Tools must not reuse -v/-q.
    shared = parser.add_mutually_exclusive_group()
    shared.add_argument("-v", "--verbose", action="count", default=0, help="-v info, -vv debug")
    shared.add_argument("-q", "--quiet", action="store_true", help="errors only")
    module.add_arguments(parser)

    args = parser.parse_args(argv[1:])
    if embedded:
        return int(module.run(args) or 0)
    setup_logging(args.verbose, args.quiet)
    try:
        return int(module.run(args) or 0)
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 1
    except Exception:
        logging.getLogger(name).exception("tool failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())