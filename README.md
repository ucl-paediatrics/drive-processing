# Contents
## `gases.py`

Functions to process blood gas results. These are provided from both the lab, and POCT (flowsheets). Flowsheets have both carevue and caboodle data; lab has only caboodle data. 

The current functions were desigend to pull information about gas type (e.g. arterial, venous, mixed venous). Previous extractions did not include this information, and the workflow was... unclear...

Rather than re-extract, I built functions that determine what type of blood gas was taken, for all blood gases in the flowsheets and lab files. Unique values (defined by time and `project_id`) can then be easily reconciled to existing extractions. This matched 93% of the data, with good separation in sO2 / pO2 between types, as expected.