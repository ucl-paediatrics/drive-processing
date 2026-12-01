import logging
import tomllib
from dataclasses import InitVar, dataclass, field, is_dataclass
from pathlib import Path
from types import UnionType
from typing import Union, get_args, get_origin, get_type_hints

logger: logging.Logger = logging.getLogger(__name__)


def _convert_config_value(
    value: object, value_type: object, validate_paths: bool
) -> object:
    if value is None or value_type is None:
        return value

    origin = get_origin(value_type)
    if origin is Union or origin is UnionType:
        options = [option for option in get_args(value_type) if option is not type(None)]
        if len(options) == 1:
            return _convert_config_value(value, options[0], validate_paths)

    if value_type is Path:
        if not isinstance(value, (str, Path)):
            raise TypeError(f"Expected a string or Path for {value_type.__name__}.")
        return Path(value)

    if isinstance(value_type, type) and is_dataclass(value_type):
        if not isinstance(value, dict):
            raise TypeError(f"Expected a table for {value_type.__name__}.")
        return _build_config(value_type, value, validate_paths)

    return value


def _build_config[T](
    cls: type[T], values: dict[str, object], validate_paths: bool
) -> T:
    if not isinstance(values, dict):
        raise TypeError(f"Expected a table for {cls.__name__}.")
    type_hints = get_type_hints(cls)
    kwargs = {
        key: _convert_config_value(value, type_hints.get(key), validate_paths)
        for key, value in values.items()
    }
    if isinstance(type_hints.get("validate_paths"), InitVar):
        kwargs["validate_paths"] = validate_paths
    return cls(**kwargs)


def load_config_section[T](
    path: str | Path,
    section: str,
    cls: type[T],
    *,
    validate_paths: bool = False,
) -> T:
    """Load a specific section from a TOML configuration file."""
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        logger.error(f"Configuration file not found at {path}.")
        raise
    except tomllib.TOMLDecodeError as e:
        logger.error(f"Error decoding TOML file at {path}: {e}")
        raise

    if section not in data:
        logger.error(f"Section '{section}' not found in configuration file at {path}.")
        raise KeyError(f"Section '{section}' not found in configuration file.")

    return _build_config(cls, data[section], validate_paths)


@dataclass
class PicanetConfig:
    location: Path
    validate_paths: InitVar[bool] = False

    def __post_init__(self, validate_paths: bool) -> None:
        if not isinstance(self.location, Path):
            self.location = Path(self.location)
        if validate_paths and not self.location.exists():
            logger.error(f"PICANet file not found at {self.location}.")
            raise FileNotFoundError(f"PICANet file not found at {self.location}.")


@dataclass
class DrugFileConfig:
    location: Path | None = None
    mapping: dict[str, str] | None = None
    validate_paths: InitVar[bool] = False

    
    def __post_init__(self, validate_paths: bool) -> None:
        if self.mapping is not None and (
            not isinstance(self.mapping, dict)
            or any(
                not isinstance(pattern, str) or not isinstance(replacement, str)
                for pattern, replacement in self.mapping.items()
            )
        ):
            raise TypeError("Drug mapping must be a table of string patterns and replacements.")

        path = self.location
        if path is not None and not isinstance(path, Path):
            self.location = Path(path)
        if validate_paths and path is not None and not path.exists():
            logger.error(f"Drugs file not found at {path}.")
            raise FileNotFoundError(f"Drugs file not found at {path}.")

@dataclass
class DrugSourceConfig:
    bolus: DrugFileConfig = field(default_factory=DrugFileConfig)
    infusion: DrugFileConfig = field(default_factory=DrugFileConfig)
    validate_paths: InitVar[bool] = False

    def __post_init__(self, validate_paths: bool) -> None:
        if validate_paths:
            self.bolus.__post_init__(validate_paths)
            self.infusion.__post_init__(validate_paths)

@dataclass
class DrugsConfig:
    carevue: DrugSourceConfig
    caboodle: DrugSourceConfig