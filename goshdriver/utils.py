"""Shared utility functions for processing RDB files."""

import polars as pl


def move_column(df: pl.DataFrame, column_name: str, new_index: int) -> pl.DataFrame:
    """Moves a polars column to a new index in the DataFrame."""
    cols = df.columns
    if column_name not in cols:
        raise ValueError(f"Column '{column_name}' not found in DataFrame.")
    cols.remove(column_name)
    cols.insert(new_index, column_name)
    return df.select(cols)