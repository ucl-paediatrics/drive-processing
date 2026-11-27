"""Data processing for drug information."""
import logging
from pathlib import Path

import polars as pl

from goshdriver.rdb import RDBSpec, load_and_translate_rdb

logger = logging.getLogger(__name__)

_CAREVUE_DRUGS_FORMAT: RDBSpec = {
    "dre_data_source": ("data_source", pl.Categorical),
    "project_id": ("project_id", pl.Utf8),
    "start_datetime": None,  # Duplicate of chartTime, but we will ensure they match in the validator.
    "end_datetime": None,  # Duplicate of chartTime, but we will ensure they match in the validator.
    "chartTime": ("chart_datetime", pl.Datetime),
    "episodeId": None, # Not sure what this is for, dropping for now. 
    "shortLabel": ("drug_name", pl.Categorical),
    "valueNumber": ("value", pl.Float32),
    "unitOfMeasure": ("unit_of_measure", pl.Categorical),
}



def map_carevue_drug_names(df: pl.DataFrame) -> pl.DataFrame:
    """Add a `route_category` column derived from the drug name prefix, and strip the prefix from `drug_name`."""
    route_rules = {
        "Infusion": r'^Drugs - Continuous Infusions: ',
        "Other": r'^Drugs - All Others: ',
    }
    # `drug_name` is Categorical, and string operations require String.
    drug_name = pl.col("drug_name").cast(pl.String)

    # Build the when/then chain from the last rule backwards, so the first rule takes priority.
    route_expr = pl.lit("Unknown")
    for label, pattern in reversed(route_rules.items()):
        route_expr = pl.when(drug_name.str.contains(pattern)).then(pl.lit(label)).otherwise(route_expr)

    return df.with_columns(
        route_expr.cast(pl.Categorical).alias("route_category"),
        drug_name.str.replace(r'^Drugs - [^:]+: ', "").cast(pl.Categorical).alias("drug_name"),
    )

# TODO (P3): Pivot over different entries (drug amount, concentration, infusion rate, etc.) to get a single row per drug administration. This will require some careful handling of the different units and types of measurements.
def load_carevue_drugs(path: str | Path |None, **kwargs) -> pl.DataFrame:
    """Load the drug data from a CSV file in CareVue format."""
    if not isinstance(path, (str, Path)):
        raise TypeError("Path must be a string or Path object.")
    
    logger.info(f"Loading CareVue drug data from {path}")
    
    # Validated on the raw strings, so only one string -> datetime parse per column is needed.
    validators = {
        "start_end_chart_datetimes_match": (
            pl.col("start_datetime").eq_missing(pl.col("end_datetime"))
            & pl.col("start_datetime").eq_missing(pl.col("chartTime"))
        ),
    }
    df = load_and_translate_rdb(
        path, _CAREVUE_DRUGS_FORMAT, preconversion_validators=validators, **kwargs
    ).pipe(
        map_carevue_drug_names
    )

    logger.debug(f"Loaded {len(df):,} rows of CareVue drug data")

    return df

