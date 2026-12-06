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


def _a_flotante(valor: Any) -> float | None:
    """Convierte a float si es un número válido (excluye booleanos y None)."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        return float(valor)
    except (ValueError, TypeError):
        return None


def evaluar_condicion(valor_registro: Any, operador: str, valor_objetivo: Any) -> bool:
    """Evalúa comparaciones textuales, numéricas o de ausencia (None/null)."""
    if operador not in OPERADORES_VALIDOS:
        raise ExcepcionManipulador(
            f"Operador no soportado: '{operador}'. Use {', '.join(OPERADORES_VALIDOS)}."
        )

    if operador in {">", ">=", "<", "<="}:
        num_obj = _a_flotante(valor_objetivo)
        if num_obj is None:
            raise ExcepcionManipulador(
                f"El operador '{operador}' requiere un valor objetivo numérico "
                f"(recibido: {valor_objetivo!r})."
            )
        num_reg = _a_flotante(valor_registro)
        if num_reg is None:
            return False
        if operador == ">":
            return num_reg > num_obj
        if operador == ">=":
            return num_reg >= num_obj
        if operador == "<":
            return num_reg < num_obj
        return num_reg <= num_obj

    if valor_registro is None:
        es_nulo = valor_objetivo is None or (
            isinstance(valor_objetivo, str)
            and valor_objetivo.strip().lower() in {"none", "null"}
        )
        if operador == "==":
            return es_nulo
        if operador == "!=":
            return not es_nulo
        return False

    if operador == "contains":
        if valor_objetivo is None:
            return False
        return str(valor_objetivo).lower() in str(valor_registro).lower()

    # Operadores "==" y "!="
    if valor_objetivo is None:
        return operador == "!="

    num_reg = _a_flotante(valor_registro)
    num_obj = _a_flotante(valor_objetivo)
    if num_reg is not None and num_obj is not None:
        iguales = num_reg == num_obj
    else:
        iguales = str(valor_registro) == str(valor_objetivo)
    return iguales if operador == "==" else not iguales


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
) -> int:
    """[Apartado e] Añade un nuevo campo al esquema sin sobrescribir valores existentes."""
    nombre_limpio = campo.strip()
    if not nombre_limpio:
        raise ExcepcionManipulador("El nombre del campo no puede estar vacío.")
    añadidos = 0
    for fila in registros:
        if nombre_limpio not in fila:
            fila[nombre_limpio] = valor_por_defecto
            añadidos += 1
    return añadidos


def quitar_campo(registros: list[dict[str, Any]], campo: str) -> int:
    """[Apartado e] Suprime un campo de todos los registros de forma segura."""
    eliminados = 0
    for fila in registros:
        if campo in fila:
            fila.pop(campo, None)
            eliminados += 1
    return eliminados
