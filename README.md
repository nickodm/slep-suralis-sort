# suralis-sort

Herramienta de línea de comandos para leer, ordenar y resumir las facturas de
agua de Suralis en PDF. Extrae los datos de cada factura, los guarda en una
base de datos SQLite y permite consultarlos por unidad y período, o exportarlos
a Excel.

## Características

- Lee facturas en PDF (todas las páginas de cada archivo) y extrae N° de
  factura, N° de cliente, N° de medidor, lecturas anterior y actual, consumo y
  total a pagar.
- Agrega facturas desde un PDF o desde una carpeta completa, detectando
  repetidas, fuera de rango y sin unidad asociada.
- Lista y resume las facturas por unidad y por período, con exportación a
  Excel (`.xlsx`).
- Gestiona unidades, números de cliente y medidores.
- Carga las unidades y consulta los consumos desde Gestiona Energía.
- Exporta e importa la base de datos junto con las boletas guardadas (ZIP).
- Incluye una interfaz gráfica con las mismas funciones que la línea de comandos.

## Requisitos

- Python 3.14 o superior
- [uv](https://docs.astral.sh/uv/) (recomendado)

## Instalación

```sh
git clone <url-del-repositorio>
cd suralis-sort
uv sync
```

Para instalarlo como herramienta global:

```sh
uv tool install .
```

Con [pipx](https://pipx.pypa.io/):

```sh
pipx install .
```

Para actualizar tras bajar cambios nuevos: `pipx install --force .`. Para
desinstalar: `pipx uninstall suralis-sort`.

También puede ejecutarse sin instalar con `uv run suralis-sort ...`.

## Uso

```sh
suralis-sort --help
suralis-sort --version
```

### Interfaz gráfica

```sh
suralis-sort-gui
```

Tiene pestañas para facturas, resumen, resumen por período, unidades, clientes
y medidores, Gestiona Energía y configuración. Las opciones **Exportar…** e **Importar…** del
respaldo están en el menú **Archivo**, y los resúmenes pueden exportarse a
Excel desde sus pestañas.

Para abrirla desde el menú de inicio, usa **Archivo → Crear acceso directo** o:

```sh
suralis-sort shortcut
```

### Facturas (`receipt`)

| Comando | Descripción |
| --- | --- |
| `receipt read ARCHIVO.pdf [--raw-dict]` | Lee una factura e imprime sus datos. |
| `receipt add -p ARCHIVO.pdf` | Agrega las facturas de un PDF a la base de datos. |
| `receipt add -d CARPETA` | Agrega las facturas de todos los PDF de una carpeta. |
| `receipt list [-u UNIDAD]` | Lista las facturas registradas, opcionalmente de una unidad (ID o nombre). |
| `receipt summary [-o ARCHIVO.xlsx]` | Resume cantidad de facturas y consumo total por unidad. |
| `receipt period [-u UNIDAD] [-o ARCHIVO.xlsx]` | Agrega las facturas por unidad y período (misma lectura anterior y actual, sin importar el N° de cliente). |
| `receipt drop` | Elimina **todas** las facturas de la base de datos. |

### Unidades, clientes y medidores

```sh
suralis-sort unit list                           # muestra todas las unidades
suralis-sort client add -n 1240736 -u UNIDAD   # asocia un N° de cliente a una unidad
suralis-sort meter add -n 123456 -c 1240736           # asocia un medidor a un N° de cliente
suralis-sort client list                         # muestra los clientes
suralis-sort client update -n 1240736 -N 1240737 -u UNIDAD   # cambia número y/o unidad
suralis-sort client delete -n 1240736            # solo si no tiene medidores
suralis-sort meter list                          # muestra los medidores
suralis-sort meter update -n 123456 -c 1240736 -N 123457 -C 1240737
suralis-sort meter delete -n 123456 -c 1240736   # solo si no tiene facturas
suralis-sort client template -o plantilla.xlsx   # plantilla vacía para rellenar
suralis-sort client export -o clientes.xlsx      # clientes y medidores registrados
suralis-sort client import clientes.xlsx         # agrega lo que falta, sin borrar ni modificar
```

Los comandos más usados tienen alias de una letra (ver `--help`), por ejemplo
`suralis-sort r l` equivale a `suralis-sort receipt list`.

### Gestiona Energía (`remote`)

Conexión con la plataforma
[Gestiona Energía](https://gestionaenergia.minenergia.cl). En la interfaz
gráfica está en la pestaña "Gestiona Energía".

| Comando | Descripción |
| --- | --- |
| `remote unit list` | Lista las unidades registradas en la plataforma. |
| `remote unit pull` | Carga esas unidades en la base de datos, y actualiza las que ya existan. |
| `remote login CORREO` | Inicia sesión (pide la contraseña). |
| `remote status` | Muestra el estado de la sesión. |
| `remote logout` | Cierra la sesión. |
| `remote consumptions list -u ID [-y AÑO]` | Lista los consumos de agua de una unidad (por defecto, del año en curso). |

Las unidades se pueden listar y cargar sin iniciar sesión; los consumos
requieren una sesión activa. El acceso se guarda en el llavero del sistema.

En una instalación nueva no hay unidades: cárgalas antes de registrar clientes.

```sh
suralis-sort remote unit pull
```

### Respaldo (`export` / `import`)

```sh
suralis-sort export -o respaldo.zip     # base de datos + boletas guardadas
suralis-sort import respaldo.zip [-y]   # reemplaza la base de datos (-y omite la confirmación)
```

### Configuración (`config`)

| Comando | Descripción |
| --- | --- |
| `config write-defaults` | Escribe el archivo de ajustes con los valores predeterminados. |
| `config get-path` | Muestra la ruta del archivo de configuración. |
| `config drop` | Elimina el archivo de configuración. |

El archivo `config.toml` admite:

```toml
[receipts]
# Carpeta en donde se guardan las boletas ordenadas.
saves_dir = "..."
# Período de registro (formato dd-mm-yyyy). Las facturas fuera de rango se omiten.
initial_date = "01-01-2025"
final_date = "31-12-2025"

[database]
# Ruta en donde se guarda la base de datos.
path = "..."
```

## Ejemplo de flujo de trabajo

```sh
suralis-sort config write-defaults
suralis-sort receipt add -d ./facturas
suralis-sort receipt summary -o resumen.xlsx
suralis-sort receipt period -u UNIDAD -o periodos.xlsx
suralis-sort export -o respaldo.zip
```

## Desarrollo

Las pruebas usan [pytest](https://docs.pytest.org/), que está en el grupo de
dependencias `dev` y no se instala junto al programa.

```sh
uv run pytest
```

## Estructura del proyecto

```
src/suralis_sort/
├── cli.py        # Interfaz de línea de comandos
├── core/         # Configuración, base de datos, lector de PDF y modelos
└── data/         # Esquema (ddl.sql) y datos iniciales (dml.sql)
scripts/          # Utilidades, p. ej. load-catastro.py genera dml.sql desde Catastro.xlsx
examples/         # Facturas de ejemplo
```

## Changelog

Ver [CHANGELOG.md](CHANGELOG.md).
