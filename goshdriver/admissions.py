import logging
from pathlib import Path

import polars as pl

from goshdriver.rdb import RDBSpec, load_and_translate_rdb
from goshdriver.utils import move_column

logger = logging.getLogger(__name__)

# This dictionary specifies how to translate PICANet admissions data. 
# The format is: <PICANET_COLUMN_NAME>: (<DESIRED_COLUMN_NAME>, <DATA_TYPE>)
# Columns to drop are indicated by setting the value to None.
_PICANET_ADMISSIONS_FORMAT: RDBSpec = {
    "": ("_index", pl.UInt32), # This is an index column that we don't need, but we will keep it for now in case we need to reference it later.
    "project_id": ("project_id", pl.Utf8),
    "AdDateTime": ("admission_datetime", pl.Datetime),
    "UnitDisDateTime": ("discharge_datetime", pl.Datetime),
    "Gest": ("gestational_age_weeks", pl.Int32),
    "weight_picanet": ("weight_kg", pl.Float32),
    "SexDescription": ("sex", pl.Categorical),
    "EthnicDescription": ("ethnicity", pl.Categorical),
    "EthnicOther": ("ethnicity_other", pl.Utf8),
    "PIM": ("pim_score", pl.Float32),
    "AdmType": ("admission_type", pl.Categorical),
    "PrimaryDiagnosisGroup": ("primary_diagnosis_group", pl.Categorical),
    "UnitDisStatusDescription": ("discharge_status", pl.Categorical),
    "adm_age_m": ("admission_age_months", pl.Int32),
    "los": ("length_of_stay_days", pl.Float32),
    "All.organ.support": ("organ_support", pl.Int32), # Total number of days of organ support during the admission.
    "Organ.support.free.days.at.day.30": ("organ_support_free_days_at_day_30", pl.Int32), # Number of days without organ support. This is max(30 - All.organ.support, 0), Sam thinks. 
    "RespiratorySupport": ("respiratory_support", pl.Boolean),
    "CardiovascularSupport": ("cardiovascular_support", pl.Boolean),
    "RenalSupport": ("renal_support", pl.Boolean),
    "NeurologySupport": ("neurology_support", pl.Boolean),
    "MetabolicSupport": ("metabolic_support", pl.Boolean),
    "OtherSupport": ("other_support", pl.Boolean),
    "osfd30": None, # This is a duplicate of "Organ.support.free.days.at.day.30" and will be dropped
    "AdDate": ('admission_date', pl.Date), # Think this is the hospital admission date rather than unit?
    "chart_time": ('chart_datetime', pl.Datetime), # Think this is the hospital admission datetime rather than unit?
    "weight_epr": ('weight_kg_epr', pl.Float32), # Weight pulled from the EPR system, may differ from PICANet weight
    "med_weight": None, # Think this is the medication weight, which will usually be the same as the EPR weight, so dropping for now
    "AdmWeight": ('admission_weight_kg', pl.Float32), # Weight at admission, may differ from PICANet weight
    "AdmWeight_med": None, # Think this is the admission medication weight, which will usually be the same as the EPR weight, so dropping for now
}


def picanet_admissions(admissions_path: Path, **kwargs) -> pl.DataFrame:
    """Load the admissions data from a CSV file."""
    logger.info(f"Loading PICANet admissions data from {admissions_path}")

    df_admissions =  load_and_translate_rdb(admissions_path, _PICANET_ADMISSIONS_FORMAT, **kwargs)

    df_admissions = df_admissions.drop_nulls(
        subset=['project_id', 'admission_datetime', 'discharge_datetime']
    ).unique(
        subset=['project_id', 'admission_datetime', 'discharge_datetime'], 
        keep='first'
    ).sort(
        by=['project_id', 'admission_datetime'], 
        descending=[False, False]
    ).with_columns(
        pl.format(
            "{}-{}",
            pl.col("project_id"),
            pl.int_range(1, pl.len() + 1).over("project_id")
        ).alias("admission_id")
    )
    
    return df_admissions

def join_to_admissions(
    df: pl.DataFrame, 
    admission_df: pl.DataFrame,
    timestamp_col: str='chart_datetime'

) -> pl.DataFrame:
    """Join a DataFrame to the admission DataFrame. 

    This filters out any rows that do not have a matching admission, as well as populating the rows with an admission ID. 

    Args:
        df (pl.DataFrame): The DataFrame to join to the admission DataFrame.
        admission_df (pl.DataFrame): The admission DataFrame, which must contain the columns specified by `on`, `admission_start_col`, and `admission_end_col`.
        timestamp_col (str): The column name in `df` for the timestamp. Defaults to 'chart_datetime'.
    """
    logger.info("Joining data to admissions")

    # Join on the project_id and filter to rows where the timestamp is within the admission window.

    admission_info = admission_df.select([
        'project_id', 
        'admission_datetime', 
        'discharge_datetime',
        'admission_id'
    ])

    joined_df = (
        df.join_where(
            admission_info,
            (pl.col('project_id') == pl.col('project_id_right')),
            (pl.col(timestamp_col) >= pl.col('admission_datetime')),
            (pl.col(timestamp_col) <= pl.col('discharge_datetime')),
            how='inner'
        )
    ).drop(
        ['project_id_right', 'admission_datetime', 'discharge_datetime']
    ).pipe(
        lambda df: move_column(df, 'admission_id', 2)
    )

    logger.debug(f"Joined {len(joined_df):,} rows to admissions data")
    logger.debug(f"Dropped {len(df) - len(joined_df):,} rows without matching admission")

    return joined_df