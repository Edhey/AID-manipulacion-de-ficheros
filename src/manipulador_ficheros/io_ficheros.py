"""
Módulo: io_ficheros.py
Descripción: Capa de entrada/salida (lectura y exportación) para ficheros CSV, JSON y XML.
Práctica 1 - Adquisición e Integración de Datos (ULL).
"""

import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from manipulador_ficheros.excepciones import ExcepcionManipulador

FORMATOS_ADMITIDOS: dict[str, str] = {
    ".csv": "csv",
    ".json": "json",
    ".xml": "xml",
}

_DATASETS_PRIORITARIOS: tuple[str, ...] = ("iris.csv", "country.json", "movies.xml")
_XML_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")


def resolver_dataset(nombre_o_ruta: str | Path) -> Path:
    """Resuelve la ruta de un dataset buscando en la ruta directa, ./data y la raíz del proyecto."""
    candidato = Path(nombre_o_ruta).expanduser()
    if candidato.is_file():
        return candidato.resolve()

    if not candidato.is_absolute():
        raiz_proyecto = Path(__file__).resolve().parents[2]
        for base in (
            Path.cwd(),
            Path.cwd() / "data",
            raiz_proyecto,
            raiz_proyecto / "data",
        ):
            posible = (base / candidato).resolve()
            if posible.is_file():
                return posible

    return candidato.resolve()


def detectar_datasets_locales(directorio: str | Path = ".") -> list[Path]:
    """Busca ficheros CSV, JSON y XML en el directorio indicado y en su subcarpeta data/."""
    base = Path(directorio).expanduser().resolve()
    carpetas = [base, base / "data"]
    encontrados: dict[Path, Path] = {}

    for carpeta in carpetas:
        if not carpeta.is_dir():
            continue
        for p in sorted(carpeta.iterdir()):
            if p.is_file() and p.suffix.lower() in FORMATOS_ADMITIDOS:
                resuelto = p.resolve()
                encontrados.setdefault(resuelto, resuelto)

    def clave_orden(ruta: Path) -> tuple[int, int, str]:
        nombre = ruta.name.lower()
        prioridad = (
            _DATASETS_PRIORITARIOS.index(nombre)
            if nombre in _DATASETS_PRIORITARIOS
            else len(_DATASETS_PRIORITARIOS)
        )
        es_salida = 1 if "_salida" in ruta.stem.lower() else 0
        return (prioridad, es_salida, nombre)

    return sorted(encontrados.values(), key=clave_orden)


