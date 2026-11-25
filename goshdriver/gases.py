'''DEPRECATED: This module is deprecated and will be removed in a future release.'''
'''Functions to extract and process blood gas specimen source data from 
   carevue and caboodle flowsheet and lab values tables.'''
from pathlib import Path

import polars as pl

BASE_PATH = Path('/home/workspace/files/')

BLOOD_GAS_FLOWSHEET = BASE_PATH / 'blood_gases' / 'Blood_gas_flowsheet_rows.csv'
BLOOD_GAS_LAB_VALUES = BASE_PATH / 'blood_gases' / 'Blood_gas_lab_components.csv'
BLOOD_GAS_OUTPUT_FILE = BASE_PATH / 'pAIC' / 'merged_gas_data' / 'merged_blood_gasses.csv'

def get_carevue_blood_gas_speciment_source_table() -> pl.DataFrame:
    """Returns carevue blood gas data - only exists in the flowsheet table."""

    # Map most of the free text options to standard types.
    # Mappings are applied in order first to last.
    mappings = {
        'mix': 'Mixed Venous',
        'mx': 'Mixed Venous',
        'mv': 'Mixed Venous',
        'art': 'Blood, Arterial',
        'abg': 'Blood, Arterial',
        'ven': 'Blood, Venous',
        'vbg': 'Blood, Venous',
        'cvvh': 'Blood, Venous',
        'cap': 'Blood, Capillary', 
        'cbg': 'Blood, Capillary', 
    }

    def build_nested_when(items: list[tuple[str, str]] , col_name:str='res_value') -> pl.Expr:
        """Generator that builds nested pl.when expressions from mappings."""
        if not items:
            return pl.lit('Unknown')

        key, value = items[0]
        remaining = items[1:]

        return pl.when(pl.col(col_name).str.contains(key)).then(pl.lit(value)).otherwise(
            build_nested_when(remaining, col_name) if remaining else pl.lit('Unknown')
        )

    # Get the freetext types
    blood_gas_flowsheet_types = pl.scan_csv(
        BLOOD_GAS_FLOWSHEET
    ).filter(
        pl.col('dre_data_source') == 'carevue',
        pl.col('var_type').is_in(
            ["Blood Gas Type.Gas Type (ABL)", "Blood Gas Type.Gas Type (iStat)"]
        )
    ).select(
        'project_id', 'chart_time', 'res_value'
    ).with_columns(
        pl.col('res_value').str.to_lowercase()
    )


    # Convert to standard types
    blood_gas_flowsheet_mapped_types = blood_gas_flowsheet_types.with_columns(
        build_nested_when(list(mappings.items())).alias('specimen_source')
    )

    # Drop the original res_value column and get unique entries
    blood_gas_flowsheet_mapped_types = blood_gas_flowsheet_mapped_types.drop(
        'res_value'
    ).unique()

    # Remove all entries with the exact same chart time and project ID,
    # as we won't be able to reconcile them to measurements
    blood_gas_flowsheet_mapped_types = blood_gas_flowsheet_mapped_types.group_by(
        ['project_id', 'chart_time']
    ).agg(
        pl.col('specimen_source').first().alias('specimen_source'),
        pl.len().alias('count')
    ).filter(
        pl.col('count') == 1
    ).select(
        'project_id', 'chart_time', 'specimen_source'
    )

    return blood_gas_flowsheet_mapped_types.collect()

def get_caboodle_flowsheet_blood_gases() -> pl.LazyFrame:
    """Returns caboodle blood gas data from the flowsheet table."""
    blood_gas_flowsheet = pl.scan_csv(
        BLOOD_GAS_FLOWSHEET
    ).filter(
        pl.col('dre_data_source') == 'caboodle'
    ).select(
        'project_id', 'TakenInstant', 'DisplayName'
    ).rename({
        'TakenInstant': 'chart_time',
        'DisplayName': 'var_type'
    })

    return blood_gas_flowsheet


