"""Command line: run the demo only. There is deliberately no way to give an address."""

import argparse
from datetime import datetime

from audit_studio import cli as audit_cli
from audit_studio import retention
from audit_studio.observation import InputRefused
from live_scanner import demo_shop
from live_scanner.fixture_network import FixtureNetwork
from live_scanner.report import analyze_in_memory
from live_scanner.scanner import ScanRefused, scan


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m live_scanner",
        description="Demo of the live scanner on a built-in fictional shop. "
                    "To audit a real website, use audit_app.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="scan the built-in fictional shop and report")
    demo.add_argument("--run-name", help="folder name under audit-results/")
    return parser


def run_demo(run_name):
    run_name = run_name or "live-demo-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    audit_cli.check_run_name(run_name)  # refuse a bad name before doing any work
    audit_cli.say("SYNTHETIC DEMO: scanning a fictional shop served by this computer.")
    with FixtureNetwork(demo_shop.SITES) as network:
        outcome = scan(demo_shop.URL, [demo_shop.HOST], network)
    audit_cli.say(f"Requests recorded: {len(outcome.observation['requests'])}. "
                  f"Stopped only by the proxy: {outcome.proxy_only}.")
    return analyze_in_memory(outcome.observation, run_name)


def main(argv=None):
    try:
        arguments = build_parser().parse_args(argv)
    except SystemExit as stop:
        return stop.code
    try:
        return run_demo(arguments.run_name)
    except (ScanRefused, InputRefused, retention.UnsafeLocation, RuntimeError) as problem:
        audit_cli.say(f"Refused: {problem}")
        return audit_cli.EXIT_REFUSED
    except OSError:
        audit_cli.say("Refused: a file or folder could not be read or written.")
        return audit_cli.EXIT_REFUSED
