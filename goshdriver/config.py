import logging
import pprint
import tomllib
from dataclasses import dataclass
from pathlib import Path

logger: logging.Logger = logging.getLogger(__name__)


@dataclass
class PicanetConfig:
    location: Path

    def __post_init__(self) -> None:
        if not isinstance(self.location, Path):
            raise TypeError("picanet.location must be a Path")


@dataclass
class Config:
    base_directory: Path
    picanet: PicanetConfig

    @classmethod
    def from_toml(cls, path: str | None = None) -> "Config":
        if path is None:
            # Default to config.toml in the goshdriver directory
            package_dir = Path(__file__).parent
            configPath = package_dir / "config.toml"
        elif isinstance(path, str):
            configPath = Path(path)
            
        try:
            with open(configPath, "rb") as f:
                data = tomllib.load(f)
        except FileNotFoundError:
            logger.error("Configuration file not found.")
            raise
        except tomllib.TOMLDecodeError as e:
            logger.error(f"Error decoding TOML file: {e}")
            raise
        
        logger.info(f"Loading configuration from {path}")

        picanet = data["picanet"]
        if isinstance(picanet, dict) and "location" in picanet:
            picanet = {**picanet, "location": Path(picanet["location"])}

        return cls(
            base_directory=Path(data["base_directory"]),
            picanet=PicanetConfig(**picanet)
        )

    def __post_init__(self) -> None:
        if not isinstance(self.base_directory, Path):
            raise TypeError("base_directory must be a Path")
        if not isinstance(self.picanet, PicanetConfig):
            raise TypeError("picanet must be a PicanetConfig instance")
        if not self.picanet.location.is_absolute():
            self.picanet = PicanetConfig(
                    location=(self.base_directory / self.picanet.location).resolve()
            )
        logger.debug(f"Configuration content:\n{pprint.pformat(self)}")





