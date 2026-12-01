import tomllib
from pathlib import Path

import polars as pl
import pytest

from goshdriver.config import (
    DrugFileConfig,
    DrugsConfig,
    DrugSourceConfig,
    PicanetConfig,
    load_config_section,
)
from goshdriver.drugs import map_caboodle_drug_names


def load_config[T](
    tmp_path: Path,
    content: str,
    section: str,
    cls: type[T],
    *,
    validate_paths: bool = False,
) -> T:
    path = tmp_path / "config.toml"
    path.write_text(content, encoding="utf-8")
    return load_config_section(path, section, cls, validate_paths=validate_paths)


def test_loads_section_and_converts_path(tmp_path: Path) -> None:
    """A valid PICANet section converts its location to a Path."""
    result = load_config(tmp_path, '[picanet]\nlocation = "data.csv"\n', "picanet", PicanetConfig)

    assert result.location == Path("data.csv")
    assert isinstance(result.location, Path)


def test_loads_nested_drug_sources_with_bolus_infusion(tmp_path: Path) -> None:
    """Nested drug sources load bolus and infusion file configurations."""
    result = load_config(
        tmp_path,
        '[drugs.carevue.bolus]\nlocation = "bolus.csv"\n'
        '[drugs.carevue.infusion]\nlocation = "infusion.csv"\n'
        '[drugs.caboodle]\n',
        "drugs",
        DrugsConfig,
    )

    assert isinstance(result.carevue, DrugSourceConfig)
    assert isinstance(result.carevue.bolus, DrugFileConfig)
    assert isinstance(result.carevue.infusion, DrugFileConfig)
    assert result.carevue.bolus.location == Path("bolus.csv")
    assert result.carevue.infusion.location == Path("infusion.csv")


@pytest.mark.parametrize("source", ["carevue", "caboodle"])
@pytest.mark.parametrize("kind", ["bolus", "infusion"])
def test_missing_optional_drug_uses_default(
    tmp_path: Path, source: str, kind: str
) -> None:
    """Omitted drug sections have empty file configurations."""
    other_source = "caboodle" if source == "carevue" else "carevue"
    other_kind = "infusion" if kind == "bolus" else "bolus"
    result = load_config(
        tmp_path,
        f"[drugs.{source}.{other_kind}]\n[drugs.{other_source}]\n",
        "drugs",
        DrugsConfig,
        validate_paths=True,
    )
    drug_file = getattr(getattr(result, source), kind)
    assert isinstance(drug_file, DrugFileConfig)
    assert drug_file.location is None
    assert drug_file.mapping is None


def test_missing_drug_sections_have_independent_defaults(tmp_path: Path) -> None:
    """Default drug file configurations are independent."""
    result = load_config(tmp_path, "[drugs.carevue]\n[drugs.caboodle]\n", "drugs", DrugsConfig)
    result.carevue.bolus.mapping = {"pattern": "name"}
    assert result.carevue.infusion.mapping is None
    assert result.caboodle.bolus.mapping is None


def test_loads_caboodle_mapping_and_uses_its_order(tmp_path: Path) -> None:
    """Caboodle mapping rules are loaded and applied in order."""
    result = load_config(
        tmp_path,
        "[drugs.carevue]\n"
        "[drugs.caboodle.bolus]\n"
        "[drugs.caboodle.infusion]\n"
        "[drugs.caboodle.infusion.mapping]\n"
        "'^DRUG\\s+.*' = 'INTERMEDIATE'\n"
        "'^INTERMEDIATE$' = 'CUSTOM'\n",
        "drugs",
        DrugsConfig,
    )

    assert isinstance(result.caboodle, DrugSourceConfig)
    assert isinstance(result.caboodle.infusion, DrugFileConfig)
    mapping = result.caboodle.infusion.mapping
    assert mapping is not None
    mapped = map_caboodle_drug_names(pl.DataFrame({"drug_name": ["DRUG 10mg"]}), mapping)
    assert mapped.to_list() == ["CUSTOM"]


def test_example_config_picanet_location() -> None:
    """The example PICANet section loads with a path location."""
    result = load_config_section(
        Path(__file__).with_name("config.toml"), "picanet", PicanetConfig
    )
    assert isinstance(result.location, Path)


