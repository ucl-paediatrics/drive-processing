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

_CABOODLE_DRUGS_FORMAT: RDBSpec = {
    "dre_data_source": ("data_source", pl.Categorical),
    "project_id": ("project_id", pl.Utf8),
    "start_datetime": ("chart_datetime", pl.Datetime),
    "end_datetime": None, # Duplicate of start_datetime, but we will ensure they match in the validator.
    "prn_dose_amount": ("prn_dose_amount", pl.String), #TODO: Process
    "prn_dose": ("prn_dose", pl.String), #TODO: Process
    "drug_code": ("drug_code", pl.String), #TODO: Process
    "drug_name": ("drug_name", pl.String), #TODO: Process
    "bnf_section": ("bnf_section", pl.String), #TODO: Process
    "dose_amount": ("dose_amount", pl.String), #TODO: Process
    "formulation_code": ("formulation_code", pl.String), #TODO: Process
    "intended_frequency": ("intended_frequency", pl.String), #TODO: Process
    "dose": ("dose", pl.String), #TODO: Process
    "route_code": ("route_code", pl.Categorical), #TODO: Process
    "route_name": ("route_name", pl.Categorical),
    "indication": None, # Not needed
    "medication_order_type_code": None, # Not needed
    "medication_order_type_name": None, # Not needed
    "service_area": None, # Not needed
    "medication_admin_key": None, # Not needed
    "drug_code_national": ("drug_code_national", pl.UInt64),
    "drug_gpi": None, # Not needed
    "admin_seq": None, # Not needed
    "medication_order_mode_name": None, # Not needed
    "sched_admin_datetime": None, # Not needed - this is the scheduled administration time, but we will use the actual administration time instead.
}

def map_text_drug_doses(dose: pl.Series) -> tuple[pl.Series, ...]:
    """Maps a text-based drug dose to a numeric value and unit of measure.
    
    Examples:
    1.0mg -> value: 1.0, unit_of_measure: mg
    0.5 mL -> value: 0.5, unit_of_measure: mL
    1000 mcg -> value: 1000.0, unit_of_measure: mcg
    40mcg/kg/min -> value: 40.0, unit_of_measure: mcg/kg/min

    Args:
        dose (pl.Series): A Series containing the text-based drug doses.
    
    Returns:
        tuple[pl.Series, ...]: A tuple containing two Series: the first is the numeric value, and the second is the unit of measure.
    
    """

    return (
        dose.str.extract(r"([0-9]*\.?[0-9]+)").cast(pl.Float32).alias(dose.name + "_value"),
        dose.str.extract(r"([a-zA-Z/]+)").cast(pl.Categorical).alias(dose.name + "_unit_of_measure")
    )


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

def map_caboodle_drug_names(df: pl.DataFrame, mapping: dict[str, str]) -> pl.Series:
    """Map Caboodle drug names, warning about overlaps and unmatched names.

    Warnings include counts per original name in descending order. Patterns are
    checked against the original names, and nulls are unmatched.
    Replacements are applied sequentially; unmatched names are preserved.

    Args:
        df (pl.DataFrame): A DataFrame containing a `drug_name` column with the original drug names.
        mapping (dict[str, str]): Ordered regex patterns and their replacement names.

    Returns:
        pl.Series: A Series containing the mapped drug names, with the same index as the input DataFrame.
    """
    drug_name = pl.col("drug_name")
    match_exprs = [
        drug_name.str.contains(pattern).fill_null(False).cast(pl.UInt32)
        for pattern in mapping
    ]
    match_counts = pl.sum_horizontal(match_exprs) if match_exprs else pl.lit(0)
    matches = df.select(drug_name, match_counts.alias("_match_count"))
    for condition, description in (
        (pl.col("_match_count") > 1, "matched multiple patterns"),
        (pl.col("_match_count") == 0, "did not match any pattern"),
    ):
        affected = matches.filter(condition)
        if affected.height:
            name_counts = (
                affected.group_by("drug_name").len().sort("len", descending=True).rows()
            )
            logger.warning(
                "%d Caboodle drug name(s) %s: %s",
                affected.height, description, name_counts,
            )

    expr = pl.col('drug_name')
    for pattern, replacement in mapping.items():
        expr = expr.str.replace(pattern, replacement, literal=False)

    drug_name_mapped = df.select(expr).to_series().alias("drug_name_mapped")
    return drug_name_mapped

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


def load_caboodle_drugs(path: str | Path | None, **kwargs) -> pl.DataFrame:
    """Load the drug data from a CSV file in Caboodle format."""
    if not isinstance(path, (str, Path)):
        raise TypeError("Path must be a string or Path object.")
    
    logger.info(f"Loading Caboodle drug data from {path}")
    
    # Validated on the raw strings, so only one string -> datetime parse per column is needed.
    validators = {
        "start_end_datetimes_match": pl.col("start_datetime").eq_missing(pl.col("end_datetime")),
    }
    df = load_and_translate_rdb(
        path, _CABOODLE_DRUGS_FORMAT, preconversion_validators=validators, **kwargs
    )

    # For some reason, drug code is a float in the source data, so we read it in as a string and then convert to int via float.
    # This is a bit of a hack but it works, and it's preferable to a janky two stage casting specification in the RDBSpec. 
    df = df.with_columns(
        pl.col("drug_code").cast(pl.Float64).cast(pl.UInt64)
    )

    logger.debug(f"Loaded {len(df):,} rows of Caboodle drug data")
    if "dose" in df.columns or "dose_amount" in df.columns:
        logger.warning("Drug dose columns found in Caboodle data. The pipeline was built using data that did not contain these columns, so they will be ignored. Please check the data and update the pipeline if necessary.")

    dosage_columns = map_text_drug_doses(df["prn_dose"])
    return df.select(
        ['data_source', 'project_id', 'chart_datetime', 'drug_name', 'route_name']
    ).with_columns(
        dosage_columns
    )