"""
Módulo: interfaz_cli.py
Descripción: Interfaz interactiva de terminal modularizada, con limpieza de pantalla,
             paginación tabular y selección asistida de archivos, campos y operadores.
Práctica 1 - Adquisición e Integración de Datos (ULL).
"""

import csv
import os
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from manipulador_ficheros.excepciones import ExcepcionManipulador
from manipulador_ficheros.io_ficheros import cargar, detectar_datasets_locales, guardar
from manipulador_ficheros.operaciones import (
    OPERADORES_VALIDOS,
    actualizar,
    agregar_campo,
    eliminar,
    filtrar,
    info_fichero,
    insertar,
    obtener_campos,
    quitar_campo,
)
from manipulador_ficheros.pruebas import ejecutar_pruebas_aceptacion


@dataclass
class EstadoSesion:
    """Mantiene el estado actual del dataset cargado en memoria."""

    ruta: Path | None = None
    formato: str = ""
    registros: list[dict[str, Any]] = field(default_factory=list)
    metadatos: dict[str, str] = field(default_factory=dict)
    modificado: bool = False

    @property
    def esta_cargado(self) -> bool:
        return self.ruta is not None

    @property
    def campos(self) -> list[str]:
        return obtener_campos(self.registros)


# ==============================================================================
# UTILIDADES DE CONSOLA Y PRESENTACIÓN
# ==============================================================================


def limpiar_pantalla() -> None:
    """Limpia la terminal de forma compatible con Windows, Linux/WSL y macOS."""
    if os.name == "nt":
        os.system("cls")
    else:
        if os.system("clear") != 0:
            print("\033[2J\033[H", end="")


def pausar(mensaje: str = "\nPulsa ENTER para volver al menú...") -> None:
    """Detiene el flujo para permitir leer la salida antes de limpiar pantalla."""
    input(mensaje)


def mostrar_cabecera(estado: EstadoSesion, subtitulo: str = "MENÚ PRINCIPAL") -> None:
    """Dibuja la cabecera superior con el estado en tiempo real de la sesión."""
    limpiar_pantalla()
    ancho = 74
    print("═" * ancho)
    print("  PRÁCTICA 1 · EXPLORADOR Y MANIPULADOR DE DATOS (CSV / JSON / XML)")
    print(f"  Vista: {subtitulo}")
    print("─" * ancho)
    if estado.esta_cargado and estado.ruta is not None:
        marca = " * [Cambios sin guardar]" if estado.modificado else " [Sincronizado]"
        print(
            f"  Archivo: {estado.ruta.name} ({estado.formato.upper()}) | "
            f"Registros: {len(estado.registros)} | Campos: {len(estado.campos)}{marca}"
        )
    else:
        print(
            "  Estado : Ningún fichero cargado en memoria (usa la opción 1 para empezar)"
        )
    print("═" * ancho)


def parsear_valor_entrada(texto: str) -> Any:
    """Convierte 'None' o 'null' al valor nulo de Python; conserva el resto como texto."""
    if texto.strip().lower() in {"none", "null"}:
        return None
    return texto


def confirmar(pregunta: str) -> bool:
    """Solicita confirmación explícita (s/n) al usuario."""
    resp = input(f"{pregunta} [s/N]: ").strip().lower()
    return resp in {"s", "si", "sí", "y", "yes"}


def seleccionar_campo(campos: list[str], etiqueta: str = "Selecciona un campo") -> str:
    """Permite elegir un campo por su número de índice o escribiendo su nombre."""
    if not campos:
        raise ValueError("No hay campos disponibles en el dataset actual.")

    print(f"\n{etiqueta}:")
    for idx, nombre in enumerate(campos, start=1):
        print(f"  {idx:>2}. {nombre}")

    eleccion = input("Número o nombre del campo: ").strip()
    if eleccion.isdigit():
        indice = int(eleccion) - 1
        if 0 <= indice < len(campos):
            return campos[indice]
        raise ValueError(f"Número de campo fuera de rango (1-{len(campos)}).")

    if eleccion in campos:
        return eleccion
    raise KeyError(f"El campo '{eleccion}' no existe en el esquema actual.")