def convert_caboodle_flowsheet_blood_gases_to_specimen_source_table(
    df: pl.DataFrame
) -> pl.DataFrame:
    """Converts caboodle flowsheet blood gas data to gas type entries."""
    mappings = {
        'Blood, Arterial': [
            "Systemic Arterial O2 Sat",
            "Norm. Arterial HCO3",
            "SaO2 (%)",
            "Arterial HCO3"	

        ],
        'Blood, Venous': [
            "SVO2 (%)",
        ],
        "Mixed Venous"	: [
            "SvO2 (%)",
            "SvO2",
            "ScvO2 (%)"	
        ],
        "Other": [
            "c Base",
            "c Na+",	
            "c Cl-",	
            "c K+",	
            "c Glu",	
            "c HCO3",	
            "Hct c",	
            "c Ca2+",	
            "c Lac",
        ],
        "Unknown": [
            "Total haemoglobin (Hb)", 
            "pH", 
            "pO2",
            "pCO2",
            "sO2",
            "pCO2 (T)",
            "pH (T)",
            "pO2 (T)"
        ]
    }
    reverse_mappings = {test: gas_type for gas_type, tests in mappings.items() for test in tests}

    # Get the specimen source from the var_type using the mappings for each test
    #  Defined by unique combination of project_id, chart_time, and specimen_source
    df = df.with_columns(
        pl.col('var_type').replace(reverse_mappings).alias('specimen_source')
    ).drop(
        'var_type'
    ).unique()

    # Drop entries where there are multiple specimen sources for the same project_id and chart_time,
    #  as we can't reconcile them
    df = df.group_by(
        ['project_id', 'chart_time']
    ).agg(
        pl.col('specimen_source').first().alias('specimen_source'),
        pl.len().alias('count')
    ).filter(
        pl.col('count') == 1
    ).select(
        'project_id', 'chart_time', 'specimen_source'
    )

    return df

def get_caboodle_blood_gas_specimen_source_table() -> pl.DataFrame:
    """Returns caboodle blood gas data from the flowsheet table."""
    caboodle_flowsheet_blood_gases = get_caboodle_flowsheet_blood_gases()
    return convert_caboodle_flowsheet_blood_gases_to_specimen_source_table(
        caboodle_flowsheet_blood_gases.collect()
    )

def get_lab_blood_gas_specimen_source_table() -> pl.DataFrame:
    """Returns caboodle blood gas data from the lab values table."""
    lab_values = pl.scan_csv(
        BLOOD_GAS_LAB_VALUES,
        infer_schema=False
    )

    # Just to reassure ourselves that there is no carevue data in the lab values table
    data_sources = lab_values.select(
        'dre_data_source'
    ).collect()['dre_data_source'].unique().to_list()

    print(f"Data sources in blood gas lab values: {', '.join(data_sources)}")

    # Get blood gas lab values. We only want the ABL90 and I-STAT tests
    # (the blood gas analysers that are used)
    blood_gas_lab_values = lab_values.select(
        'project_id', 'collected_datetime', 'TestName', 'SpecimenSource'
    ).rename(
        {
            'collected_datetime': 'chart_time',
            'TestName': 'test_name',
            'SpecimenSource': 'specimen_source',
        }
    ).filter(
        pl.col('test_name').is_in(["Blood Gas: ABL90", "POCT BLOOD GAS: I-STAT"])
    ).unique(
    ).drop(
        'test_name'
    )

    # Fill null specimen sources with 'Unknown'
    blood_gas_lab_values = blood_gas_lab_values.fill_null(
        'Unknown'
    )

    # Remove all entries with the exact same chart time and project ID,
    #  as we won't be able to reconcile them to measurements
    blood_gas_lab_values = blood_gas_lab_values.group_by(
        ['project_id', 'chart_time']
    ).agg(
        pl.col('specimen_source').first().alias('specimen_source'),
        pl.len().alias('count')
    ).filter(
        pl.col('count') == 1
    ).select(
        'project_id', 'chart_time', 'specimen_source'
    )

    return blood_gas_lab_values.collect()