def leer_csv(ruta: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Lee un fichero CSV usando csv.DictReader y devuelve (registros, metadatos)."""
    try:
        with ruta.open("r", encoding="utf-8-sig", newline="") as archivo:
            lector = csv.DictReader(archivo, restkey="_extra")
            if not lector.fieldnames:
                raise ExcepcionManipulador(
                    "El fichero CSV está vacío o carece de cabecera."
                )
            registros: list[dict[str, Any]] = []
            for fila in lector:
                limpia: dict[str, Any] = {}
                for k, v in fila.items():
                    if k is None:
                        continue
                    limpia[str(k)] = ", ".join(v) if isinstance(v, list) else v
                registros.append(limpia)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise ExcepcionManipulador(
            f"Error al leer el fichero CSV '{ruta.name}': {exc}"
        ) from exc
    return registros, {}


def leer_json(ruta: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Lee un array de objetos JSON conservando la heterogeneidad de claves."""
    try:
        with ruta.open("r", encoding="utf-8") as archivo:
            datos = json.load(archivo)
    except json.JSONDecodeError as exc:
        raise ExcepcionManipulador(
            f"JSON mal formado en '{ruta.name}' (línea {exc.lineno}, columna {exc.colno}): {exc.msg}"
        ) from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise ExcepcionManipulador(
            f"Error al leer el fichero JSON '{ruta.name}': {exc}"
        ) from exc

    if isinstance(datos, dict):
        for valor in datos.values():
            if isinstance(valor, list) and all(isinstance(item, dict) for item in valor):
                datos = valor
                break
        else:
            datos = [datos]

    if not isinstance(datos, list) or not all(isinstance(item, dict) for item in datos):
        raise ExcepcionManipulador(
            "El fichero JSON debe contener una lista de objetos (diccionarios)."
        )

    registros = [dict(fila) for fila in datos]
    return registros, {}


def leer_xml(ruta: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """
    Lee un documento XML y aplana cada registro en un diccionario:
      - Atributos del nodo registro       -> '@atributo'
      - Texto de elementos hijos          -> 'etiqueta'
      - Atributos de hijos                -> 'etiqueta@atributo'
      - Elementos genéricos <field name>  -> 'name'
    """
    try:
        arbol = ET.parse(ruta)
    except ET.ParseError as exc:
        raise ExcepcionManipulador(
            f"XML mal formado en '{ruta.name}': {exc}"
        ) from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise ExcepcionManipulador(
            f"Error al leer el fichero XML '{ruta.name}': {exc}"
        ) from exc

    raiz = arbol.getroot()
    nodos_registro = list(raiz)
    etiqueta_item = nodos_registro[0].tag if nodos_registro else "record"

    registros: list[dict[str, Any]] = []
    for nodo in nodos_registro:
        fila: dict[str, Any] = {}
        for clave, valor in nodo.attrib.items():
            fila[f"@{clave}"] = valor

        for hijo in nodo:
            texto = (
                " ".join(hijo.text.split()) if hijo.text and hijo.text.strip() else ""
            )
            if hijo.tag == "field" and list(hijo.attrib.keys()) == ["name"]:
                fila[hijo.attrib["name"]] = texto
            else:
                fila[hijo.tag] = texto
                for clave, valor in hijo.attrib.items():
                    fila[f"{hijo.tag}@{clave}"] = valor

        registros.append(fila)

    metadatos = {"etiqueta_raiz": raiz.tag, "etiqueta_item": etiqueta_item}
    return registros, metadatos


def cargar(
    ruta_archivo: str | Path,
) -> tuple[Path, str, list[dict[str, Any]], dict[str, str]]:
    """Punto de entrada unificado para cargar ficheros CSV, JSON o XML en memoria."""
    ruta = Path(ruta_archivo).expanduser().resolve()
    if not ruta.is_file():
        raise ExcepcionManipulador(f"No se encuentra el archivo: {ruta}")

    formato = FORMATOS_ADMITIDOS.get(ruta.suffix.lower())
    if formato is None:
        raise ExcepcionManipulador(
            f"Formato '{ruta.suffix}' no admitido. Formatos válidos: {', '.join(FORMATOS_ADMITIDOS)}"
        )

    lectores = {
        "csv": leer_csv,
        "json": leer_json,
        "xml": leer_xml,
    }
    registros, metadatos = lectores[formato](ruta)
    return ruta, formato, registros, metadatos


def guardar_csv(ruta: Path, registros: list[dict[str, Any]]) -> None:
    """Exporta los registros en memoria a formato CSV con cabecera dinámica."""
    campos = list(dict.fromkeys(campo for fila in registros for campo in fila))
    if not campos:
        raise ExcepcionManipulador("No hay campos para generar el archivo CSV.")

    try:
        with ruta.open("w", encoding="utf-8", newline="") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=campos, extrasaction="ignore")
            escritor.writeheader()
            escritor.writerows(registros)
    except (OSError, csv.Error) as exc:
        raise ExcepcionManipulador(
            f"Error al escribir el fichero CSV '{ruta}': {exc}"
        ) from exc


def guardar_json(ruta: Path, registros: list[dict[str, Any]]) -> None:
    """Exporta los registros en memoria a formato JSON legible."""
    try:
        with ruta.open("w", encoding="utf-8") as archivo:
            json.dump(registros, archivo, indent=2, ensure_ascii=False)
    except (OSError, TypeError) as exc:
        raise ExcepcionManipulador(
            f"Error al escribir el fichero JSON '{ruta}': {exc}"
        ) from exc


def guardar_xml(
    ruta: Path,
    registros: list[dict[str, Any]],
    etiqueta_raiz: str = "dataset",
    etiqueta_item: str = "record",
) -> None:
    """Reconstruye el árbol XML a partir de la convención '@atributo' y 'hijo@atributo'."""
    tag_raiz = etiqueta_raiz if _XML_NAME_RE.fullmatch(etiqueta_raiz) else "dataset"
    tag_item = etiqueta_item if _XML_NAME_RE.fullmatch(etiqueta_item) else "record"
    raiz = ET.Element(tag_raiz)

    for fila in registros:
        nodo = ET.SubElement(raiz, tag_item)
        hijos: dict[str, ET.Element] = {}

        for campo, valor in fila.items():
            texto = "" if valor is None else str(valor)

            if campo.startswith("@"):
                nombre_attr = campo[1:]
                if _XML_NAME_RE.fullmatch(nombre_attr):
                    nodo.set(nombre_attr, texto)
                else:
                    generico = ET.SubElement(nodo, "field", {"name": campo})
                    generico.text = texto

            elif "@" in campo:
                nombre_hijo, atributo = campo.split("@", 1)
                if _XML_NAME_RE.fullmatch(nombre_hijo) and _XML_NAME_RE.fullmatch(
                    atributo
                ):
                    hijo = hijos.get(nombre_hijo)
                    if hijo is None:
                        hijo = ET.SubElement(nodo, nombre_hijo)
                        hijos[nombre_hijo] = hijo
                    hijo.set(atributo, texto)
                else:
                    generico = ET.SubElement(nodo, "field", {"name": campo})
                    generico.text = texto

            else:
                if _XML_NAME_RE.fullmatch(campo) and campo != "field":
                    hijo = hijos.get(campo)
                    if hijo is None:
                        hijo = ET.SubElement(nodo, campo)
                        hijos[campo] = hijo
                    hijo.text = texto
                else:
                    generico = ET.SubElement(nodo, "field", {"name": campo})
                    generico.text = texto

    try:
        ET.indent(raiz, space="    ")
        ET.ElementTree(raiz).write(ruta, encoding="utf-8", xml_declaration=True)
    except OSError as exc:
        raise ExcepcionManipulador(
            f"Error al escribir el fichero XML '{ruta}': {exc}"
        ) from exc


def guardar(
    ruta_salida: str | Path,
    registros: list[dict[str, Any]],
    formato_origen: str = "csv",
    metadatos: dict[str, str] | None = None,
) -> Path:
    """[Apartado f] Selecciona el exportador adecuado según la extensión de salida."""
    destino = Path(ruta_salida).expanduser().resolve()
    extension = destino.suffix.lower()

    if extension == ".csv":
        guardar_csv(destino, registros)
    elif extension == ".json":
        guardar_json(destino, registros)
    elif extension == ".xml":
        if formato_origen == "xml" and metadatos:
            etiqueta_raiz = metadatos.get("etiqueta_raiz", "dataset")
            etiqueta_item = metadatos.get("etiqueta_item", "record")
        else:
            etiqueta_raiz = "dataset"
            etiqueta_item = "record"
        guardar_xml(
            destino, registros, etiqueta_raiz=etiqueta_raiz, etiqueta_item=etiqueta_item
        )
    else:
        raise ExcepcionManipulador(
            f"Formato de destino '{extension}' no admitido. Use .csv, .json o .xml."
        )

    return destino
