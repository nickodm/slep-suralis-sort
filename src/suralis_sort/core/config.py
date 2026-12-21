from dataclasses import dataclass
from pathlib import Path

import tomlkit as tkit
from typing_extensions import Self

from suralis_sort.core import pdirs

config_file_path = pdirs.user_config_path / "config.toml"


@dataclass
class Config:
    _instance: Self | None = None

    saves_dir: Path = pdirs.user_state_path / "saves"

    def __new__(cls) -> Self:
        if cls._instance:
            return cls._instance
        else:
            return super().__new__(cls)

    def as_toml(self) -> tkit.TOMLDocument:
        doc = tkit.TOMLDocument()

        table_receipts = tkit.table()

        table_receipts.add(
            tkit.comment("Carpeta en donde se guardan las boletas ordenadas.")
        )
        table_receipts.add("saves_dir", str(self.saves_dir))

        doc.add("receipts", table_receipts)

        return doc

    def read_toml(self, doc: tkit.TOMLDocument) -> None:
        table_receipts = doc.get("receipts", {})

        self.saves_dir = Path(table_receipts.get("saves_dir", self.saves_dir))

    def write(self, output: Path | None = None) -> Path:
        if output is None:
            output = config_file_path

        with open(output, "w") as fp:
            tkit.dump(self.as_toml(), fp)

        return output

    def read(self) -> None:
        if not config_file_path.exists():
            return

        with open(config_file_path, "r") as fp:
            doc = tkit.load(fp)

        self.read_toml(doc)


def get_config() -> Config:
    conf = Config()

    if config_file_path.exists():
        conf.read()
    else:
        conf.write()

    return conf
