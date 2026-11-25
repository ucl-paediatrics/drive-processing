# Contents
## Configuration

`Config.from_toml(config_location)` loads a TOML file into a `Config` dataclass.
The `base_directory` is a `Path`; `picanet.location` is interpreted relative to
the `base_directory`. An absolute PICANet location is used directly.
For example:

```python
from goshdriver.config import Config

settings = Config.from_toml("config.toml")
print(settings.base_directory, settings.picanet.location)
```

The TOML file requires string values for `base_directory` and
`[picanet].location`, which are converted to `Path` objects. Missing or
incorrectly typed required fields raise an error.

## `gases.py`

Functions to process blood gas results. These are provided from both the lab, and POCT (flowsheets). Flowsheets have both carevue and caboodle data; lab has only caboodle data. 

The current functions were desigend to pull information about gas type (e.g. arterial, venous, mixed venous). Previous extractions did not include this information, and the workflow was... unclear...

Rather than re-extract, I built functions that determine what type of blood gas was taken, for all blood gases in the flowsheets and lab files. Unique values (defined by time and `project_id`) can then be easily reconciled to existing extractions. This matched 93% of the data, with good separation in sO2 / pO2 between types, as expected.