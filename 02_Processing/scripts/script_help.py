"""
File: script_help.py
Layer: 02_Processing / Shared helper
Responsibility: help text and plain-language argument errors for the run scripts
                (SHWX-00107).

Why this exists
---------------
Asking a script for help must never start a run. The Phase 0, Phase 1 and split
scripts take no arguments, so before this module they ignored "--help" and ran
the whole job. The loaders use argparse, but its bare "arguments are required"
line did not say what to type.

Three small tools, all standard library only (no config, no logging, no database,
no file access), so they are safe to call before anything else is imported:

  handle_help()         for scripts WITHOUT arguments. Prints the help text on
                        -h / --help, stops on any other argument, otherwise
                        returns and the script runs as before.
  confirm_or_exit()     for the loaders: asks whether the earlier step ran before a
                        real load, so files that were never split do not reach the
                        database.
  FriendlyParser and    for the loaders. A run with no arguments prints the full
  parse_or_show_help()  help screen, and a missing or unknown argument stops with
                        a plain sentence instead of argparse's own wording.
"""

import argparse
import sys

GUIDE = "07_Documentation/Run Guide.md"


def handle_help(script: str, help_text: str, argv: list[str] | None = None) -> None:
    """
    For a script that takes no arguments.

    - No arguments: return, the script runs as it always did.
    - -h or --help: print the help text, exit 0. Nothing else has run yet.
    - Anything else: print one plain sentence, exit 2. Nothing has run.
    """
    args = sys.argv[1:] if argv is None else argv
    if not args:
        return
    if any(a in ("-h", "--help") for a in args):
        print(help_text.rstrip() + f"\n\nFull run order: {GUIDE}")
        sys.exit(0)
    print(
        f"Nothing was run. {script} takes no arguments, but it was given: "
        f"{' '.join(args)}\n"
        f"Start it without arguments, or add --help to see what it does.",
        file=sys.stderr,
    )
    sys.exit(2)


def _plain(message: str) -> str:
    """Turn argparse's wording into a sentence that says what to do."""
    marker = "the following arguments are required: "
    if message.startswith(marker):
        return f"These required arguments are missing: {message[len(marker):]}."
    marker = "unrecognized arguments: "
    if message.startswith(marker):
        return f"These arguments are not known to this script: {message[len(marker):]}."
    return message[0].upper() + message[1:] + "." if message else "The arguments are not valid."


class FriendlyParser(argparse.ArgumentParser):
    """ArgumentParser whose errors say that nothing ran and where the help is."""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        sys.stderr.write(
            f"\nNothing was run. {_plain(message)}\n"
            f"Add --help to see every argument, with an example. "
            f"Full run order: {GUIDE}\n"
        )
        sys.exit(2)


def parse_or_show_help(parser: argparse.ArgumentParser, argv: list[str] | None = None):
    """Parse the arguments. With no arguments at all, print the help screen and exit 2."""
    args = sys.argv[1:] if argv is None else argv
    if not args:
        parser.print_help()
        sys.exit(2)
    return parser.parse_args(args)


def confirm_or_exit(lines: list[str], assume_yes: bool = False) -> None:
    """
    Ask a yes/no question before a real load. Only an explicit "y" or "yes" goes on.

    Enter, "n", anything else, or no way to read an answer (no terminal) stops the
    script before it has touched the database. --yes skips the question, for scripts
    and tests that cannot answer it.
    """
    if assume_yes:
        return
    print("\n".join(lines))
    try:
        answer = input("Continue with the load? [y/N]: ").strip().lower()
    except EOFError:
        print(
            "\nNothing was changed. No answer could be read because there is no terminal. "
            "In a script, add --yes after checking the earlier step yourself.",
            file=sys.stderr,
        )
        sys.exit(1)
    if answer not in ("y", "yes"):
        print(
            "\nStopped at your request. Nothing was changed. "
            "Run the earlier step first, then start this script again.",
            file=sys.stderr,
        )
        sys.exit(1)
