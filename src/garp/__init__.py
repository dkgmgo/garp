__version__ = "0.1.0"


class GarpError(Exception):
    """A garp tool failed when called with garp.run(). `code` is the CLI exit code."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def run(tool: str, *args) -> None:
    """Run a garp tool from Python, with the same arguments as the CLI.

    Raises GarpError on bad arguments or a tool error (the original exception
    if the tool crashes). Leaves logging to the caller: -v/-q have no effect,
    set the level of the "garp" logger instead.
    """
    from garp.cli import main

    try:
        code = main([tool, *map(str, args)], embedded=True)
    except SystemExit as e:
        if e.code in (None, 0):
            return
        if isinstance(e.code, int):
            raise GarpError(f"garp {tool} exited with code {e.code}", e.code) from None
        raise GarpError(str(e.code)) from None
    if code:
        raise GarpError(f"garp {tool} failed with exit code {code}", code)
