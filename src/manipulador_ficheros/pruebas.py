"""
Módulo: pruebas.py
Descripción: Matriz automatizada de pruebas funcionales (assert) sobre los tres datasets
             obligatorios: iris.csv, country.json y movies.xml.
Práctica 1 - Adquisición e Integración de Datos (ULL).
"""

from manipulador_ficheros.io_ficheros import cargar, guardar
from manipulador_ficheros.operaciones import (
    actualizar,
    agregar_campo,
    eliminar,
    filtrar,
    insertar,
    quitar_campo,
)


def ejecutar_pruebas_aceptacion() -> None:
    """Verifica de forma aislada todos los requisitos a)-f) con los tres ficheros."""
    print("=== EJECUTANDO MATRIZ DE PRUEBAS DE ACEPTACIÓN ===")

    # 1. iris.csv
    ruta_iris, fmt_iris, regs_iris, _ = cargar("iris.csv")
    assert len(regs_iris) == 150
    assert len(filtrar(regs_iris, "iris", "Iris-setosa")) == 50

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

    salida_iris = guardar("iris_test_tmp.json", regs_iris, fmt_iris)
    _, _, recargados_iris, _ = cargar(salida_iris)
    assert len(recargados_iris) == 101
    salida_iris.unlink(missing_ok=True)
    print(
        f"[OK] {ruta_iris.name}: lectura (150), filtro (50), DML, DDL y exportación JSON."
    )

    # 2. country.json
    ruta_country, fmt_country, regs_country, _ = cargar("country.json")
    assert len(regs_country) == 135
    assert len(filtrar(regs_country, "code", "ES")) == 1
    assert len(filtrar(regs_country, "code", None)) == 2

    salida_country = guardar("country_test_tmp.csv", regs_country, fmt_country)
    _, _, recargados_country, _ = cargar(salida_country)
    assert len(recargados_country) == 135
    salida_country.unlink(missing_ok=True)
    print(
        f"[OK] {ruta_country.name}: lectura (135), filtro 'ES' (1), nulos (2) y exportación CSV."
    )

    # 3. movies.xml
    ruta_movies, fmt_movies, regs_movies, meta_movies = cargar("movies.xml")
    assert len(regs_movies) == 14
    assert len(filtrar(regs_movies, "@favorite", "True")) == 7

    salida_movies = guardar("movies_test_tmp.xml", regs_movies, fmt_movies, meta_movies)
    _, _, recargados_movies, _ = cargar(salida_movies)
    assert len(recargados_movies) == 14
    assert (
        recargados_movies[0]["@title"] == "Indiana Jones: The raiders of the lost Ark"
    )
    assert recargados_movies[1]["format@multiple"] == "Yes"
    salida_movies.unlink(missing_ok=True)
    print(
        f"[OK] {ruta_movies.name}: lectura (14), filtro @favorite='True' (7) y round-trip XML."
    )
