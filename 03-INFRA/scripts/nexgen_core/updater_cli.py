"""The command line of `nexgen update`: its options and what each one promises.

One job: build the argument parser. `updater.build_parser` stays the name `nexgen update --help` and the tests use.
"""
from __future__ import annotations

import argparse

from nexgen_core import update_channel
from nexgen_core.i18n import t


def build_parser(u) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nexgen-update",
        description=t("Check and deliberately install a released NeXgen Engine tag."),
    )
    parser.add_argument(
        "--check", "--dry-run", dest="check",
        action="store_true",
        help=t("check and show release notes without moving the installed branch"),
    )
    parser.add_argument("--yes", action="store_true", help=t("confirm the displayed update plan non-interactively"))
    parser.add_argument(
        "--allow-unverified",
        action="store_true",
        help=t("install even when the release signature cannot be verified (explicit opt-in, never default)"),
    )
    parser.add_argument(
        "--unattended",
        action="store_true",
        help=t(
            "apply a released update without a confirmation prompt, but only a "
            "patch-level jump (same major.minor); refuses a minor or major "
            "release instead of asking"
        ),
    )
    parser.add_argument(
        "--json", action="store_true",
        help=t("print one JSON object on stdout (from, to, updated, steps, rolled_back, doctor, error); the text goes to stderr"),
    )
    parser.add_argument("--target", metavar="vX.Y.Z", help=t("install this released tag instead of the newest one"))
    _add_channel(parser, u)
    return parser


def _add_channel(parser: argparse.ArgumentParser, u) -> None:
    parser.add_argument(
        "--channel",
        choices=update_channel.CHANNELS,
        default=None,
        help=t(
            "which NeXgen Engine this machine follows: stable (released tags, the default), "
            "nightly (the tip of developer, signed and green on the CI gates it "
            "requires) or beta (the newest signed commit the full nightly suite proved). "
            "The nightly and beta channels are closed on an installation whose private "
            "config does not open them. The choice is remembered; without the flag the remembered channel is used"
        ),
    )
    parser.add_argument(
        "--set-unattended-ceiling",
        choices=u.CEILINGS,
        help=t("remember on this machine how large a jump --unattended may take (a major one never), then exit"),
    )
