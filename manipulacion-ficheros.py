import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

# ==============================================================================
# CAPA 1: LECTORES ESPECÍFICOS POR FORMATO (CSV, JSON, XML)
# ==============================================================================

FORMATOS_ADMITIDOS = {".csv": "csv", ".json": "json", ".xml": "xml"}


def leer_csv(ruta: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Lee un fichero CSV usando csv.DictReader y devuelve (registros, metadatos)."""
    with ruta.open("r", encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if not lector.fieldnames:
            raise ValueError("El fichero CSV está vacío o carece de cabecera.")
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
        raise ValueError(
            "El fichero JSON debe contener una lista de objetos (diccionarios)."
        )

    # Se mantiene cada objeto tal cual sin inventar campos ausentes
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
    """Punto de entrada unificado para cargar ficheros CSV, JSON o XML."""
    ruta = Path(ruta_archivo).expanduser().resolve()
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encuentra el archivo: {ruta}")

    formato = FORMATOS_ADMITIDOS.get(ruta.suffix.lower())
    if formato is None:
        raise ValueError(
            f"Formato '{ruta.suffix}' no admitido. Formatos válidos: {', '.join(FORMATOS_ADMITIDOS)}"
        )

    lectores = {
        "csv": leer_csv,
        "json": leer_json,
        "xml": leer_xml,
    }
    registros, metadatos = lectores[formato](ruta)
    return ruta, formato, registros, metadatos


# ==============================================================================
# CAPA 2: NÚCLEO AGNÓSTICO (CONSULTA, MANIPULACIÓN Y ESTRUCTURA EN MEMORIA)
# ==============================================================================


def obtener_campos(registros: list[dict[str, Any]]) -> list[str]:
    """Devuelve todos los campos únicos presentes en el conjunto de registros."""
    return list(dict.fromkeys(campo for fila in registros for campo in fila))


def _evaluar_condicion(valor_registro: Any, operador: str, valor_objetivo: Any) -> bool:
    """Evalúa condiciones textuales, numéricas o de ausencia (None/null)."""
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
            raise ValueError(
                f"El operador '{operador}' requiere valores numéricos (recibido: '{valor_registro}' y '{valor_objetivo}')."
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

    raise ValueError(
        f"Operador no soportado: '{operador}'. Use ==, !=, >, >=, <, <= o contains."
    )


def mostrar_info(ruta: Path, formato: str, registros: list[dict[str, Any]]) -> None:
    """[Apartado a] Muestra ruta completa, formato, número de registros y campos."""
    campos = obtener_campos(registros)
    print(f"\nFichero  : {ruta}")
    print(f"Formato  : {formato.upper()}")
    print(f"Registros: {len(registros)}")
    print(f"Campos   : {campos}")


def mostrar_registros(
    registros: list[dict[str, Any]], limite: int | None = None
) -> None:
    """[Apartado b] Imprime los registros cargados en memoria."""
    if not registros:
        print("\n[INFO] No hay registros que mostrar.")
        return

    muestra = registros if limite is None else registros[:limite]
    for indice, fila in enumerate(muestra, start=1):
        print(f"[{indice}] {fila}")
    print(f"[INFO] Mostrados {len(muestra)} de {len(registros)} registro(s).")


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
        if _evaluar_condicion(fila.get(campo), operador, valor)
    ]


def insertar(registros: list[dict[str, Any]], nuevo_registro: dict[str, Any]) -> None:
    """[Apartado d] Inserta una copia del nuevo registro al final de la lista."""
    registros.append(nuevo_registro.copy())


def eliminar(
    registros: list[dict[str, Any]],
    campo: str,
    valor: Any,
    operador: str = "==",
) -> int:
    """[Apartado d] Elimina en sitio (registros[:]) los registros coincidentes."""
    antes = len(registros)
    registros[:] = [
        fila
        for fila in registros
        if not _evaluar_condicion(fila.get(campo), operador, valor)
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
    """[Apartado d] Actualiza 'campo_destino' en los registros seleccionados por filtro."""
    actualizados = 0
    for fila in registros:
        if _evaluar_condicion(fila.get(campo_filtro), operador, valor_filtro):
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
        raise ValueError("El nombre del campo no puede estar vacío.")
    for fila in registros:
        fila.setdefault(nombre_limpio, valor_por_defecto)


def quitar_campo(registros: list[dict[str, Any]], campo: str) -> None:
    """[Apartado e] Suprime un campo de todos los registros de forma segura."""
    for fila in registros:
        fila.pop(campo, None)


# ==============================================================================
# CAPA 3: EXPORTADORES ESPECÍFICOS POR FORMATO (CSV, JSON, XML)
# ==============================================================================


def guardar_csv(ruta: Path, registros: list[dict[str, Any]]) -> None:
    """Exporta los registros en memoria a un fichero CSV."""
    campos = obtener_campos(registros)
    if not campos:
        raise ValueError("No hay campos para generar el archivo CSV.")

    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=campos, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(registros)


def guardar_json(ruta: Path, registros: list[dict[str, Any]]) -> None:
    """Exporta los registros en memoria a un fichero JSON formateado."""
    with ruta.open("w", encoding="utf-8") as archivo:
        json.dump(registros, archivo, indent=2, ensure_ascii=False)


def guardar_xml(
    ruta: Path,
    registros: list[dict[str, Any]],
    etiqueta_raiz: str = "dataset",
    etiqueta_item: str = "record",
) -> None:
    """
    Reconstruye la jerarquía XML aplicando las reglas de mapeo:
      - '@attr'       -> atributo en el nodo del registro
      - 'hijo@attr'   -> atributo en un subelemento hijo
      - 'etiqueta'    -> subelemento hijo estándar (o <field name="..."> si no es tag válido)
    """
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
    """[Apartado f] Selecciona el exportador según la extensión de 'ruta_salida'."""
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
        raise ValueError(
            f"Formato de destino '{extension}' no admitido. Use .csv, .json o .xml."
        )

    return destino


# ==============================================================================
# CAPA 4: VERIFICACIÓN AUTOMATIZADA E INTERFAZ INTERACTIVA DE CONSOLA
# ==============================================================================


def ejecutar_pruebas_aceptacion() -> None:
    """Ejecuta la batería de verificación sobre iris.csv, country.json y movies.xml."""
    print("\n=== EJECUTANDO MATRIZ DE PRUEBAS DE ACEPTACIÓN ===")

    # 1. Prueba sobre iris.csv
    ruta_iris, fmt_iris, regs_iris, _ = cargar("iris.csv")
    assert len(regs_iris) == 150
    setosas = filtrar(regs_iris, "iris", "Iris-setosa")
    assert len(setosas) == 50
    insertar(
        regs_iris,
        {
            "sepal_length": "5.0",
            "sepal_width": "3.4",
            "petal_length": "1.5",
            "petal_width": "0.2",
            "iris": "Iris-setosa",
        },
    )
    assert len(regs_iris) == 151
    assert eliminar(regs_iris, "iris", "Iris-virginica") == 50
    assert len(regs_iris) == 101
    assert actualizar(regs_iris, "iris", "Iris-setosa", "iris", "SETOSA") == 51
    agregar_campo(regs_iris, "origen", "laboratorio")
    assert all("origen" in r for r in regs_iris)
    quitar_campo(regs_iris, "origen")
    assert all("origen" not in r for r in regs_iris)
    salida_iris = guardar("iris_verificado.json", regs_iris, fmt_iris)
    _, _, recargados_iris, _ = cargar(salida_iris)
    assert len(recargados_iris) == 101
    salida_iris.unlink(missing_ok=True)
    print(
        f"[OK] {ruta_iris.name}: lectura (150), filtro (50), DML, DDL y conversión JSON verificados."
    )

    # 2. Prueba sobre country.json
    ruta_country, fmt_country, regs_country, _ = cargar("country.json")
    assert len(regs_country) == 135
    assert len(filtrar(regs_country, "code", "ES")) == 1
    sin_codigo = filtrar(regs_country, "code", None)
    assert len(sin_codigo) == 2
    salida_country = guardar("country_verificado.csv", regs_country, fmt_country)
    _, _, recargados_country, _ = cargar(salida_country)
    assert len(recargados_country) == 135
    salida_country.unlink(missing_ok=True)
    print(
        f"[OK] {ruta_country.name}: lectura (135), filtro 'ES' (1), nulos (2) y exportación CSV verificados."
    )

    # 3. Prueba sobre movies.xml
    ruta_movies, fmt_movies, regs_movies, meta_movies = cargar("movies.xml")
    assert len(regs_movies) == 14
    assert len(filtrar(regs_movies, "@favorite", "True")) == 7
    salida_movies = guardar(
        "movies_verificado.xml", regs_movies, fmt_movies, meta_movies
    )
    _, _, recargados_movies, _ = cargar(salida_movies)
    assert len(recargados_movies) == 14
    assert (
        recargados_movies[0]["@title"] == "Indiana Jones: The raiders of the lost Ark"
    )
    assert recargados_movies[1]["format@multiple"] == "Yes"
    salida_movies.unlink(missing_ok=True)
    print(
        f"[OK] {ruta_movies.name}: lectura (14), filtro @favorite='True' (7) y round-trip XML verificados."
    )


def main() -> None:
    """Bucle principal del menú interactivo por consola."""
    if "--test" in sys.argv:
        ejecutar_pruebas_aceptacion()
        return

    ruta_actual: Path | None = None
    formato_actual: str = ""
    registros: list[dict[str, Any]] = []
    metadatos_actuales: dict[str, str] = {}

    while True:
        print("\n" + "=" * 68)
        print("PRÁCTICA 1 - EXPLORACIÓN Y MANIPULACIÓN DE FICHEROS (CSV / JSON / XML)")
        if ruta_actual is not None:
            print(
                f"Activo: {ruta_actual.name} | Formato: {formato_actual.upper()} | Registros: {len(registros)}"
            )
        else:
            print("Activo: Ningún fichero cargado en memoria")
        print("=" * 68)
        print("1. Cargar fichero (iris.csv, country.json, movies.xml...)")
        print("2. [a] Mostrar información del fichero y número de registros")
        print("3. [b] Mostrar todos los registros en memoria")
        print("4. [c] Filtrar registros por campo y condición")
        print("5. [d] Insertar un nuevo registro")
        print("6. [d] Eliminar registros aplicando un filtro")
        print("7. [d] Actualizar campo en registros filtrados")
        print("8. [e] Añadir nuevo campo al esquema")
        print("9. [e] Eliminar campo existente del esquema")
        print("10.[f] Guardar / exportar datos a fichero")
        print("11. Ejecutar batería de pruebas de aceptación (assert)")
        print("0. Salir")

        opcion = input("\nSeleccione una opción: ").strip()

        try:
            if opcion == "0":
                print("Programa finalizado.")
                break

            elif opcion == "1":
                entrada = input("Ruta del archivo a cargar: ").strip()
                ruta_actual, formato_actual, registros, metadatos_actuales = cargar(
                    entrada
                )
                mostrar_info(ruta_actual, formato_actual, registros)

            elif opcion == "11":
                ejecutar_pruebas_aceptacion()

            elif ruta_actual is None:
                print("[AVISO] Primero debe cargar un fichero mediante la opción 1.")

            elif opcion == "2":
                mostrar_info(ruta_actual, formato_actual, registros)

            elif opcion == "3":
                mostrar_registros(registros)

            elif opcion == "4":
                print(f"Campos disponibles: {obtener_campos(registros)}")
                campo = input("Campo de búsqueda: ").strip()
                operador = (
                    input(
                        "Operador (==, !=, >, >=, <, <=, contains) [Enter = ==]: "
                    ).strip()
                    or "=="
                )
                valor = input(
                    "Valor a buscar (use 'None' para valores ausentes): "
                ).strip()
                valor_eval = None if valor.lower() in {"none", "null"} else valor
                coincidencias = filtrar(registros, campo, valor_eval, operador)
                mostrar_registros(coincidencias)

            elif opcion == "5":
                campos = obtener_campos(registros)
                if not campos:
                    raise IndexError(
                        "No hay campos definidos en memoria para construir un registro."
                    )
                nuevo: dict[str, Any] = {}
                for campo in campos:
                    nuevo[campo] = input(f"  Valor para '{campo}': ").strip()
                insertar(registros, nuevo)
                print(f"[OK] Registro insertado. Total actual: {len(registros)}")

            elif opcion == "6":
                print(f"Campos disponibles: {obtener_campos(registros)}")
                campo = input("Campo de filtro para eliminar: ").strip()
                operador = (
                    input(
                        "Operador (==, !=, >, >=, <, <=, contains) [Enter = ==]: "
                    ).strip()
                    or "=="
                )
                valor = input("Valor del filtro: ").strip()
                valor_eval = None if valor.lower() in {"none", "null"} else valor
                eliminados = eliminar(registros, campo, valor_eval, operador)
                print(
                    f"[OK] Registros eliminados: {eliminados} | Restantes: {len(registros)}"
                )

            elif opcion == "7":
                print(f"Campos disponibles: {obtener_campos(registros)}")
                c_filtro = input("Campo de filtro: ").strip()
                operador = (
                    input(
                        "Operador (==, !=, >, >=, <, <=, contains) [Enter = ==]: "
                    ).strip()
                    or "=="
                )
                v_filtro = input("Valor de filtro: ").strip()
                v_filtro_eval = (
                    None if v_filtro.lower() in {"none", "null"} else v_filtro
                )
                c_destino = input("Campo destino a actualizar: ").strip()
                v_nuevo = input("Nuevo valor: ").strip()
                modificados = actualizar(
                    registros, c_filtro, v_filtro_eval, c_destino, v_nuevo, operador
                )
                print(f"[OK] Registros actualizados: {modificados}")

            elif opcion == "8":
                nuevo_campo = input("Nombre del nuevo campo: ").strip()
                defecto = input("Valor por defecto: ").strip()
                agregar_campo(registros, nuevo_campo, defecto)
                print(f"[OK] Campo '{nuevo_campo}' incorporado a todos los registros.")

            elif opcion == "9":
                print(f"Campos disponibles: {obtener_campos(registros)}")
                campo_borrar = input("Nombre del campo a suprimir: ").strip()
                quitar_campo(registros, campo_borrar)
                print(f"[OK] Campo '{campo_borrar}' suprimido del esquema.")

            elif opcion == "10":
                sugerido = f"{ruta_actual.stem}_salida.{formato_actual}"
                destino_str = input(
                    f"Ruta de salida con extensión (.csv/.json/.xml) [Enter = '{sugerido}']: "
                ).strip()
                destino = guardar(
                    destino_str or sugerido,
                    registros,
                    formato_actual,
                    metadatos_actuales,
                )
                print(f"[OK] Archivo guardado correctamente en: {destino}")

            else:
                print("[AVISO] Opción no válida.")

        except (
            FileNotFoundError,
            json.JSONDecodeError,
            ET.ParseError,
            KeyError,
            ValueError,
            IndexError,
        ) as error:
            print(f"[ERROR] {error}")


if __name__ == "__main__":
    main()
