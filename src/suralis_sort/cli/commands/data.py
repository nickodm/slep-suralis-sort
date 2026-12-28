"""`export` and `import` commands."""

import zipfile
from argparse import ArgumentParser, Namespace
from pathlib import Path

from rich.prompt import Prompt

from suralis_sort.cli.console import eprint, print
from suralis_sort.cli.parser import command
from suralis_sort.core.config import get_config
from suralis_sort.core.db import check_backup


def _configure_export(parser: ArgumentParser) -> None:
    parser.add_argument(
        "-o",
        "--output",
        help="Ruta del archivo ZIP de salida, o carpeta donde crearlo "
        "(por defecto, la carpeta actual)",
        type=Path,
        metavar="PATH",
    )


def cmd_export(output: Path | None = None) -> int:
    if output is None:
        output = Path.cwd()

    if output.is_dir():
        output = output / "suralis-sort-export.zip"
    elif output.suffix.lower() != ".zip":
        output = output.with_name(output.name + ".zip")

    conf = get_config()

    if not conf.db_path.exists() and not conf.saves_dir.exists():
        eprint("No hay nada que exportar: no existe la base de datos ni boletas.")
        return 1

    pdf_count = 0

    try:
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
            if conf.db_path.exists():
                zf.write(conf.db_path, "database.sqlite3")

            if conf.saves_dir.exists():
                for file in sorted(conf.saves_dir.rglob("*")):
                    if file.is_file():
                        zf.write(file, Path("saves") / file.relative_to(conf.saves_dir))
                        pdf_count += 1
    except OSError as e:
        eprint(f"No se pudo escribir el archivo: {e}")
        return 1

    print(f"Exportados la base de datos y {pdf_count} archivos de boletas a {output}")
    return 0


@command(
    "export",
    _configure_export,
    aliases=("e",),
    help="Exporta la base de datos y las boletas",
    description="Exporta la base de datos y las boletas guardadas a un archivo ZIP.",
)
def main_export(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    return cmd_export(parsed_args.output)


def _configure_import(parser: ArgumentParser) -> None:
    parser.add_argument("source", help="Archivo ZIP creado con 'export'", type=Path)

    parser.add_argument(
        "-y",
        "--yes",
        help="No pide confirmación antes de reemplazar la base de datos",
        action="store_true",
    )


def cmd_import(source: Path, yes: bool = False) -> int:
    if not source.is_file():
        eprint("El archivo especificado no existe.")
        return 1

    conf = get_config()

    try:
        zf = zipfile.ZipFile(source)
    except zipfile.BadZipFile:
        eprint("El archivo no es un ZIP válido.")
        return 1

    with zf:
        names = zf.namelist()

        if "database.sqlite3" not in names:
            eprint("El ZIP no contiene una base de datos (database.sqlite3).")
            return 1

        check_backup(zf.read("database.sqlite3"))

        saves_root = conf.saves_dir.resolve()
        pdfs: list[tuple[zipfile.ZipInfo, Path]] = []

        for info in zf.infolist():
            if info.is_dir() or not info.filename.startswith("saves/"):
                continue

            dest = (conf.saves_dir / info.filename.removeprefix("saves/")).resolve()

            if not dest.is_relative_to(saves_root):
                eprint(f"Ruta insegura en el ZIP: {info.filename}")
                return 1

            pdfs.append((info, dest))

        if conf.db_path.exists() and not yes:
            confirm = (
                Prompt().ask(
                    "Esto REEMPLAZARÁ la base de datos actual. ¿Continuar?",
                    choices=["y", "n"],
                )
                == "y"
            )

            if not confirm:
                print("No se han aplicado cambios.")
                return 0

        conf.db_path.parent.mkdir(parents=True, exist_ok=True)
        conf.db_path.write_bytes(zf.read("database.sqlite3"))

        for info, dest in pdfs:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(info))

    print(f"Importados la base de datos y {len(pdfs)} archivos de boletas.")
    return 0


@command(
    "import",
    _configure_import,
    aliases=("i",),
    help="Importa la base de datos y las boletas desde un ZIP",
    description="Importa un ZIP creado con 'export'. REEMPLAZA la base de datos actual y agrega las boletas guardadas, sobrescribiendo las que tengan el mismo nombre.",
)
def main_import(argparser: ArgumentParser, parsed_args: Namespace) -> int:
    return cmd_import(parsed_args.source, parsed_args.yes)
