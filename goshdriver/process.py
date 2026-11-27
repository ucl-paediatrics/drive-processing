#!/usr/bin/env python3
"""Command line tool scaffold for goshdriver."""

import argparse
import logging
import sys

logger = logging.getLogger(__name__)


def setup_logging(verbose: bool = False) -> None:
	"""Configures logging for all modules; each module should use `logging.getLogger(__name__)`."""
	logging.basicConfig(
		level=logging.DEBUG if verbose else logging.INFO,
		format="{asctime} | {levelname:<6} | {name:<25} | {message}",
    	datefmt="%Y-%m-%d %H:%M:%S",
    	style="{"
)


def build_parser(description: str) -> argparse.ArgumentParser:
	"""Builds the command-line argument parser with common arguments for goshdriver tools.
	
	Args:
		description (str): Description of the command-line tool.
	
	Returns:
		argparse.ArgumentParser: Scaffolded basic argument parser.
	
	"""
	parser = argparse.ArgumentParser(description=description)
	parser.add_argument(
		"-v", "--verbose", action="store_true", help="enable debug logging"
	)
	parser.add_argument(
		"-c",
		"--config-file",
		type=str,
		default="goshdriver/config.toml",
		help="path to the configuration file (default: config.toml)",
	)

	return parser

def parse_args(parser: argparse.ArgumentParser, argv: list[str] | None = None) -> argparse.Namespace:
	"""Parses command-line arguments and sets up logging."""
	args = parser.parse_args(argv)

	setup_logging(args.verbose)

	return args


def main(argv: list[str] | None = None) -> int:
	parser = build_parser("GOSH Driver Command Line Tool")
	# Add any additional arguments specific to the tool here, e.g.:
	# parser.add_argument("--some-option", type=str, help="Some option for the tool")
	args = parse_args(parser, argv)  # noqa: F841
	logger.info("Command-line tool <EXAMPLE> started")

	# Do something specific!
	return 0


if __name__ == "__main__":
	sys.exit(main())
