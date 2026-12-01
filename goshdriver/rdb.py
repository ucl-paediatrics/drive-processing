"""Shared functions for processing RDB files."""
import logging
from collections.abc import Mapping
from pathlib import Path

import polars as pl
from polars.datatypes.classes import DataTypeClass

logger: logging.Logger = logging.getLogger(__name__)

NA_VALUES = ["", "NA", "N/A", "#N/A"]

# The RDBSpec type is a dictionary designed to specify how to translate RDB files. 
#   The keys are the original column names in the source RDB file
#   The values are tuples containing the desired column name and the desired data type. 
#   If a column should be dropped, its value should be set to None.
type RDBSpec = dict[str, tuple[str, DataTypeClass] | None]


def _parse_string_column(name: str, dtype: DataTypeClass) -> pl.Expr:
    """Convert a raw string column to `dtype` (Polars does not allow `cast` from string to temporal types)."""
    col = pl.col(name)
    if dtype is pl.Datetime:
        return col.str.to_datetime()
    if dtype is pl.Date:
        return col.str.to_date()
    if dtype is pl.Time:
        return col.str.to_time()
    if dtype is pl.Boolean:
        return col.str.to_lowercase().replace_strict(
            {"true": True, "1": True, "yes": True, "false": False, "0": False, "no": False},
            default=None, # Or omit default to raise an error on unmapped values
            return_dtype=pl.Boolean,
        )
    return col.cast(dtype)


def _add_validity_columns(
        lf: pl.LazyFrame, validators: Mapping[str, pl.Expr] 
    ) -> pl.LazyFrame:
    """Add a Boolean column per validator. Returns the frame and a mapping of validator name -> column name."""
    lf = lf.with_columns([
        # fill_null(False): a null result (e.g. from `==` on a null) counts as a failure.
        expr.fill_null(False).alias(f"__valid__{name}")
        for name, expr in validators.items()
    ])
    return lf


def _report_and_drop_validity_columns(
        df: pl.DataFrame, path: str | Path
    ) -> pl.DataFrame:
    """Log the outcome of each validator, if present, then drop the validity columns."""
    validity_columns = [col for col in df.columns if col.startswith("__valid__")]
    for col in validity_columns:
        n_invalid = int((~df[col]).sum())
        name=col.replace("__valid__", "")
        if n_invalid:
            logger.warning(f"Validation '{name}' failed for {path}: {n_invalid} of {df.height:,} row(s) invalid")
        else:
            logger.debug(f"Validation '{name}' passed for {path} ({df.height:,} row(s))")
    return df.drop(validity_columns)


def load_and_translate_rdb(
        path: str | Path, 
        spec: RDBSpec, 
        limit: int | None = None,
        preconversion_validators: Mapping[str, pl.Expr] = {},
    ) -> pl.DataFrame:
    """Load an RDB file and translate its columns according to the provided specification.
    Args:
        path (str | Path): The path to the RDB file - this should be a CSV file with a header row.
        spec (RDBSpec): A dictionary specifying how to translate the columns of the RDB file. 
            The keys are the original column names, and the values are tuples containing the desired column name and the desired data type. 
            If a column should be dropped, its value should be set to None.
        limit (int | None): If given, only the first `limit` rows are loaded.
        preconversion_validators (Mapping[str, pl.Expr] | None): Named row-level checks, evaluated on the raw string values
            before any type conversion. Each expression must use the *source* column names and evaluate to a
            Boolean (True = row is valid; null counts as invalid). Use `eq_missing` to treat null == null as valid.
            A failing validator is logged as a warning with the number of invalid rows (loading still proceeds);
            a passing one is logged at info level.
    
    Returns:
        pl.DataFrame: A Polars DataFrame with the translated columns.
    
    """

    # Columns to keep.
    included_column_specs: dict[str, tuple[str, DataTypeClass]] = {
        k: v for k, v in spec.items() if v is not None
    }

    # Columns to drop. 
    excluded_columns: list[str] = [k for k, v in spec.items() if v is None]

    # How to cast included columns, excluding Boolean columns which will be handled separately.
    schema_overrides: dict[str, DataTypeClass] = {
        k: v[1] for k, v in included_column_specs.items() 
    }

    # Simple lookup dictionary to rename columns after loading the DataFrame.
    rename_mapping: dict[str, str] = {
        k: v[0] for k, v in included_column_specs.items() 
    }

    # With validators, every column is read as a raw string so the checks run on the source text.
    #   Expensive parsing (e.g. string -> datetime) is then done once, after validation, only for the columns kept.
    df: pl.DataFrame = pl.scan_csv( # Read in lazy frame
        path, null_values=NA_VALUES, infer_schema=False
    ).pipe( # Apply limit if given
        lambda lf: lf.limit(limit) if limit is not None else lf
    ).pipe( # Add validity columns for preconversion validators, if any
        lambda lf: _add_validity_columns(lf, preconversion_validators )
    ).with_columns( # Convert data types, after validation. 
        [_parse_string_column(k, dtype) for k, dtype in schema_overrides.items()]
    ).drop( # Drop any columns not included (e.g. those with None in the spec)
        excluded_columns
    ).rename( # Rename columns according to the spec
        rename_mapping
    ).collect(
    ).pipe( # Report on validity columns and drop them
        lambda df: _report_and_drop_validity_columns(df, path)
    )


    # Log a warning if we have any unexpected columns in the source data that were not specified in the spec. This may indicate a change in the source data format.
    unexpected_columns = [col for col in df.columns if col not in rename_mapping.values()]
    if unexpected_columns:
        logger.warning(f"Unexpected columns in {path}: {unexpected_columns}")

    # Log a warning if we are missing any expected columns in the source data that were specified in the spec. This may indicate a change in the source data format.
    missing_columns = [col for col in rename_mapping.values() if col not in df.columns]
    if missing_columns:
        logger.warning(f"Missing expected columns in {path}: {missing_columns}")

    # Drop all fields that are entirely null, as they are not useful and may indicate a problem with the source data.
    empty_columns = [col for col in df.columns if df[col].is_null().all()]
    if empty_columns:
        logger.warning(f"Dropping {len(empty_columns):,} empty column(s) from {path}: {empty_columns}")
        df = df.select(
            [pl.col(col) for col in df.columns if not col in empty_columns]
        )

    return df
