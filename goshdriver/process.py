#!/usr/bin/env python3
"""Command line tool to run data pipeline operations."""

import argparse
import logging
import sys

from goshdriver.config import Config

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(description="Process files or data.")
	parser.add_argument(
		"-v", "--verbose", action="store_true", help="enable debug logging"
	)
	parser.add_argument(
		"-c",
		"--config-file",
		type=str,
		default="config.toml",
		help="path to the configuration file (default: config.toml)",
	)
	return parser


def main(argv: list[str] | None = None) -> int:
	args = build_parser().parse_args(argv)
	logging.basicConfig(
		level=logging.DEBUG if args.verbose else logging.INFO,
		format="%(levelname)s: %(message)s",
	)
	logger.info("Command-line tool started")
	return 0


if __name__ == "__main__":
	sys.exit(main())
