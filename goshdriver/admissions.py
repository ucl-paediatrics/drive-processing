from pathlib import Path

import polars as pl
from polars.datatypes.classes import DataTypeClass

# This dictionary specifies how to translate PICANet admissions data. 
# The format is: <PICANET_COLUMN_NAME>: (<DESIRED_COLUMN_NAME>, <DATA_TYPE>)
# Columns to drop are indicated by setting the value to None.
_PICANET_ADMISSIONS_FORMAT: dict[str, tuple[str, DataTypeClass] | None] = {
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
    "All.organ.support": ("organ_support", pl.Int32), #TODO: Clarify what this column represents. It looks like it is 30- the number of organ support free days, but this isn't always the case.
    "Organ.support.free.days.at.day.30": ("organ_support_free_days_at_day_30", pl.Int32),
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


def picanet_admissions(admissions_path: Path) -> pl.DataFrame:
    """Load the admissions data from a CSV file."""

    # Filter out columns that are set to None in the format dictionary - these will be dropped from the DataFrame.
    included_column_specs: dict[str, tuple[str, DataTypeClass]] = {
        k: v for k, v in _PICANET_ADMISSIONS_FORMAT.items() if v is not None
    }

    excluded_columns: list[str] = [k for k, v in _PICANET_ADMISSIONS_FORMAT.items() if v is None]

    schema_overrides: dict[str, DataTypeClass] = {
        k: v[1] for k, v in included_column_specs.items() 
            if v[1] is not pl.Boolean
        }

    rename_mapping: dict[str, str] = {
        k: v[0] for k, v in included_column_specs.items() 
    }

    df_picanet: pl.DataFrame = pl.read_csv(
        admissions_path, 
        null_values=["", "NA", "N/A"],
        schema_overrides=schema_overrides,
    ).with_columns(
        [pl.col(k).str.to_lowercase()
            .replace_strict(
            {"true": True, "1": True, "yes": True, "false": False, "0": False, "no": False},
            default=None, # Or omit default to raise an error on unmapped values
            return_dtype=pl.Boolean,
        ).alias(k) for k, v in included_column_specs.items() if v[1] is pl.Boolean]
    ).drop(
        excluded_columns
    ).rename(
        rename_mapping
    )
    return df_picanet