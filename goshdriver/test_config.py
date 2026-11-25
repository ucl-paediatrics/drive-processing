import dataclasses
import tempfile
import tomllib
import unittest
from pathlib import Path

from goshdriver.config import Config, PicanetConfig


class ConfigTests(unittest.TestCase):
    def load(self, content: str) -> Config:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.toml"
            path.write_text(content, encoding="utf-8")
            return Config.from_toml(str(path))

    def test_loads_nested_dataclasses(self) -> None:
        result = self.load('base_directory = "/workspace"\n[picanet]\nlocation = "data.csv"\n')
        self.assertTrue(dataclasses.is_dataclass(result))
        self.assertEqual(result.base_directory, Path("/workspace"))
        self.assertIsInstance(result.picanet.location, Path)
        self.assertEqual(result.picanet.location, (Path("/workspace") / "data.csv").resolve())

    def test_resolves_path_when_constructed_directly(self) -> None:
        picanet = PicanetConfig(Path("nested/../data.csv"))
        result = Config(Path("workspace"), picanet)
        self.assertEqual(result.picanet.location, (Path("workspace") / "data.csv").resolve())
        self.assertEqual(picanet.location, Path("nested/../data.csv"))

    def test_absolute_picanet_path_is_not_joined_to_base(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory) / "data.csv"
            result = Config(Path(directory) / "base", PicanetConfig(location))
            self.assertEqual(result.picanet.location, location.resolve())

    def test_rejects_missing_unknown_and_invalid_fields(self) -> None:
        cases = [
            ('base_directory = "/workspace"\n', KeyError),
            ('[picanet]\nlocation = "data.csv"\n', KeyError),
            ('base_directory = "/workspace"\n[picanet]\n', TypeError),
            ('base_directory = 12\n[picanet]\nlocation = "data.csv"\n', TypeError),
            ('base_directory = "/workspace"\npicanet = "data.csv"\n', TypeError),
            ('base_directory = "/workspace"\n[picanet]\nlocation = 12\n', TypeError),
            ('base_directory = "/workspace"\n[picanet]\nlocation = "data.csv"\nextra = true\n', TypeError),
        ]
        for content, error in cases:
            with self.subTest(content=content), self.assertRaises(error):
                self.load(content)

    def test_rejects_invalid_toml(self) -> None:
        with self.assertRaises(tomllib.TOMLDecodeError):
            self.load("base_directory = [")

    def test_missing_file_raises(self) -> None:
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(FileNotFoundError):
            Config.from_toml(str(Path(directory) / "missing.toml"))


if __name__ == "__main__":
    unittest.main()
