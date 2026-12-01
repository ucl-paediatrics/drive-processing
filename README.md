# GOSH Driver

This project provides a Python library for loading and processing data from the Great Ormond Street Hospital (GOSH) PICANet, CareVue, and Caboodle datasets. It includes functions to load CSV files provided by the DRIVE team (so-called 'RDB' format) and process in to usable dataframes. 

Processing is based around polars dataframes, similar to pandas but with better performance and memory usage. 

## Prerequisites
You will need Python 3.11 or later installed on your system. The package uses `uv` for dependency management and virtual environment setup. Instructions for installing `uv` can be found on the [Astral Website](https://docs.astral.sh/uv/getting-started/installation/)

## Installation and local development
Clone the repository and set up a virtual environment using `uv` by running `uv sync`. This will install the required dependencies.


### Tests
Tests can be run with `uv run pytest`.

## Usage within a DRE
The package can be used within a DRE by simply uploading the entire folder. To run a script, open a terminal and navigate to the base directory (the folder containing `setup.py`), then run the script from the `scripts` directory (e.g. `python scripts/drugs.py`). The script will load the configuration from `config.toml` and process the data accordingly.

### Configuration
The included `config.toml` file is an example configuration file. Copy it to a new location and edit it to suit your data. The configuration file specifies the locations of the input CSV files and any drug-name mapping rules. Fields which will need to be edited are marked with `<DUMMY VALUE>`. This has been done to avoid accidentally committing sensitive information to the repository.

## Existing modules and scripts

### Drugs
This script uses the `[drugs]` section of the configuration file to load and process drug data from CareVue and Caboodle. It loads bolus and infusion data, joins it to PICANet admissions, and applies any drug-name mapping rules specified in the configuration.

Both the CareVue and Caboodle sections of the configuration file are will accept files representing bolus and infusion data. Bolus and infusion sections may be omitted; their
file configuration then has no location or mapping. Both source sections,
`drugs.carevue` and `drugs.caboodle`, are required. Drug-name rules are
optional and can be specified per file as regex-pattern-to-name entries:

```toml
[drugs.caboodle.bolus.mapping]
'^MORPHINE.*' = "MORPHINE"
'^(PGD )?FUROSEMIDE.*' = "FUROSEMIDE"
```
Rules use Polars regular expressions and are applied sequentially in TOML
order. The mapper logs overlapping and unmatched original names with counts;
unmatched names are preserved. An empty table matches nothing; omitting the
mapping leaves it as `None`. The Caboodle loader does not apply the mapping
automatically.

Pass the loaded mapping explicitly to the mapper:

```python
from goshdriver.config import DrugsConfig, load_config_section
from goshdriver.drugs import map_caboodle_drug_names

settings = load_config_section("config.toml", "drugs", DrugsConfig)
if settings.caboodle.bolus.mapping is not None:
    mapped_names = map_caboodle_drug_names(df, settings.caboodle.bolus.mapping)
```

No CareVue mapping is provided or implemented currently, as the CareVue data is already in a standardised format. The Caboodle mapping is provided to standardise the drug names to match those used in CareVue.


## Writing a new script
To write a new script, create a new Python file in the `scripts` directory. Existing scripts can be used as examples. The `goshdriver` package provides functions to load and process the data, which can be imported and used in your script.

Use `load_config_section` to load a section of a TOML configuration file into
its dataclass. Copy [the example configuration](goshdriver/config.toml) and
edit it to suit your data. 


## `gases.py`

This legacy code was used to extract blood gas data from the CareVue and Caboodle datasets. It will be replaced with a new module that provides a more robust and flexible way to extract blood gas data. The new module will be able to handle both CareVue and Caboodle data, and will provide a more consistent interface for extracting blood gas data.

Functions to process blood gas results. These are provided from both the lab, and POCT (flowsheets). Flowsheets have both carevue and caboodle data; lab has only caboodle data. 

The current functions were desigend to pull information about gas type (e.g. arterial, venous, mixed venous). Previous extractions did not include this information, and the workflow was... unclear...

Rather than re-extract, I built functions that determine what type of blood gas was taken, for all blood gases in the flowsheets and lab files. Unique values (defined by time and `project_id`) can then be easily reconciled to existing extractions. This matched 93% of the data, with good separation in sO2 / pO2 between types, as expected.