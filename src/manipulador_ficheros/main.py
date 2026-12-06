"""
Módulo: main.py
Descripción: Punto de entrada principal de la Práctica 1 (Adquisición e Integración de Datos).
             Permite iniciar la aplicación en modo Terminal (CLI), Interfaz Gráfica (GUI)
             o ejecutar directamente la batería de pruebas automatizadas.
"""

import sys

from manipulador_ficheros.excepciones import ExcepcionManipulador
from manipulador_ficheros.interfaz_cli import ejecutar_cli, limpiar_pantalla
from manipulador_ficheros.pruebas import ejecutar_pruebas_aceptacion


def iniciar_interfaz_grafica() -> None:
    """Carga e inicia la GUI de Tkinter con respaldo automático a terminal si no hay entorno gráfico."""
    try:
        from tkinter import TclError
    except ImportError as exc:
        print(f"\n[AVISO] Tkinter no está disponible ({exc}).")
        print("Cambiando automáticamente al menú interactivo por terminal...")
        input("Pulsa ENTER para continuar...")
        ejecutar_cli()
        return

    try:
        from manipulador_ficheros.interfaz_gui import ejecutar_gui

        ejecutar_gui()
    except (ExcepcionManipulador, ImportError, RuntimeError, TclError) as exc:
        print(f"\n[AVISO] No se pudo iniciar la interfaz gráfica ({exc}).")
        print("Cambiando automáticamente al menú interactivo por terminal...")
        input("Pulsa ENTER para continuar...")
        ejecutar_cli()


def main() -> None:
    """Selector de modo de ejecución mediante argumentos o menú inicial."""
    args = {arg.lower() for arg in sys.argv[1:]}

    if "--test" in args:
        ejecutar_pruebas_aceptacion()
        return
    if "--cli" in args:
        ejecutar_cli()
        return
    if "--gui" in args:
        iniciar_interfaz_grafica()
        return

    while True:
        limpiar_pantalla()
        print("═" * 64)
        print("  PRÁCTICA 1 · ADQUISICIÓN E INTEGRACIÓN DE DATOS (ULL)")
        print("  Exploración y manipulación de ficheros CSV, JSON y XML")
        print("═" * 64)
        print("""
  Selecciona el modo de ejecución:

    1. Menú interactivo por Terminal (CLI)
    2. Interfaz Gráfica de Escritorio (GUI)
    3. Ejecutar pruebas automatizadas de aceptación (assert)
    0. Salir
""")
        eleccion = input("Opción [1/2/3/0]: ").strip()

        if eleccion == "1":
            ejecutar_cli()
            break
        elif eleccion == "2":
            iniciar_interfaz_grafica()
            break
        elif eleccion == "3":
            limpiar_pantalla()
            ejecutar_pruebas_aceptacion()
            input("\nPulsa ENTER para volver al selector...")
        elif eleccion == "0":
            limpiar_pantalla()
            print("Programa finalizado.")
            break
        else:
            print("\n[AVISO] Opción no válida.")
            input("Pulsa ENTER para intentar de nuevo...")


if __name__ == "__main__":
    main()