def test_example_config_drug_locations() -> None:
    """The example drug sections load their configured path locations."""
    result = load_config_section(
        Path(__file__).with_name("config.toml"), "drugs", DrugsConfig
    )
    assert isinstance(result.carevue.bolus.location, Path)
    assert isinstance(result.carevue.infusion.location, Path)
    assert isinstance(result.caboodle.bolus.location, Path)


def test_example_config_drug_mapping() -> None:
    """The example configuration maps Caboodle drug names."""
    result = load_config_section(Path(__file__).with_name("config.toml"), "drugs", DrugsConfig)
    mapping = result.caboodle.bolus.mapping
    assert mapping is not None
    mapped = map_caboodle_drug_names(
        pl.DataFrame({"drug_name": ["PGD FUROSEMIDE 10mg", "MORPHINE 5mg"]}),
        mapping,
    )
    assert mapped.to_list() == ["FUROSEMIDE", "MORPHINE"]


@pytest.mark.parametrize(
    "mapping",
    ["mapping = 123\n", "[drugs.caboodle.infusion.mapping]\n'^DRUG' = 123\n"],
    ids=["not-a-table", "non-string-value"],
)
def test_rejects_invalid_drug_mappings(tmp_path: Path, mapping: str) -> None:
    """Invalid drug mappings are rejected."""
    with pytest.raises(TypeError, match="mapping"):
        load_config(
            tmp_path,
            "[drugs.carevue]\n[drugs.caboodle.infusion]\n" + mapping,
            "drugs",
            DrugsConfig,
        )


def test_missing_file_raises(tmp_path: Path) -> None:
    """Loading a missing configuration file raises an error."""
    with pytest.raises(FileNotFoundError):
        load_config_section(tmp_path / "missing.toml", "picanet", PicanetConfig)


def test_missing_section_raises(tmp_path: Path) -> None:
    """Loading a missing configuration section raises an error."""
    with pytest.raises(KeyError):
        load_config(tmp_path, '[other]\nvalue = "x"\n', "picanet", PicanetConfig)


def test_invalid_toml_raises(tmp_path: Path) -> None:
    """Invalid TOML raises a decoding error."""
    with pytest.raises(tomllib.TOMLDecodeError):
        load_config(tmp_path, '[picanet\nlocation = "data.csv"', "picanet", PicanetConfig)


def test_non_table_section_raises(tmp_path: Path) -> None:
    """A non-table configuration section raises a type error."""
    with pytest.raises(TypeError):
        load_config(tmp_path, 'picanet = "data.csv"\n', "picanet", PicanetConfig)


def test_picanet_path_validation_initvar(tmp_path: Path) -> None:
    """PICANet path validation accepts existing files and rejects missing ones."""
    location = tmp_path / "data.csv"
    location.touch()

    assert PicanetConfig(location, validate_paths=True).location == location
    with pytest.raises(FileNotFoundError):
        PicanetConfig(location.with_name("missing.csv"), validate_paths=True)


def test_drug_file_path_validation_initvar(tmp_path: Path) -> None:
    """Drug file path validation accepts existing files and rejects missing ones."""
    location = tmp_path / "bolus.csv"
    location.touch()

    result = DrugFileConfig(location=location, validate_paths=True)
    assert result.location == location
    assert isinstance(result.location, Path)

    with pytest.raises(FileNotFoundError):
        DrugFileConfig(location=location.with_name("missing.csv"), validate_paths=True)


def test_load_section_validates_picanet_paths_when_enabled(tmp_path: Path) -> None:
    """Loading validates PICANet paths when requested."""
    location = tmp_path / "missing.csv"
    content = f'[picanet]\nlocation = "{location.as_posix()}"\n'

    with pytest.raises(FileNotFoundError):
        load_config(tmp_path, content, "picanet", PicanetConfig, validate_paths=True)


def test_load_section_validates_nested_drug_paths_when_enabled(tmp_path: Path) -> None:
    """Loading validates nested drug file paths when requested."""
    location = tmp_path / "missing.csv"
    content = f'[drugs.carevue.bolus]\nlocation = "{location.as_posix()}"\n'

    with pytest.raises(FileNotFoundError):
        load_config(tmp_path, content, "drugs", DrugsConfig, validate_paths=True)