def seleccionar_operador() -> str:
    """Muestra los operadores disponibles y devuelve el seleccionado (por defecto '==')."""
    descripciones = {
        "==": "igual a",
        "!=": "distinto de",
        ">": "mayor que (numérico)",
        ">=": "mayor o igual que (numérico)",
        "<": "menor que (numérico)",
        "<=": "menor o igual que (numérico)",
        "contains": "contiene subcadena",
    }
    print("\nOperadores disponibles:")
    for idx, op in enumerate(OPERADORES_VALIDOS, start=1):
        print(f"  {idx}. {op:<8} ({descripciones[op]})")

    eleccion = input("Número u operador [Enter = ==]: ").strip()
    if not eleccion:
        return "=="
    if eleccion.isdigit():
        indice = int(eleccion) - 1
        if 0 <= indice < len(OPERADORES_VALIDOS):
            return OPERADORES_VALIDOS[indice]
        raise ValueError("Número de operador no válido.")
    if eleccion in OPERADORES_VALIDOS:
        return eleccion
    raise ValueError(f"Operador '{eleccion}' no soportado.")


def _recortar(texto: str, max_ancho: int) -> str:
    return texto if len(texto) <= max_ancho else f"{texto[: max_ancho - 1]}…"


def imprimir_tabla(
    registros: list[dict[str, Any]],
    campos: list[str] | None = None,
    tam_pagina: int = 20,
) -> None:
    """Muestra registros formateados en tabla alineada con paginación interactiva."""
    if not registros:
        print("\n[INFO] No hay registros que coincidan con la vista actual.")
        return

    columnas = campos or obtener_campos(registros)
    total = len(registros)
    inicio = 0
    mostrar_todo = False

    while inicio < total:
        fin = total if mostrar_todo else min(inicio + tam_pagina, total)
        bloque = registros[inicio:fin]

        anchos: dict[str, int] = {}
        for col in columnas:
            max_dato = max(
                (
                    len("NULL" if fila.get(col) is None else str(fila.get(col)))
                    for fila in bloque
                    if isinstance(fila, dict)
                ),
                default=0,
            )
            anchos[col] = min(28, max(len(col), max_dato))

        idx_ancho = max(3, len(str(total)))
        cabecera = f"{'#'.rjust(idx_ancho)} │ " + " │ ".join(
            col.ljust(anchos[col]) for col in columnas
        )
        separador = f"{'─' * idx_ancho}─┼─" + "─┼─".join(
            "─" * anchos[col] for col in columnas
        )

        print(f"\n{cabecera}")
        print(separador)
        for offset, fila in enumerate(bloque, start=inicio + 1):
            celdas = []
            for col in columnas:
                val = fila.get(col)
                texto = "NULL" if val is None else str(val)
                celdas.append(_recortar(texto, anchos[col]).ljust(anchos[col]))
            print(f"{str(offset).rjust(idx_ancho)} │ " + " │ ".join(celdas))

        print(f"\nMostrando registros {inicio + 1}-{fin} de {total}.")
        if fin >= total:
            break

        opcion = (
            input(
                "[ENTER] Siguiente página | [T] Ver todos | [D] Detalle de un registro | [Q] Salir vista: "
            )
            .strip()
            .lower()
        )
        if opcion == "q":
            break
        elif opcion == "t":
            mostrar_todo = True
        elif opcion == "d":
            num_str = input(f"Número de registro (1-{total}): ").strip()
            if num_str.isdigit() and 1 <= int(num_str) <= total:
                reg = registros[int(num_str) - 1]
                print(f"\n--- Detalle del registro #{num_str} ---")
                for k, v in reg.items():
                    print(f"  {k}: {v}")
                input("\nPulsa ENTER para continuar...")
        else:
            inicio = fin


# ==============================================================================
# ACCIONES MODULARES DEL MENÚ (APARTADOS a - f)
# ==============================================================================


