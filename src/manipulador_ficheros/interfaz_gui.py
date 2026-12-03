"""
Módulo: interfaz_gui.py
Descripción: Interfaz gráfica de escritorio desarrollada con Tkinter (biblioteca estándar)
             para explorar, filtrar, manipular y exportar ficheros CSV, JSON y XML.
Práctica 1 - Adquisición e Integración de Datos (ULL).
"""

import contextlib
import io
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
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


def _parsear_valor(texto: str) -> Any:
    """Convierte 'None' o 'null' en None; conserva el resto como cadena."""
    if texto.strip().lower() in {"none", "null"}:
        return None
    return texto


class AplicacionGUI(tk.Tk):
    """Ventana principal de la aplicación gráfica para la Práctica 1."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Práctica 1 · Explorador y Manipulador de Datos (CSV / JSON / XML)")
        self.geometry("1120x680")
        self.minsize(920, 560)

        self.ruta_actual: Path | None = None
        self.formato_actual: str = ""
        self.registros: list[dict[str, Any]] = []
        self.vista_actual: list[dict[str, Any]] = []
        self.metadatos_actuales: dict[str, str] = {}
        self.modificado: bool = False
        self._orden_ascendente: dict[str, bool] = {}

        self._configurar_estilos()
        self._construir_interfaz()

    def _configurar_estilos(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Info.TLabel", font=("Segoe UI", 9))
        style.configure("Accion.TButton", padding=(10, 5))
        style.configure("Treeview", rowheight=25, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

    def _construir_interfaz(self) -> None:
        # 1. Barra superior: Carga rápida, Abrir y Guardar
        barra_archivo = ttk.Frame(self, padding=(12, 10, 12, 6))
        barra_archivo.pack(fill=tk.X)

        ttk.Button(
            barra_archivo,
            text="📂 Abrir fichero...",
            style="Accion.TButton",
            command=self._abrir_dialogo_archivo,
        ).pack(side=tk.LEFT, padx=(0, 8))

        locales = detectar_datasets_locales(".")
        if locales:
            ttk.Label(barra_archivo, text="Acceso rápido:").pack(
                side=tk.LEFT, padx=(4, 4)
            )
            for fichero in locales[:4]:
                ttk.Button(
                    barra_archivo,
                    text=fichero.name,
                    command=lambda p=fichero: self._cargar_desde_ruta(p),
                ).pack(side=tk.LEFT, padx=2)

        ttk.Button(
            barra_archivo,
            text="✅ Pruebas (assert)",
            style="Accion.TButton",
            command=self._ejecutar_pruebas_gui,
        ).pack(side=tk.RIGHT, padx=(6, 0))

        self.btn_guardar = ttk.Button(
            barra_archivo,
            text="💾 Guardar / Exportar...",
            style="Accion.TButton",
            command=self._guardar_dialogo_archivo,
            state=tk.DISABLED,
        )
        self.btn_guardar.pack(side=tk.RIGHT, padx=(6, 0))

        # 2. Panel de información del archivo [Apartado a]
        marco_info = ttk.LabelFrame(
            self, text=" [a] Información del fichero cargado ", padding=(10, 6)
        )
        marco_info.pack(fill=tk.X, padx=12, pady=4)

        self.var_info_ruta = tk.StringVar(
            value="Ruta: Ningún fichero cargado en memoria."
        )
        self.var_info_resumen = tk.StringVar(
            value="Formato: - | Registros totales: 0 | Visibles: 0 | Campos: -"
        )

        ttk.Label(
            marco_info, textvariable=self.var_info_ruta, style="Info.TLabel"
        ).pack(anchor=tk.W)
        ttk.Label(
            marco_info, textvariable=self.var_info_resumen, style="Info.TLabel"
        ).pack(anchor=tk.W, pady=(2, 0))

        # 3. Barra de filtrado [Apartado c]
        marco_filtro = ttk.LabelFrame(
            self, text=" [c] Selección y filtrado de registros ", padding=(10, 6)
        )
        marco_filtro.pack(fill=tk.X, padx=12, pady=4)

        ttk.Label(marco_filtro, text="Campo:").pack(side=tk.LEFT, padx=(0, 4))
        self.combo_campo_filtro = ttk.Combobox(marco_filtro, state="readonly", width=20)
        self.combo_campo_filtro.pack(side=tk.LEFT, padx=(0, 10))

        ttk.Label(marco_filtro, text="Operador:").pack(side=tk.LEFT, padx=(0, 4))
        self.combo_operador = ttk.Combobox(
            marco_filtro, state="readonly", values=list(OPERADORES_VALIDOS), width=10
        )
        self.combo_operador.set("==")
        self.combo_operador.pack(side=tk.LEFT, padx=(0, 10))

        ttk.Label(marco_filtro, text="Valor (usa 'None' para nulos):").pack(
            side=tk.LEFT, padx=(0, 4)
        )
        self.entry_valor_filtro = ttk.Entry(marco_filtro, width=24)
        self.entry_valor_filtro.pack(side=tk.LEFT, padx=(0, 10))
        self.entry_valor_filtro.bind("<Return>", lambda _e: self._aplicar_filtro())

        self.btn_filtrar = ttk.Button(
            marco_filtro,
            text="🔍 Aplicar filtro",
            command=self._aplicar_filtro,
            state=tk.DISABLED,
        )
        self.btn_filtrar.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_limpiar_filtro = ttk.Button(
            marco_filtro,
            text="↺ Mostrar todos",
            command=self._restaurar_vista,
            state=tk.DISABLED,
        )
        self.btn_limpiar_filtro.pack(side=tk.LEFT)

        # 4. Tabla principal [Apartado b]
        marco_tabla = ttk.LabelFrame(
            self,
            text=" [b] Registros en memoria (doble clic en una fila para ver detalle) ",
            padding=6,
        )
        marco_tabla.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)

        self.tree = ttk.Treeview(marco_tabla, show="headings", selectmode="extended")
        scroll_y = ttk.Scrollbar(
            marco_tabla, orient=tk.VERTICAL, command=self.tree.yview
        )
        scroll_x = ttk.Scrollbar(
            marco_tabla, orient=tk.HORIZONTAL, command=self.tree.xview
        )
        self.tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        marco_tabla.rowconfigure(0, weight=1)
        marco_tabla.columnconfigure(0, weight=1)

        self.tree.bind("<Double-1>", self._mostrar_detalle_fila)

        # 5. Panel inferior de operaciones DML [Apartado d] y DDL [Apartado e]
        barra_inferior = ttk.Frame(self, padding=(12, 4, 12, 10))
        barra_inferior.pack(fill=tk.X)

        marco_dml = ttk.LabelFrame(
            barra_inferior, text=" [d] Manipulación de registros ", padding=(8, 6)
        )
        marco_dml.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        self.btn_insertar = ttk.Button(
            marco_dml,
            text="+ Insertar registro",
            command=self._dialogo_insertar,
            state=tk.DISABLED,
        )
        self.btn_insertar.pack(side=tk.LEFT, padx=3)

        self.btn_actualizar = ttk.Button(
            marco_dml,
            text="✎ Actualizar por filtro",
            command=self._dialogo_actualizar,
            state=tk.DISABLED,
        )
        self.btn_actualizar.pack(side=tk.LEFT, padx=3)

        self.btn_eliminar = ttk.Button(
            marco_dml,
            text="🗑 Eliminar registros",
            command=self._dialogo_eliminar,
            state=tk.DISABLED,
        )
        self.btn_eliminar.pack(side=tk.LEFT, padx=3)

        marco_ddl = ttk.LabelFrame(
            barra_inferior, text=" [e] Estructura / Campos ", padding=(8, 6)
        )
        marco_ddl.pack(side=tk.RIGHT, fill=tk.X, padx=(6, 0))

        self.btn_add_campo = ttk.Button(
            marco_ddl,
            text="+ Añadir campo",
            command=self._dialogo_agregar_campo,
            state=tk.DISABLED,
        )
        self.btn_add_campo.pack(side=tk.LEFT, padx=3)

        self.btn_del_campo = ttk.Button(
            marco_ddl,
            text="- Eliminar campo",
            command=self._dialogo_quitar_campo,
            state=tk.DISABLED,
        )
        self.btn_del_campo.pack(side=tk.LEFT, padx=3)

    # ==========================================================================
    # GESTIÓN DE ESTADO Y ACTUALIZACIÓN DE LA TABLA
    # ==========================================================================

    def _habilitar_controles(self, activo: bool) -> None:
        estado = tk.NORMAL if activo else tk.DISABLED
        for widget in (
            self.btn_guardar,
            self.btn_filtrar,
            self.btn_limpiar_filtro,
            self.btn_insertar,
            self.btn_actualizar,
            self.btn_eliminar,
            self.btn_add_campo,
            self.btn_del_campo,
        ):
            widget.configure(state=estado)

    def _refrescar_interfaz(self, mantener_filtro: bool = False) -> None:
        if self.ruta_actual is None:
            return

        if not mantener_filtro:
            self.vista_actual = list(self.registros)

        datos = info_fichero(self.ruta_actual, self.formato_actual, self.registros)
        campos = datos["campos"]
        marca = "  |  * Cambios sin guardar" if self.modificado else ""

        self.var_info_ruta.set(f"Ruta completa: {datos['ruta']}")
        self.var_info_resumen.set(
            f"Formato: {datos['formato']}  |  Registros en memoria: {datos['total_registros']}  |  "
            f"Mostrando: {len(self.vista_actual)}  |  Campos ({len(campos)}): {', '.join(campos)}{marca}"
        )

        campo_previo = self.combo_campo_filtro.get()
        self.combo_campo_filtro["values"] = campos
        if campo_previo in campos:
            self.combo_campo_filtro.set(campo_previo)
        elif campos:
            self.combo_campo_filtro.set(campos[0])
        else:
            self.combo_campo_filtro.set("")

        self.tree.delete(*self.tree.get_children())
        columnas_tabla = ["#", *campos]
        self.tree["columns"] = columnas_tabla

        self.tree.heading("#", text="#")
        self.tree.column("#", width=55, minwidth=45, anchor=tk.CENTER, stretch=False)

        for col in campos:
            self.tree.heading(
                col, text=col, command=lambda c=col: self._ordenar_por_columna(c)
            )
            self.tree.column(col, width=140, minwidth=90, anchor=tk.W)

        for idx, fila in enumerate(self.vista_actual, start=1):
            valores = [idx] + [
                "NULL" if fila.get(col) is None else str(fila.get(col))
                for col in campos
            ]
            self.tree.insert("", tk.END, values=valores)

    def _ordenar_por_columna(self, columna: str) -> None:
        asc = not self._orden_ascendente.get(columna, True)
        self._orden_ascendente[columna] = asc

        def clave_orden(fila: dict[str, Any]) -> tuple[int, Any]:
            val = fila.get(columna)
            if val is None:
                return (2, "")
            try:
                return (0, float(val))
            except (ValueError, TypeError):
                return (1, str(val).lower())

        self.vista_actual.sort(key=clave_orden, reverse=not asc)
        self._refrescar_interfaz(mantener_filtro=True)

    # ==========================================================================
    # ACCIONES DE CARGA, CONSULTA Y EXPORTACIÓN
    # ==========================================================================

    def _abrir_dialogo_archivo(self) -> None:
        ruta = filedialog.askopenfilename(
            title="Seleccionar fichero de datos",
            filetypes=[
                ("Todos los formatos soportados", "*.csv *.json *.xml"),
                ("Ficheros CSV", "*.csv"),
                ("Ficheros JSON", "*.json"),
                ("Ficheros XML", "*.xml"),
            ],
        )
        if ruta:
            self._cargar_desde_ruta(ruta)

    def _cargar_desde_ruta(self, ruta_archivo: str | Path) -> None:
        try:
            ruta, formato, registros, metadatos = cargar(ruta_archivo)
            self.ruta_actual = ruta
            self.formato_actual = formato
            self.registros = registros
            self.metadatos_actuales = metadatos
            self.modificado = False
            self._habilitar_controles(True)
            self._refrescar_interfaz(mantener_filtro=False)
        except ExcepcionManipulador as exc:
            messagebox.showerror("Error al cargar fichero", str(exc))

    def _aplicar_filtro(self) -> None:
        campo = self.combo_campo_filtro.get()
        operador = self.combo_operador.get()
        valor = _parsear_valor(self.entry_valor_filtro.get())
        if not campo:
            messagebox.showwarning("Filtro", "Selecciona un campo para filtrar.")
            return
        try:
            self.vista_actual = filtrar(self.registros, campo, valor, operador)
            self._refrescar_interfaz(mantener_filtro=True)
        except ExcepcionManipulador as exc:
            messagebox.showerror("Error en filtro", str(exc))

    def _restaurar_vista(self) -> None:
        self.entry_valor_filtro.delete(0, tk.END)
        self._refrescar_interfaz(mantener_filtro=False)

    def _mostrar_detalle_fila(self, _event: tk.Event) -> None:
        seleccion = self.tree.selection()
        if not seleccion:
            return
        valores = self.tree.item(seleccion[0], "values")
        if not valores:
            return
        indice = int(valores[0]) - 1
        if not (0 <= indice < len(self.vista_actual)):
            return

        registro = self.vista_actual[indice]
        ventana = tk.Toplevel(self)
        ventana.title(f"Detalle del registro #{indice + 1}")
        ventana.geometry("540x400")
        ventana.transient(self)

        texto = tk.Text(ventana, wrap=tk.WORD, font=("Consolas", 10), padx=12, pady=12)
        texto.pack(fill=tk.BOTH, expand=True)
        for k, v in registro.items():
            texto.insert(tk.END, f"{k}:\n  {v}\n\n")
        texto.configure(state=tk.DISABLED)

    def _guardar_dialogo_archivo(self) -> None:
        if self.ruta_actual is None:
            return
        sugerido = f"{self.ruta_actual.stem}_salida.{self.formato_actual}"
        destino = filedialog.asksaveasfilename(
            title="Guardar / Exportar datos",
            initialdir=str(self.ruta_actual.parent),
            initialfile=sugerido,
            defaultextension=f".{self.formato_actual}",
            filetypes=[
                ("Fichero CSV", "*.csv"),
                ("Fichero JSON", "*.json"),
                ("Fichero XML", "*.xml"),
            ],
        )
        if not destino:
            return

        try:
            ruta_guardada = guardar(
                destino, self.registros, self.formato_actual, self.metadatos_actuales
            )
            self.modificado = False
            self._refrescar_interfaz(mantener_filtro=True)
            messagebox.showinfo(
                "Exportación completada", f"Archivo guardado en:\n{ruta_guardada}"
            )
        except ExcepcionManipulador as exc:
            messagebox.showerror("Error al guardar", str(exc))

    # ==========================================================================
    # DIÁLOGOS DE MANIPULACIÓN (DML) Y ESQUEMA (DDL)
    # ==========================================================================

    def _dialogo_insertar(self) -> None:
        campos = obtener_campos(self.registros)
        if not campos:
            messagebox.showwarning(
                "Esquema vacío",
                "Añade primero al menos un campo antes de insertar registros.",
            )
            return

        dlg = tk.Toplevel(self)
        dlg.title("Insertar nuevo registro")
        dlg.geometry("460x420")
        dlg.transient(self)
        dlg.grab_set()

        contenedor = ttk.Frame(dlg, padding=14)
        contenedor.pack(fill=tk.BOTH, expand=True)
        ttk.Label(
            contenedor,
            text="Introduce los valores del nuevo registro (usa 'None' para valores nulos):",
            wraplength=420,
        ).pack(anchor=tk.W, pady=(0, 10))

        entradas: dict[str, ttk.Entry] = {}
        for campo in campos:
            fila_frm = ttk.Frame(contenedor)
            fila_frm.pack(fill=tk.X, pady=3)
            ttk.Label(fila_frm, text=f"{campo}:", width=18).pack(side=tk.LEFT)
            ent = ttk.Entry(fila_frm)
            ent.pack(side=tk.LEFT, fill=tk.X, expand=True)
            entradas[campo] = ent

        def confirmar_insercion() -> None:
            nuevo = {c: _parsear_valor(ent.get()) for c, ent in entradas.items()}
            insertar(self.registros, nuevo)
            self.modificado = True
            self._refrescar_interfaz(mantener_filtro=False)
            dlg.destroy()

        ttk.Button(
            contenedor, text="Guardar registro", command=confirmar_insercion
        ).pack(pady=(14, 0))

    def _dialogo_actualizar(self) -> None:
        campos = obtener_campos(self.registros)
        dlg = tk.Toplevel(self)
        dlg.title("Actualizar registros por filtro")
        dlg.geometry("460x320")
        dlg.transient(self)
        dlg.grab_set()

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frm, text="1. Condición de selección", font=("Segoe UI", 9, "bold")
        ).pack(anchor=tk.W)
        cb_filtro = ttk.Combobox(frm, state="readonly", values=campos)
        if campos:
            cb_filtro.set(campos[0])
        cb_filtro.pack(fill=tk.X, pady=4)

        cb_op = ttk.Combobox(frm, state="readonly", values=list(OPERADORES_VALIDOS))
        cb_op.set("==")
        cb_op.pack(fill=tk.X, pady=4)

        ent_val_filtro = ttk.Entry(frm)
        ent_val_filtro.pack(fill=tk.X, pady=4)

        ttk.Label(
            frm, text="2. Campo a modificar y nuevo valor", font=("Segoe UI", 9, "bold")
        ).pack(anchor=tk.W, pady=(10, 0))
        cb_destino = ttk.Combobox(frm, state="readonly", values=campos)
        if campos:
            cb_destino.set(campos[0])
        cb_destino.pack(fill=tk.X, pady=4)

        ent_nuevo_val = ttk.Entry(frm)
        ent_nuevo_val.pack(fill=tk.X, pady=4)

        def ejecutar_actualizacion() -> None:
            try:
                n = actualizar(
                    self.registros,
                    cb_filtro.get(),
                    _parsear_valor(ent_val_filtro.get()),
                    cb_destino.get(),
                    _parsear_valor(ent_nuevo_val.get()),
                    cb_op.get(),
                )
                if n > 0:
                    self.modificado = True
                self._refrescar_interfaz(mantener_filtro=False)
                dlg.destroy()
                messagebox.showinfo(
                    "Actualización completada", f"Se actualizaron {n} registro(s)."
                )
            except ExcepcionManipulador as exc:
                messagebox.showerror("Error al actualizar", str(exc))

        ttk.Button(
            frm, text="Aplicar actualización", command=ejecutar_actualizacion
        ).pack(pady=(12, 0))

    def _dialogo_eliminar(self) -> None:
        campos = obtener_campos(self.registros)
        dlg = tk.Toplevel(self)
        dlg.title("Eliminar registros por filtro")
        dlg.geometry("420x230")
        dlg.transient(self)
        dlg.grab_set()

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="Campo de filtro:").pack(anchor=tk.W)
        cb_campo = ttk.Combobox(frm, state="readonly", values=campos)
        if campos:
            cb_campo.set(campos[0])
        cb_campo.pack(fill=tk.X, pady=4)

        cb_op = ttk.Combobox(frm, state="readonly", values=list(OPERADORES_VALIDOS))
        cb_op.set("==")
        cb_op.pack(fill=tk.X, pady=4)

        ttk.Label(frm, text="Valor:").pack(anchor=tk.W)
        ent_val = ttk.Entry(frm)
        ent_val.pack(fill=tk.X, pady=4)

        def ejecutar_borrado() -> None:
            try:
                campo = cb_campo.get()
                op = cb_op.get()
                val = _parsear_valor(ent_val.get())
                coinciden = len(filtrar(self.registros, campo, val, op))
                if coinciden == 0:
                    messagebox.showinfo(
                        "Sin coincidencias", "Ningún registro cumple el filtro."
                    )
                    return
                if messagebox.askyesno(
                    "Confirmar eliminación",
                    f"Se eliminarán {coinciden} registro(s) en memoria. ¿Continuar?",
                ):
                    borrados = eliminar(self.registros, campo, val, op)
                    self.modificado = True
                    self._refrescar_interfaz(mantener_filtro=False)
                    dlg.destroy()
                    messagebox.showinfo(
                        "Eliminación completada", f"Eliminados {borrados} registro(s)."
                    )
            except ExcepcionManipulador as exc:
                messagebox.showerror("Error al eliminar", str(exc))

        ttk.Button(
            frm, text="Eliminar registros coincidentes", command=ejecutar_borrado
        ).pack(pady=(12, 0))

    def _dialogo_agregar_campo(self) -> None:
        dlg = tk.Toplevel(self)
        dlg.title("Añadir nuevo campo al esquema")
        dlg.geometry("380x190")
        dlg.transient(self)
        dlg.grab_set()

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="Nombre del nuevo campo:").pack(anchor=tk.W)
        ent_nombre = ttk.Entry(frm)
        ent_nombre.pack(fill=tk.X, pady=4)

        ttk.Label(frm, text="Valor por defecto:").pack(anchor=tk.W)
        ent_defecto = ttk.Entry(frm)
        ent_defecto.pack(fill=tk.X, pady=4)

        def confirmar_campo() -> None:
            try:
                agregar_campo(
                    self.registros, ent_nombre.get(), _parsear_valor(ent_defecto.get())
                )
                self.modificado = True
                self._refrescar_interfaz(mantener_filtro=True)
                dlg.destroy()
            except ExcepcionManipulador as exc:
                messagebox.showerror("Error al añadir campo", str(exc))

        ttk.Button(frm, text="Añadir campo", command=confirmar_campo).pack(pady=(12, 0))

    def _dialogo_quitar_campo(self) -> None:
        campos = obtener_campos(self.registros)
        if not campos:
            return

        dlg = tk.Toplevel(self)
        dlg.title("Eliminar campo del esquema")
        dlg.geometry("360x150")
        dlg.transient(self)
        dlg.grab_set()

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="Selecciona el campo a suprimir:").pack(anchor=tk.W)
        cb_campo = ttk.Combobox(frm, state="readonly", values=campos)
        cb_campo.set(campos[0])
        cb_campo.pack(fill=tk.X, pady=6)

        def confirmar_borrado_campo() -> None:
            campo = cb_campo.get()
            if messagebox.askyesno(
                "Confirmar", f"¿Suprimir el campo '{campo}' de todos los registros?"
            ):
                quitar_campo(self.registros, campo)
                self.modificado = True
                self._refrescar_interfaz(mantener_filtro=True)
                dlg.destroy()

        ttk.Button(frm, text="Suprimir campo", command=confirmar_borrado_campo).pack(
            pady=(8, 0)
        )

    def _ejecutar_pruebas_gui(self) -> None:
        buffer = io.StringIO()
        try:
            with contextlib.redirect_stdout(buffer):
                ejecutar_pruebas_aceptacion()
            messagebox.showinfo("Pruebas de aceptación (assert)", buffer.getvalue())
        except (ExcepcionManipulador, AssertionError) as exc:
            messagebox.showerror("Fallo en pruebas", str(exc))


def ejecutar_gui() -> None:
    """Inicia el bucle principal de la interfaz gráfica."""
    app = AplicacionGUI()
    app.mainloop()
