"""
Módulo: operaciones.py
Descripción: Núcleo agnóstico de consulta, manipulación y modificación de esquema en memoria.
Práctica 1 - Adquisición e Integración de Datos (ULL).
"""

from pathlib import Path
from typing import Any

from manipulador_ficheros.excepciones import ExcepcionManipulador

OPERADORES_VALIDOS: tuple[str, ...] = ("==", "!=", ">", ">=", "<", "<=", "contains")


def obtener_campos(registros: list[dict[str, Any]]) -> list[str]:
    """Devuelve la lista ordenada sin duplicados de todas las claves presentes."""
    return list(dict.fromkeys(campo for fila in registros for campo in fila))


def info_fichero(
    ruta: Path, formato: str, registros: list[dict[str, Any]]
) -> dict[str, Any]:
    """[Apartado a] Construye un resumen con los metadatos del fichero cargado."""
    return {
        "nombre": ruta.name,
        "ruta": str(ruta),
        "formato": formato.upper(),
        "total_registros": len(registros),
        "campos": obtener_campos(registros),
    }


def evaluar_condicion(valor_registro: Any, operador: str, valor_objetivo: Any) -> bool:
    """Evalúa comparaciones textuales, numéricas o de ausencia (None/null)."""
    if valor_registro is None:
        es_nulo = valor_objetivo is None or str(valor_objetivo).strip().lower() in {
            "none",
            "null",
        }
        if operador == "==":
            return es_nulo
        if operador == "!=":
            return not es_nulo
        return False

    if operador == "contains":
        return str(valor_objetivo).lower() in str(valor_registro).lower()

    if operador in {">", ">=", "<", "<="}:
        try:
            num_reg = float(valor_registro)
            num_obj = float(valor_objetivo)
        except (ValueError, TypeError) as exc:
            raise ExcepcionManipulador(
                f"El operador '{operador}' requiere valores numéricos "
                f"(recibido: '{valor_registro}' y '{valor_objetivo}')."
            ) from exc
        if operador == ">":
            return num_reg > num_obj
        if operador == ">=":
            return num_reg >= num_obj
        if operador == "<":
            return num_reg < num_obj
        if operador == "<=":
            return num_reg <= num_obj

    if operador in {"==", "!="}:
        try:
            iguales = float(valor_registro) == float(valor_objetivo)
        except (ValueError, TypeError):
            iguales = str(valor_registro) == str(valor_objetivo)
        return iguales if operador == "==" else not iguales

    raise ExcepcionManipulador(
        f"Operador no soportado: '{operador}'. Use {', '.join(OPERADORES_VALIDOS)}."
    )


def filtrar(
    registros: list[dict[str, Any]],
    campo: str,
    valor: Any,
    operador: str = "==",
) -> list[dict[str, Any]]:
    """[Apartado c] Selecciona registros que cumplen una condición sobre 'campo'."""
    return [
        fila
        for fila in registros
        if evaluar_condicion(fila.get(campo), operador, valor)
    ]


def insertar(registros: list[dict[str, Any]], nuevo_registro: dict[str, Any]) -> None:
    """[Apartado d] Inserta una copia del nuevo registro al final de la colección."""
    registros.append(nuevo_registro.copy())


def eliminar(
    registros: list[dict[str, Any]],
    campo: str,
    valor: Any,
    operador: str = "==",
) -> int:
    """[Apartado d] Elimina en sitio (registros[:]) los registros que cumplen el filtro."""
    antes = len(registros)
    registros[:] = [
        fila
        for fila in registros
        if not evaluar_condicion(fila.get(campo), operador, valor)
    ]
    return antes - len(registros)


def actualizar(
    registros: list[dict[str, Any]],
    campo_filtro: str,
    valor_filtro: Any,
    campo_destino: str,
    nuevo_valor: Any,
    operador: str = "==",
) -> int:
    """[Apartado d] Actualiza 'campo_destino' en los registros que cumplen el filtro."""
    actualizados = 0
    for fila in registros:
        if evaluar_condicion(fila.get(campo_filtro), operador, valor_filtro):
            fila[campo_destino] = nuevo_valor
            actualizados += 1
    return actualizados


def agregar_campo(
    registros: list[dict[str, Any]],
    campo: str,
    valor_por_defecto: Any = "",
) -> None:
    """[Apartado e] Añade un nuevo campo al esquema sin sobrescribir valores existentes."""
    nombre_limpio = campo.strip()
    if not nombre_limpio:
        raise ExcepcionManipulador("El nombre del campo no puede estar vacío.")
    for fila in registros:
        fila.setdefault(nombre_limpio, valor_por_defecto)


def quitar_campo(registros: list[dict[str, Any]], campo: str) -> None:
    """[Apartado e] Suprime un campo de todos los registros de forma segura."""
    for fila in registros:
        fila.pop(campo, None)