def accion_cargar(estado: EstadoSesion) -> None:
    """Permite seleccionar rápidamente un dataset local o introducir una ruta."""
    mostrar_cabecera(estado, "1. CARGAR FICHERO EN MEMORIA")
    locales = detectar_datasets_locales(".")

    if locales:
        print("\nFicheros detectados en el directorio actual:")
        for idx, fichero in enumerate(locales, start=1):
            print(f"  {idx}. {fichero.name}")
        print("  0. Introducir otra ruta manualmente")

        eleccion = input(
            "\nSelecciona un fichero por número o escribe su ruta: "
        ).strip()
        if eleccion == "0":
            ruta_str = input("Ruta del fichero (.csv, .json, .xml): ").strip()
        elif eleccion.isdigit() and 1 <= int(eleccion) <= len(locales):
            ruta_str = str(locales[int(eleccion) - 1])
        else:
            ruta_str = eleccion
    else:
        ruta_str = input("\nRuta del fichero (.csv, .json, .xml): ").strip()

    if not ruta_str:
        print("[AVISO] Operación cancelada.")
        pausar()
        return

    ruta, formato, registros, metadatos = cargar(ruta_str)
    estado.ruta = ruta
    estado.formato = formato
    estado.registros = registros
    estado.metadatos = metadatos
    estado.modificado = False

    print(
        f"\n[OK] Fichero '{ruta.name}' cargado correctamente ({len(registros)} registros)."
    )
    pausar()


def accion_info(estado: EstadoSesion) -> None:
    """[Apartado a] Muestra los metadatos completos del archivo cargado."""
    mostrar_cabecera(estado, "2. [a] INFORMACIÓN DEL FICHERO")
    assert estado.ruta is not None
    datos = info_fichero(estado.ruta, estado.formato, estado.registros)
    print(f"\n  Nombre del archivo : {datos['nombre']}")
    print(f"  Ruta absoluta      : {datos['ruta']}")
    print(f"  Formato de origen  : {datos['formato']}")
    print(f"  Registros cargados : {datos['total_registros']}")
    print(f"  Número de campos   : {len(datos['campos'])}")
    print(f"  Lista de campos    : {', '.join(datos['campos'])}")
    pausar()


def accion_visualizar(estado: EstadoSesion) -> None:
    """[Apartado b] Visualiza todos los registros cargados en memoria."""
    mostrar_cabecera(estado, "3. [b] VISUALIZACIÓN DE REGISTROS")
    imprimir_tabla(estado.registros, estado.campos)
    pausar()


def accion_filtrar(estado: EstadoSesion) -> None:
    """[Apartado c] Filtra registros por campo, operador y valor."""
    mostrar_cabecera(estado, "4. [c] FILTRADO DE REGISTROS")
    campo = seleccionar_campo(estado.campos, "Campo sobre el que filtrar")
    operador = seleccionar_operador()
    valor_raw = input("\nValor a comparar (usa 'None' para valores ausentes): ").strip()
    valor = parsear_valor_entrada(valor_raw)

    coincidencias = filtrar(estado.registros, campo, valor, operador)
    print(
        f"\n[RESULTADO] Filtro aplicado: {campo} {operador} {valor!r} -> {len(coincidencias)} coincidencia(s)."
    )
    imprimir_tabla(coincidencias, estado.campos)
    pausar()


def accion_insertar(estado: EstadoSesion) -> None:
    """[Apartado d] Inserta un nuevo registro solicitando valor para cada campo."""
    mostrar_cabecera(estado, "5. [d] INSERTAR NUEVO REGISTRO")
    campos = estado.campos
    if not campos:
        raise ValueError(
            "El esquema no tiene campos definidos. Añade primero un campo (opción 8)."
        )

    print(
        "\nIntroduce los valores para el nuevo registro (usa 'None' si deseas dejar un campo nulo):"
    )
    nuevo: dict[str, Any] = {}
    for campo in campos:
        entrada = input(f"  • {campo}: ").strip()
        nuevo[campo] = parsear_valor_entrada(entrada)

    insertar(estado.registros, nuevo)
    estado.modificado = True
    print(
        f"\n[OK] Registro añadido correctamente. Total en memoria: {len(estado.registros)}."
    )
    pausar()


