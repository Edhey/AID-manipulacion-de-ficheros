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


def detectar_datasets_locales(directorio: str | Path = ".") -> list[Path]:
    """Busca ficheros CSV, JSON y XML en el directorio indicado."""
    base = Path(directorio).expanduser().resolve()
    if not base.is_dir():
        return []
    return [
        p
        for p in sorted(base.iterdir())
        if p.is_file() and p.suffix.lower() in FORMATOS_ADMITIDOS
    ]


def leer_csv(ruta: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Lee un fichero CSV usando csv.DictReader y devuelve (registros, metadatos)."""
    with ruta.open("r", encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if not lector.fieldnames:
            raise ExcepcionManipulador(
                "El fichero CSV está vacío o carece de cabecera."
            )
        registros = [dict(fila) for fila in lector]
    return registros, {}


def leer_json(ruta: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Lee un array de objetos JSON conservando la heterogeneidad de claves."""
    with ruta.open("r", encoding="utf-8") as archivo:
        datos = json.load(archivo)

    if isinstance(datos, dict):
        for valor in datos.values():
            if isinstance(valor, list):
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
      - Atributos del nodo registro -> '@atributo'
      - Texto de elementos hijos    -> 'etiqueta'
      - Atributos de hijos          -> 'etiqueta@atributo'
    """
    arbol = ET.parse(ruta)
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

    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=campos, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(registros)


def guardar_json(ruta: Path, registros: list[dict[str, Any]]) -> None:
    """Exporta los registros en memoria a formato JSON legible."""
    with ruta.open("w", encoding="utf-8") as archivo:
        json.dump(registros, archivo, indent=2, ensure_ascii=False)


def guardar_xml(
    ruta: Path,
    registros: list[dict[str, Any]],
    etiqueta_raiz: str = "dataset",
    etiqueta_item: str = "record",
) -> None:
    """Reconstruye el árbol XML a partir de la convención '@atributo' y 'hijo@atributo'."""
    raiz = ET.Element(etiqueta_raiz)

    for fila in registros:
        nodo = ET.SubElement(raiz, etiqueta_item)
        hijos: dict[str, ET.Element] = {}

        for campo, valor in fila.items():
            texto = "" if valor is None else str(valor)

            if campo.startswith("@"):
                nombre_attr = campo[1:]
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", nombre_attr):
                    nodo.set(nombre_attr, texto)
                else:
                    generico = ET.SubElement(nodo, "field", {"name": campo})
                    generico.text = texto

            elif "@" in campo:
                nombre_hijo, atributo = campo.split("@", 1)
                if re.fullmatch(
                    r"[A-Za-z_][A-Za-z0-9_.-]*", nombre_hijo
                ) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", atributo):
                    hijo = hijos.get(nombre_hijo)
                    if hijo is None:
                        hijo = ET.SubElement(nodo, nombre_hijo)
                        hijos[nombre_hijo] = hijo
                    hijo.set(atributo, texto)
                else:
                    generico = ET.SubElement(nodo, "field", {"name": campo})
                    generico.text = texto

            else:
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", campo):
                    hijo = hijos.get(campo)
                    if hijo is None:
                        hijo = ET.SubElement(nodo, campo)
                        hijos[campo] = hijo
                    hijo.text = texto
                else:
                    generico = ET.SubElement(nodo, "field", {"name": campo})
                    generico.text = texto

    ET.indent(raiz, space="    ")
    ET.ElementTree(raiz).write(ruta, encoding="utf-8", xml_declaration=True)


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
