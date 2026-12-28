# Changelog

Todos los cambios notables de este proyecto se documentan en este archivo.

El formato está basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/)
y el proyecto sigue [Versionado Semántico](https://semver.org/lang/es/).

## [Sin publicar]

## [0.6.0] - 2026-12-28

### Agregado

- Comando `shortcut` y opción **Archivo → Crear acceso directo** para agregar la
  interfaz gráfica al menú de inicio (Windows y Linux).
- `receipt add -m/--add-meters`: agrega automáticamente los medidores no
  registrados y los asocia al cliente de la boleta.
- Detección de boletas ya subidas a la plataforma (misma unidad, cantidad y mes
  de lectura final), con el comando `remote consumptions check` (y `--pending`
  para ver solo las pendientes). La interfaz gráfica muestra el estado con
  colores y un filtro.
- `remote consumptions push` y botón "Subir pendientes" en la interfaz gráfica
  para subir a la plataforma los consumos pendientes. Los consumos se agrupan
  por unidad y período, se omiten los duplicados y los años protegidos (2025)
  siempre piden confirmación, incluso con `--yes`.

## [v0.5.0] - 2026-12-27

**La base de datos de la versión 0.4 o anterior no es compatible** y no se
migra. Tampoco se pueden importar sus respaldos. Para empezar de nuevo,
renombra el archivo de la base de datos (el mensaje de error indica su ruta),
carga las unidades con `remote unit pull`, registra los números de cliente y de
medidor, y vuelve a agregar las boletas con `receipt add -d`.

### Agregado

- Comando `remote` para conectarse a Gestiona Energía: iniciar y cerrar sesión
  (`login`, `logout`, `status`), listar las unidades o cargarlas en la base de
  datos (`unit list`, `unit pull`) y consultar los consumos registrados
  (`consumptions list`).
- Pestaña "Gestiona Energía" en la interfaz gráfica, con las mismas funciones
  que el comando `remote`.
- Alias de una letra para los comandos más usados de la CLI, por ejemplo
  `r l` para `receipt list` (ver `--help`).
- Listar, modificar y eliminar clientes y medidores, en la CLI (`client` y
  `meter`) y en la interfaz gráfica.
- Plantilla, exportación e importación en Excel de los números de cliente y de
  medidor (`client template`, `client export` y `client import`).

### Cambiado

- El comando `client-number` ahora se llama `client` (alias `c`).
- La base de datos tiene un esquema nuevo, con comunas y proveedores.
- Ya no vienen precargadas las unidades ni los números de cliente.
- Al abrir una base de datos o importar un respaldo incompatible, se muestra un
  mensaje claro y no se modifica nada.

### Corregido

- Las boletas cuyo número de medidor empieza con ceros ahora coinciden con el
  medidor registrado.

## [0.4.1] - 2026-12-26

### Corregido

- "Escribir valores predeterminados" (y `config write-defaults`) escribía la
  configuración actual en vez de la predeterminada.

## [0.4.0] - 2026-12-24

¡Primera versión con interfaz gráfica!

### Agregado

- Interfaz gráfica (`suralis-sort-gui`) con pestañas de facturas, resumen,
  unidades, clientes y medidores, y configuración.
- Pestaña "Por período" en la interfaz gráfica, equivalente a
  `receipt period`, con filtro por unidad.
- Exportación a Excel (`.xlsx`) desde las pestañas "Resumen" y "Por período".
- Menú "Archivo" con las opciones "Exportar…" e "Importar…", equivalentes a
  los comandos `export` e `import`.
- Acceso directo a la plataforma [gestiona energía](https://gestionaenergia.minenergia.cl) en el menú "Archivo".
- Menú "Ayuda" con las opciones "Reportar un error" y "Hacer una sugerencia",
  además de un botón para ir a GitHub y otro para ver la versión del programa.
- Se agregó la licencia de software libre [MIT](./LICENSE).

## [0.3.0] - 2026-12-24

### Agregado

- `receipt summary`: resumen de las facturas registradas por unidad, con
  cantidad de facturas y consumo total.
- `receipt summary -o/--output`: exporta el resumen a un archivo Excel (`.xlsx`).
- `receipt period`: agregado de las facturas por unidad y período. Suma las
  facturas de una unidad que comparten lectura anterior y lectura actual,
  sin importar el N° de cliente. Admite `-u/--unit` para filtrar por unidad
  y `-o/--output` para exportar a Excel.
- `export`: exporta la base de datos y las boletas guardadas a un archivo ZIP.
- `import`: importa un ZIP creado con `export`, reemplazando la base de datos
  y restaurando las boletas guardadas.
- Dependencia `openpyxl` para escribir archivos Excel.

## [0.2.0] - 2026-12-23

### Agregado

- Comando `client-number add` para asociar números de cliente a una unidad.
- Comando `meter add` para asociar medidores a un número de cliente.

## [0.1.1] - 2026-12-23

### Corregido

- Mejor mensaje de error cuando no se encuentra una unidad.

## [0.1.0] - 2026-12-23

Primera versión publicada.

### Agregado

- Lector de facturas de Suralis en PDF, con extracción de N° de factura,
  N° de cliente, N° de medidor, lecturas, consumo y total a pagar.
- Comando `receipt read` para leer una factura e imprimir sus datos
  (`--raw-dict` para verlos como diccionario de Python).
- Comando `receipt add` para agregar facturas a la base de datos desde un PDF
  (`-p/--pdf`) o desde una carpeta (`-d/--directory`), con contadores de
  agregadas, repetidas, fuera de rango y sin unidad.
- Lectura de todas las páginas de un PDF por defecto.
- Comando `receipt list` para listar las facturas registradas, con filtro
  por unidad (`-u/--unit`).
- Comando `receipt drop` para eliminar todas las facturas (con confirmación).
- Comando `unit list` para mostrar las unidades.
- Base de datos SQLite con unidades, números de cliente, medidores y facturas.
- Script para generar los datos de unidades a partir del catastro.
- Guardado de cada factura en PDF, ordenado por unidad y cliente.
- Archivo de configuración y comando `config` (`write-defaults`, `get-path`,
  `drop`), con rango de fechas de registro (`initial_date` y `final_date`).
- Verificación de fechas: se rechazan las facturas fuera del rango configurado.

### Corregido

- Búsqueda de la unidad y N° de factura al agregar facturas.
- Las facturas repetidas no mostraban el error.

### Cambiado

- Reorganización de módulos y de los comandos.
- Se eliminaron el comando `sort` y el comando `gui`.
