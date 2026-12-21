"""Genera el DML (data/dml.sql) a partir de Catastro.xlsx, según data/ddl.sql."""

from pathlib import Path

import pandas as pd

root: Path = Path(__file__).resolve().parent.parent
catastro_path: Path = root / "Catastro.xlsx"
dml_path: Path = root / "src" / "suralis_sort" / "data" / "dml.sql"


def quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def insert(table: str, columns: list[str], rows: pd.DataFrame) -> list[str]:
    statements = []
    for row in rows.itertuples(index=False):
        values = ", ".join(
            str(value) if isinstance(value, int) else quote(value) for value in row
        )
        statements.append(
            f"INSERT OR IGNORE INTO {table}({', '.join(columns)}) VALUES ({values});"
        )
    return statements


df = pd.read_excel(catastro_path)
df = df[df["Proveedor"] == "SURALIS"]
df = df.rename(
    columns={
        "Id Unidad": "unit_id",
        "Nombre Unidad": "name",
        "Edificio": "address",
        "N° cliente agua": "client_number",
    }
)

required = ["unit_id", "name", "address", "client_number"]
incomplete = df[df[required].isna().any(axis=1)]
if not incomplete.empty:
    raise SystemExit(f"Filas con datos faltantes:\n{incomplete[required]}")

df["name"] = df["name"].str.strip()
df["address"] = df["address"].str.strip()
df["client_number"] = df["client_number"].astype(str).str.strip()

units = df[["unit_id", "name", "address"]].drop_duplicates()
client_numbers = df[["client_number", "unit_id"]].drop_duplicates()

# INSERT OR IGNORE descartaría estos conflictos en silencio.
for frame, key in ((units, "unit_id"), (client_numbers, "client_number")):
    conflicts = frame[frame[key].duplicated(keep=False)]
    if not conflicts.empty:
        raise SystemExit(f"Valores de {key} con datos distintos:\n{conflicts}")

statements = [
    *insert("units", ["id", "name", "address"], units),
    "",
    *insert("client_numbers", ["id", "unit_id"], client_numbers),
]

dml_path.write_text("\n".join(statements) + "\n", encoding="utf-8")

print(f"{len(units)} unidades y {len(client_numbers)} números de cliente en {dml_path}")