def accion_eliminar(estado: EstadoSesion) -> None:
    """[Apartado d] Elimina registros que cumplen una condición previa confirmación."""
    mostrar_cabecera(estado, "6. [d] ELIMINAR REGISTROS POR FILTRO")
    campo = seleccionar_campo(estado.campos, "Campo de filtro para eliminación")
    operador = seleccionar_operador()
    valor_raw = input("\nValor del filtro (usa 'None' para valores ausentes): ").strip()
    valor = parsear_valor_entrada(valor_raw)

    previa = filtrar(estado.registros, campo, valor, operador)
    if not previa:
        print("\n[INFO] Ningún registro cumple esa condición. No se ha eliminado nada.")
        pausar()
        return

    print(
        f"\n[ATENCIÓN] Se van a eliminar {len(previa)} registro(s) que cumplen: {campo} {operador} {valor!r}."
    )
    if confirmar("¿Confirmas la eliminación?"):
        borrados = eliminar(estado.registros, campo, valor, operador)
        estado.modificado = True
        print(
            f"[OK] Se eliminaron {borrados} registro(s). Restantes: {len(estado.registros)}."
        )
    else:
        print("[INFO] Eliminación cancelada.")
    pausar()


def accion_actualizar(estado: EstadoSesion) -> None:
    """[Apartado d] Actualiza el valor de un campo en los registros que cumplen un filtro."""
    mostrar_cabecera(estado, "7. [d] ACTUALIZAR CAMPO EN REGISTROS")
    campo_filtro = seleccionar_campo(
        estado.campos, "Paso 1 · Campo de filtro para seleccionar filas"
    )
    operador = seleccionar_operador()
    valor_filtro_raw = input(
        "\nValor del filtro (usa 'None' para valores ausentes): "
    ).strip()
    valor_filtro = parsear_valor_entrada(valor_filtro_raw)

    campo_destino = seleccionar_campo(
        estado.campos, "Paso 2 · Campo cuyo valor deseas modificar"
    )
    nuevo_valor_raw = input(f"\nNuevo valor para '{campo_destino}': ").strip()
    nuevo_valor = parsear_valor_entrada(nuevo_valor_raw)

    modificados = actualizar(
        estado.registros,
        campo_filtro,
        valor_filtro,
        campo_destino,
        nuevo_valor,
        operador,
    )
    if modificados > 0:
        estado.modificado = True
    print(f"\n[OK] Se actualizaron {modificados} registro(s).")
    pausar()


def accion_agregar_campo(estado: EstadoSesion) -> None:
    """[Apartado e] Incorpora un nuevo campo a todos los registros."""
    mostrar_cabecera(estado, "8. [e] AÑADIR NUEVO CAMPO AL ESQUEMA")
    print(f"\nCampos actuales: {', '.join(estado.campos)}")
    nombre = input("Nombre del nuevo campo: ").strip()
    defecto_raw = input(
        "Valor por defecto para los registros existentes [Enter = vacío]: "
    ).strip()
    defecto = parsear_valor_entrada(defecto_raw)

    agregar_campo(estado.registros, nombre, defecto)
    estado.modificado = True
    print(f"\n[OK] Campo '{nombre}' añadido a {len(estado.registros)} registro(s).")
    pausar()


def accion_quitar_campo(estado: EstadoSesion) -> None:
    """[Apartado e] Elimina un campo existente del esquema."""
    mostrar_cabecera(estado, "9. [e] ELIMINAR CAMPO DEL ESQUEMA")
    campo = seleccionar_campo(estado.campos, "Selecciona el campo a suprimir")
    if confirmar(f"¿Eliminar permanentemente en memoria el campo '{campo}'?"):
        quitar_campo(estado.registros, campo)
        estado.modificado = True
        print(f"\n[OK] Campo '{campo}' eliminado.")
    else:
        print("[INFO] Operación cancelada.")
    pausar()


