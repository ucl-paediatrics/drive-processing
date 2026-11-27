import tempfile
import tomllib
import unittest
from pathlib import Path

from goshdriver.config import (
    DrugConfig,
    DrugsConfig,
    DrugsLocationConfig,
    PicanetConfig,
    load_config_section,
)


class ConfigSectionTests(unittest.TestCase):
    def load[T](
        self, content: str, section: str, cls: type[T], *, validate_paths: bool = False
    ) -> T:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.toml"
            path.write_text(content, encoding="utf-8")
            return load_config_section(
                path, section, cls, validate_paths=validate_paths
            )

    def test_loads_section_and_converts_path(self) -> None:
        result = self.load('[picanet]\nlocation = "data.csv"\n', "picanet", PicanetConfig)

        self.assertEqual(result.location, Path("data.csv"))
        self.assertIsInstance(result.location, Path)

    def test_loads_nested_dataclasses_and_optional_paths(self) -> None:
        result = self.load(
            '[drugs.carevue]\n'
            'location.bolus = "bolus.csv"\n'
            'location.infusion = "infusion.csv"\n',
            "drugs",
            DrugsConfig,
        )

        self.assertIsInstance(result.carevue, DrugConfig)
        self.assertIsInstance(result.carevue.location, DrugsLocationConfig)
        self.assertEqual(result.carevue.location.bolus, Path("bolus.csv"))
        self.assertEqual(result.carevue.location.infusion, Path("infusion.csv"))

    def test_missing_optional_path_uses_default(self) -> None:
        result = self.load(
            '[drugs.carevue]\nlocation.bolus = "bolus.csv"\n',
            "drugs",
            DrugsConfig,
        )
        self.assertIsNone(result.carevue.location.infusion)

    def test_missing_file_raises(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.toml"
            with self.assertRaises(FileNotFoundError):
                load_config_section(path, "picanet", PicanetConfig)

    def test_missing_section_raises(self) -> None:
        with self.assertRaises(KeyError):
            self.load('[other]\nvalue = "x"\n', "picanet", PicanetConfig)

    def test_invalid_toml_raises(self) -> None:
        with self.assertRaises(tomllib.TOMLDecodeError):
            self.load('[picanet\nlocation = "data.csv"', "picanet", PicanetConfig)

    def test_non_table_section_raises(self) -> None:
        with self.assertRaises(TypeError):
            self.load('picanet = "data.csv"\n', "picanet", PicanetConfig)

    def test_picanet_path_validation_initvar(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory) / "data.csv"
            location.touch()

            self.assertEqual(
                PicanetConfig(location, validate_paths=True).location,
                location,
            )
            with self.assertRaises(FileNotFoundError):
                PicanetConfig(location.with_name("missing.csv"), validate_paths=True)

    def test_drug_location_path_validation_initvar(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory) / "bolus.csv"
            location.touch()

            result = DrugsLocationConfig(bolus=location, validate_paths=True)
            self.assertEqual(result.bolus, location)
            self.assertIsInstance(result.bolus, Path)

            with self.assertRaises(FileNotFoundError):
                DrugsLocationConfig(
                    bolus=location.with_name("missing.csv"),
                    validate_paths=True,
                )

    def test_load_section_validates_picanet_paths_when_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory) / "missing.csv"
            content = f'[picanet]\nlocation = "{location.as_posix()}"\n'

            with self.assertRaises(FileNotFoundError):
                self.load(content, "picanet", PicanetConfig, validate_paths=True)

    def test_load_section_validates_nested_drug_paths_when_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory) / "missing.csv"
            content = (
                "[drugs.carevue]\n"
                f'location.bolus = "{location.as_posix()}"\n'
            )

            with self.assertRaises(FileNotFoundError):
                self.load(content, "drugs", DrugsConfig, validate_paths=True)


if __name__ == "__main__":
    unittest.main()
