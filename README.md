# Manipulador de Ficheros (`CSV`, `JSON` y `XML`)

Aplicación en Python para abrir, explorar, filtrar, modificar y exportar ficheros locales en formato **CSV**, **JSON** y **XML** sobre una representación común en memoria.

Desarrollada para la **Práctica 1** de la asignatura *Adquisición e Integración de Datos* (Máster Universitario en Ciberseguridad e Inteligencia de Datos, Universidad de La Laguna).

---

## Funcionalidades (Apartados a–f)

- **a) Información del fichero:** Muestra la ruta absoluta, el formato detectado, el número total de registros en memoria y la lista de campos disponibles.
- **b) Visualización:** Presenta todos los registros cargados en tabla paginada (CLI) o tabla interactiva ordenable por columnas (GUI), mostrando `NULL` para claves ausentes o valores nulos.
- **c) Selección y filtrado:** Soporta comparaciones textuales, numéricas y de valores nulos (`None`/`null`) mediante los operadores `==`, `!=`, `>`, `>=`, `<`, `<=` y `contains`.
- **d) Manipulación de registros:** Inserción de nuevos registros, actualización masiva por filtro y eliminación previa confirmación.
- **e) Definición de esquema:** Incorporación de nuevos campos con valor por defecto (sin sobrescribir existentes) y supresión segura de columnas.
- **f) Persistencia y conversión:** Exportación a `.csv`, `.json` o `.xml` (proponiendo por defecto el formato de origen), reconstruyendo atributos y etiquetas XML (`@atributo`, `hijo@atributo` y `<field name="...">`).

---

## Estructura del proyecto

```text
practica_1/
├── data/                           # Datasets de referencia (iris.csv, country.json, movies.xml) y salidas
├── docs/                           # Enunciados, memoria en LaTeX (03_GUI.tex) y capturas (Figures/)
├── src/
│   └── manipulador_ficheros/       # Paquete principal (biblioteca estándar de Python)
│       ├── __init__.py
│       ├── excepciones.py          # Excepción propia de dominio (ExcepcionManipulador)
│       ├── io_ficheros.py          # Lectura, exportación y localización automática en data/
│       ├── operaciones.py          # Núcleo agnóstico de consulta, DML y DDL en memoria
│       ├── interfaz_cli.py         # Interfaz interactiva de terminal con paginación
│       ├── interfaz_gui.py         # Interfaz gráfica de escritorio en Tkinter / ttk
│       ├── pruebas.py              # Batería de pruebas funcionales (assert) en directorio temporal
│       └── main.py                 # Punto de entrada único (selector CLI / GUI / pruebas)
├── manipulacion-ficheros.py        # Prototipo monolítico inicial en Python puro
├── manipulacion-ficheros-pandas.py # Versión simplificada con pandas
├── pyproject.toml                  # Configuración del paquete, scripts y dependencias (uv)
├── uv.lock                         # Archivo de bloqueo reproducible
└── README.md
```

---

## Requisitos e instalación

Requiere **Python >= 3.10.13** y [uv](https://docs.astral.sh/uv/) para la gestión del entorno:

```bash
# Sincronizar entorno virtual y dependencias
uv sync
```

> **Nota:** El paquete `manipulador_ficheros` (CLI, GUI y pruebas) funciona íntegramente con la biblioteca estándar de Python. La dependencia `pandas` declarada en `pyproject.toml` da soporte al script `manipulacion-ficheros-pandas.py`.

---

## Uso

### Paquete modular (`manipulador_ficheros`)

```bash
# Selector interactivo de modo (CLI / GUI / Pruebas)
uv run manipulador_ficheros

# Arranque directo en modo terminal (CLI)
uv run manipulador_ficheros --cli

# Arranque directo en interfaz gráfica (GUI)
uv run manipulador_ficheros --gui

# Ejecutar matriz de pruebas automatizadas
uv run manipulador_ficheros --test
```

Si se inicia en modo gráfico sin entorno X11/Wayland disponible, la aplicación cambia automáticamente al menú de terminal.

### Atajos y controles en la interfaz gráfica (GUI)

- **`Ctrl+O` / `Ctrl+S`:** Abrir fichero / Guardar o exportar.
- **`Ctrl+N` / `Ctrl+F`:** Insertar nuevo registro / Ir al campo de búsqueda del filtro.
- **Clic en cabecera:** Ordena la tabla de forma ascendente o descendente (criterio numérico o alfabético).
- **Doble clic en una fila:** Abre el diálogo de detalle y edición directa (con soporte multilínea).
- **Clic derecho sobre filas:** Menú contextual para editar o eliminar los registros seleccionados.
- **Protección de cambios:** Avisa antes de cerrar la ventana o cargar otro fichero si hay modificaciones sin guardar.

### Scripts independientes

```bash
# Prototipo inicial en Python puro
uv run python manipulacion-ficheros.py

# Prototipo simplificado con pandas
uv run python manipulacion-ficheros-pandas.py
```

---

## Verificación y calidad de código

```bash
# Pruebas funcionales sobre iris.csv, country.json, movies.xml y errores de sintaxis
uv run manipulador_ficheros --test

# Revisión estática de estilo e importaciones con Ruff
uv run ruff check src/
```
