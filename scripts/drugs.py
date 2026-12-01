import logging
from pathlib import Path

import polars as pl

from goshdriver.admissions import join_to_admissions, picanet_admissions
from goshdriver.config import DrugsConfig, PicanetConfig, load_config_section
from goshdriver.drugs import load_carevue_drugs
from goshdriver.process import build_parser, parse_args

logger = logging.getLogger("goshdriver-drugs")


def process_drugs(config_path: str | Path) -> dict[str, pl.DataFrame]:
    picanet_config = load_config_section(
        config_path, "picanet", PicanetConfig, validate_paths=True
    )
    drugs_config = load_config_section(
        config_path, "drugs", DrugsConfig, validate_paths=True
    )

    admissions = picanet_admissions(picanet_config.location)

    logger.info("Loading CareVue Bolus Data")
    carevue_boluses = load_carevue_drugs(drugs_config.carevue.bolus.location)
    df_carevue_boluses = join_to_admissions(carevue_boluses, admissions)

    logger.info("Loading CareVue Infusion Data")
    carevue_infusions = load_carevue_drugs(drugs_config.carevue.infusion.location)
    df_carevue_infusions = join_to_admissions(carevue_infusions, admissions)

    return {
        "infusions": df_carevue_infusions,
        "boluses": df_carevue_boluses,
    }

if __name__ == "__main__":
    parser = build_parser("Process drug data")
    args = parse_args(parser)
    logger.info("Command-line tool 'drugs' started")

    results = process_drugs(args.config_file)
    logger.info(f"Processed {len(results['infusions']):,} infusion records and {len(results['boluses']):,} bolus records.")