def accion_guardar(estado: EstadoSesion) -> None:
    """[Apartado f] Exporta los datos en memoria al formato original o a otro elegido."""
    mostrar_cabecera(estado, "10. [f] GUARDAR / EXPORTAR FICHERO")
    assert estado.ruta is not None

    print("\nSelecciona el formato de salida:")
    print(f"  1. CSV  (.csv)  {'[Original]' if estado.formato == 'csv' else ''}")
    print(f"  2. JSON (.json) {'[Original]' if estado.formato == 'json' else ''}")
    print(f"  3. XML  (.xml)  {'[Original]' if estado.formato == 'xml' else ''}")

    mapa_fmt = {"1": "csv", "2": "json", "3": "xml", "": estado.formato}
    eleccion = input(f"Opción [Enter = {estado.formato.upper()}]: ").strip().lower()
    fmt_destino = mapa_fmt.get(eleccion, eleccion.lstrip("."))
    if fmt_destino not in {"csv", "json", "xml"}:
        raise ValueError("Formato no válido. Elige 1 (CSV), 2 (JSON) o 3 (XML).")

    sugerido = f"{estado.ruta.stem}_salida.{fmt_destino}"
    nombre_salida = input(
        f"Nombre o ruta del fichero de destino [Enter = '{sugerido}']: "
    ).strip()
    ruta_final = Path(nombre_salida or sugerido)
    if ruta_final.suffix.lower() != f".{fmt_destino}":
        ruta_final = ruta_final.with_suffix(f".{fmt_destino}")

    if ruta_final.resolve() == estado.ruta.resolve() and not confirmar(
        "[ATENCIÓN] Vas a sobrescribir el archivo original. ¿Continuar?"
    ):
        print("[INFO] Guardado cancelado.")
        pausar()
        return

    destino = guardar(ruta_final, estado.registros, estado.formato, estado.metadatos)
    estado.modificado = False
    print(f"\n[OK] Datos exportados correctamente en:\n     {destino}")
    pausar()


def accion_pruebas(estado: EstadoSesion) -> None:
    """Ejecuta la batería automatizada de pruebas de aceptación."""
    mostrar_cabecera(estado, "11. PRUEBAS AUTOMATIZADAS DE ACEPTACIÓN")
    ejecutar_pruebas_aceptacion()
    pausar()


# ==============================================================================
# BUCLE PRINCIPAL DEL MENÚ DE TERMINAL
# ==============================================================================

ACCIONES_CON_FICHERO: dict[str, Callable[[EstadoSesion], None]] = {
    "2": accion_info,
    "3": accion_visualizar,
    "4": accion_filtrar,
    "5": accion_insertar,
    "6": accion_eliminar,
    "7": accion_actualizar,
    "8": accion_agregar_campo,
    "9": accion_quitar_campo,
    "10": accion_guardar,
}


def ejecutar_cli() -> None:
    """Inicia el bucle principal de la interfaz de terminal."""
    estado = EstadoSesion()

    while True:
        mostrar_cabecera(estado, "MENÚ PRINCIPAL")
        print("""
  [GESTIÓN DE ARCHIVOS]
    1. Cargar fichero (CSV, JSON o XML)
   10. [f] Guardar / exportar datos a fichero

  [CONSULTA Y VISUALIZACIÓN]
    2. [a] Mostrar información del fichero y total de registros
    3. [b] Mostrar contenido completo en tabla paginada
    4. [c] Filtrar registros por condición lógica

  [MANIPULACIÓN Y ESTRUCTURA EN MEMORIA]
    5. [d] Insertar un nuevo registro
    6. [d] Eliminar registros mediante filtro
    7. [d] Actualizar campo en registros filtrados
    8. [e] Añadir nuevo campo al esquema
    9. [e] Eliminar campo existente del esquema

  [VERIFICACIÓN Y SISTEMA]
   11. Ejecutar matriz de pruebas automatizadas (assert)
    0. Salir
""")
        opcion = input("Selecciona una opción: ").strip()

        try:
            if opcion == "0":
                if estado.modificado and not confirmar(
                    "Tienes cambios sin guardar. ¿Seguro que deseas salir?"
                ):
                    continue
                limpiar_pantalla()
                print("Sesión finalizada.")
                break

            elif opcion == "1":
                accion_cargar(estado)

            elif opcion == "11":
                accion_pruebas(estado)

            elif opcion in ACCIONES_CON_FICHERO:
                if not estado.esta_cargado:
                    print("\n[AVISO] Primero debes cargar un fichero (opción 1).")
                    pausar()
                else:
                    ACCIONES_CON_FICHERO[opcion](estado)

            else:
                print(
                    "\n[AVISO] Opción no reconocida. Introduce un número del 0 al 11."
                )
                pausar()

        except (
            AssertionError,
            ExcepcionManipulador,
            IndexError,
            KeyError,
            OSError,
            csv.Error,
            ET.ParseError,
            TypeError,
            ValueError,
        ) as exc:
            print(f"\n[ERROR] {exc}")
            pausar()
