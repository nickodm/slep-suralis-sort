import datetime as dt
from dataclasses import dataclass
from pathlib import Path

import tomlkit as tkit

from suralis_sort.core import pdirs
from suralis_sort.core.errors import ConfigError

config_file_path = pdirs.user_config_path / "config.toml"


@dataclass
class Config:
    saves_dir: Path = pdirs.user_state_path / "saves"
    db_path: Path = pdirs.user_state_path / "database.sqlite3"
    initial_date: dt.datetime | None = None
    final_date: dt.datetime | None = None

    def as_toml(self) -> tkit.TOMLDocument:
        doc = tkit.TOMLDocument()

        table_receipts = tkit.table()

        table_receipts.add(
            tkit.comment("Carpeta en donde se guardan las boletas ordenadas.")
        )
        table_receipts.add("saves_dir", str(self.saves_dir))

        table_receipts.add(tkit.nl())
        table_receipts.add(tkit.comment("Fecha de inicio del período de registro."))

        if self.initial_date:
            initial_date = self.initial_date.strftime("%d-%m-%Y")
            table_receipts.add("initial_date", initial_date)
        else:
            table_receipts.add(tkit.comment('initial_date = "31-12-2020"'))

        table_receipts.add(tkit.nl())
        table_receipts.add(tkit.comment("Fecha de término del período de registro."))

        if self.final_date:
            final_date = self.final_date.strftime("%d-%m-%Y")
            table_receipts.add("final_date", final_date)
        else:
            table_receipts.add(tkit.comment('final_date = "31-12-2020"'))

        doc.add("receipts", table_receipts)

        table_db = tkit.table()

        table_db.add(tkit.comment("Ruta en donde se guarda la base de datos."))
        table_db.add("path", str(self.db_path))

        doc.add("database", table_db)

        return doc

    def read_toml(self, doc: tkit.TOMLDocument) -> None:
        table_receipts = doc.get("receipts", {})
        table_db = doc.get("database", {})

        self.saves_dir = Path(table_receipts.get("saves_dir", self.saves_dir))
        self.db_path = Path(table_db.get("path", self.db_path))

        def read_date(val: str) -> dt.datetime:
            try:
                return dt.datetime.strptime(val, "%d-%m-%Y")
            except ValueError:
                raise ConfigError(
                    "Hay una fecha mal escrita. Debe seguir el siguiente formato: dd-mm-yyyy."
                )

        raw_initial_date: str | None = table_receipts.get("initial_date", None)

        if raw_initial_date:
            self.initial_date = read_date(raw_initial_date)

        raw_final_date: str | None = table_receipts.get("final_date", None)

        if raw_final_date:
            self.final_date = read_date(raw_final_date)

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


def get_config(read: bool = True) -> Config:
    if not hasattr(get_config, "__conf"):
        get_config.__conf = None
    elif not read:
        return get_config.__conf

    conf = Config()

    if read and config_file_path.exists():
        conf.read()

    get_config.__conf = conf
    return conf
