"""Command line entry point.

    python -m ordersvc --store shop.json create_customer name="Ada" email=ada@example.com
    python -m ordersvc --store shop.json sales_summary

Parameters are ``key=value``; a value that parses as JSON is passed as that
JSON value, anything else as a string. Output is the handler envelope as JSON.
"""

import argparse
import json
import logging
import sys

from . import config
from .handlers import COMMANDS, handle
from .service import Service


def parse_params(pairs):
    params = {}
    for pair in pairs:
        key, sep, raw = pair.partition("=")
        if not sep or not key:
            raise SystemExit(f"parameter must look like key=value: {pair}")
        try:
            params[key] = json.loads(raw)
        except ValueError:
            params[key] = raw
    return params


def build_parser():
    parser = argparse.ArgumentParser(prog="ordersvc")
    parser.add_argument("--store", default=config.default_store_path(), help="path of the JSON data file")
    parser.add_argument("--actor", default=config.default_actor(), help="name recorded in the audit trail")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("command", choices=sorted(COMMANDS))
    parser.add_argument("params", nargs="*")
    return parser


def main(argv=None, out=None):
    out = out or sys.stdout
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, stream=sys.stderr)
    svc = Service.open(args.store, actor=args.actor)
    request = parse_params(args.params)
    request["command"] = args.command
    response = handle(svc, request)
    out.write(json.dumps(response, indent=2, sort_keys=True) + "\n")
    return 0 if response["ok"] else 1
