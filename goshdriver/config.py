import logging
import tomllib
from dataclasses import InitVar, dataclass, is_dataclass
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
class DrugsLocationConfig:
    infusion: Path | None = None
    bolus: Path | None = None
    validate_paths: InitVar[bool] = False

    def __post_init__(self, validate_paths: bool) -> None:
        for attr in ['infusion', 'bolus']:
            path = getattr(self, attr)
            if path is not None and not isinstance(path, Path):
                path = Path(path)
                setattr(self, attr, path)
            if validate_paths and path is not None and not path.exists():
                logger.error(f"Drugs file '{attr}' not found at {path}.")
                raise FileNotFoundError(f"Drugs file '{attr}' not found at {path}.")


@dataclass
class DrugConfig:
    location: DrugsLocationConfig


@dataclass
class DrugsConfig:
    carevue: DrugConfig
