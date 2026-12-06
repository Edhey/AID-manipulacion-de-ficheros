"""
Módulo: interfaz_gui.py
Descripción: Interfaz gráfica de escritorio desarrollada con Tkinter (biblioteca estándar)
             para explorar, filtrar, manipular y exportar ficheros CSV, JSON y XML.
Práctica 1 - Adquisición e Integración de Datos (ULL).
"""

import contextlib
import io
import sys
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

_TITULO_BASE = "Práctica 1 · Explorador y Manipulador de Datos (CSV / JSON / XML)"


def _parsear_valor(texto: str) -> Any:
    """Convierte 'None' o 'null' en None; conserva el resto como cadena."""
    if texto.strip().lower() in {"none", "null"}:
        return None
    return texto


def _fuentes_plataforma() -> tuple[str, str]:
    """Devuelve (fuente_ui, fuente_mono) adecuadas al sistema operativo."""
    if sys.platform == "win32":
        return ("Segoe UI", "Consolas")
    if sys.platform == "darwin":
        return ("Helvetica", "Menlo")
    return ("DejaVu Sans", "DejaVu Sans Mono")


class AplicacionGUI(tk.Tk):
    """Ventana principal de la aplicación gráfica para la Práctica 1."""

    def __init__(self) -> None:
        super().__init__()
        self._fuente_ui, self._fuente_mono = _fuentes_plataforma()

        self.title(_TITULO_BASE)
        self.geometry("1160x720")
        self.minsize(940, 580)

        self.ruta_actual: Path | None = None
        self.formato_actual: str = ""
        self.registros: list[dict[str, Any]] = []
        self.vista_actual: list[dict[str, Any]] = []
        self.metadatos_actuales: dict[str, str] = {}
        self.modificado: bool = False
        self.filtro_activo: tuple[str, str, Any] | None = None
        self._orden_columna: str | None = None
        self._orden_ascendente: bool = True

        self._configurar_estilos()
        self._construir_interfaz()
        self._configurar_atajos()
        self.protocol("WM_DELETE_WINDOW", self._confirmar_salida)

    def _configurar_estilos(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Info.TLabel", font=(self._fuente_ui, 9))
        style.configure("FiltroActivo.TLabel", font=(self._fuente_ui, 9, "bold"), foreground="#1a5fb4")
        style.configure("Accion.TButton", padding=(10, 5))
        style.configure("Treeview", rowheight=26, font=(self._fuente_ui, 9))
        style.configure("Treeview.Heading", font=(self._fuente_ui, 9, "bold"))
        style.configure("Estado.TLabel", font=(self._fuente_ui, 9), padding=(8, 4))

    def _configurar_atajos(self) -> None:
        self.bind("<Control-o>", lambda _e: self._abrir_dialogo_archivo())
        self.bind("<Control-s>", lambda _e: self._guardar_dialogo_archivo())
        self.bind("<Control-n>", lambda _e: self._atajo_insertar())
        self.bind("<Control-f>", lambda _e: self.entry_valor_filtro.focus_set())

    def _atajo_insertar(self) -> None:
        if self.ruta_actual is not None:
            self._dialogo_insertar()

    def _construir_interfaz(self) -> None:
        # 1. Barra superior: Carga rápida, Abrir y Guardar
        barra_archivo = ttk.Frame(self, padding=(12, 10, 12, 6))
        barra_archivo.pack(fill=tk.X)

        ttk.Button(
            barra_archivo,
            text="Abrir fichero... (Ctrl+O)",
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
            text="Pruebas (assert)",
            style="Accion.TButton",
            command=self._ejecutar_pruebas_gui,
        ).pack(side=tk.RIGHT, padx=(6, 0))

        self.btn_guardar = ttk.Button(
            barra_archivo,
            text="Guardar / Exportar... (Ctrl+S)",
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

        fila_filtro = ttk.Frame(marco_filtro)
        fila_filtro.pack(fill=tk.X)

        ttk.Label(fila_filtro, text="Campo:").pack(side=tk.LEFT, padx=(0, 4))
        self.combo_campo_filtro = ttk.Combobox(fila_filtro, state="readonly", width=20)
        self.combo_campo_filtro.pack(side=tk.LEFT, padx=(0, 10))

        ttk.Label(fila_filtro, text="Operador:").pack(side=tk.LEFT, padx=(0, 4))
        self.combo_operador = ttk.Combobox(
            fila_filtro, state="readonly", values=list(OPERADORES_VALIDOS), width=10
        )
        self.combo_operador.set("==")
        self.combo_operador.pack(side=tk.LEFT, padx=(0, 10))

        ttk.Label(fila_filtro, text="Valor (usa 'None' para nulos):").pack(
            side=tk.LEFT, padx=(0, 4)
        )
        self.entry_valor_filtro = ttk.Entry(fila_filtro, width=24)
        self.entry_valor_filtro.pack(side=tk.LEFT, padx=(0, 10))
        self.entry_valor_filtro.bind("<Return>", lambda _e: self._aplicar_filtro())

        self.btn_filtrar = ttk.Button(
            fila_filtro,
            text="Aplicar filtro",
            command=self._aplicar_filtro,
            state=tk.DISABLED,
        )
        self.btn_filtrar.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_limpiar_filtro = ttk.Button(
            fila_filtro,
            text="Mostrar todos",
            command=self._restaurar_vista,
            state=tk.DISABLED,
        )
        self.btn_limpiar_filtro.pack(side=tk.LEFT)

        self.var_filtro_estado = tk.StringVar(value="")
        ttk.Label(
            marco_filtro,
            textvariable=self.var_filtro_estado,
            style="FiltroActivo.TLabel",
        ).pack(anchor=tk.W, pady=(4, 0))

        # 4. Tabla principal [Apartado b]
        marco_tabla = ttk.LabelFrame(
            self,
            text=" [b] Registros en memoria (doble clic para ver/editar · clic derecho para opciones) ",
            padding=6,
        )
        marco_tabla.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)

        self.tree = ttk.Treeview(marco_tabla, show="headings", selectmode="extended")
        self.tree.tag_configure("par", background="#ffffff")
        self.tree.tag_configure("impar", background="#f3f6fa")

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
        self.tree.bind("<Button-3>", self._mostrar_menu_contextual)

        self.menu_contextual = tk.Menu(self, tearoff=0)
        self.menu_contextual.add_command(
            label="Ver / Editar registro", command=self._editar_fila_seleccionada
        )
        self.menu_contextual.add_command(
            label="Eliminar registro(s) seleccionado(s)",
            command=self._eliminar_filas_seleccionadas,
        )

        # 5. Panel inferior de operaciones DML [Apartado d] y DDL [Apartado e]
        barra_inferior = ttk.Frame(self, padding=(12, 4, 12, 6))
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
            text="Actualizar por filtro",
            command=self._dialogo_actualizar,
            state=tk.DISABLED,
        )
        self.btn_actualizar.pack(side=tk.LEFT, padx=3)

        self.btn_eliminar = ttk.Button(
            marco_dml,
            text="Eliminar por filtro",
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

        # 6. Barra de estado
        self.var_estado = tk.StringVar(
            value="Listo. Abre un fichero CSV, JSON o XML para comenzar."
        )
        barra_estado = ttk.Label(
            self,
            textvariable=self.var_estado,
            style="Estado.TLabel",
            relief=tk.SUNKEN,
            anchor=tk.W,
        )
        barra_estado.pack(fill=tk.X, side=tk.BOTTOM)

    # ==========================================================================
    # GESTIÓN DE ESTADO Y ACTUALIZACIÓN DE LA TABLA
    # ==========================================================================

    def _actualizar_titulo(self) -> None:
        if self.ruta_actual is None:
            self.title(_TITULO_BASE)
        else:
            asterisco = "*" if self.modificado else ""
            self.title(f"{self.ruta_actual.name}{asterisco} — {_TITULO_BASE}")

    def _establecer_estado(self, mensaje: str) -> None:
        self.var_estado.set(mensaje)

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

    def _recalcular_vista(self, mantener_filtro: bool) -> None:
        if not mantener_filtro or self.filtro_activo is None:
            self.filtro_activo = None
            self.entry_valor_filtro.delete(0, tk.END)
            self.vista_actual = list(self.registros)
            self.var_filtro_estado.set("")
            return

        campo, op, val = self.filtro_activo
        campos_actuales = obtener_campos(self.registros)
        if campo not in campos_actuales:
            self.filtro_activo = None
            self.entry_valor_filtro.delete(0, tk.END)
            self.vista_actual = list(self.registros)
            self.var_filtro_estado.set("")
            return

        self.vista_actual = filtrar(self.registros, campo, val, op)
        self.var_filtro_estado.set(
            f"Filtro activo: {campo} {op} {val!r}  ({len(self.vista_actual)} de {len(self.registros)} registros)"
        )

    def _aplicar_orden_actual(self) -> None:
        if self._orden_columna is None:
            return
        columna = self._orden_columna
        if columna not in obtener_campos(self.registros):
            self._orden_columna = None
            return

        def clave_orden(fila: dict[str, Any]) -> tuple[int, Any]:
            val = fila.get(columna)
            if val is None:
                return (2, "")
            if not isinstance(val, bool):
                try:
                    return (0, float(val))
                except (ValueError, TypeError):
                    pass
            return (1, str(val).lower())

        self.vista_actual.sort(key=clave_orden, reverse=not self._orden_ascendente)

    def _refrescar_interfaz(self, mantener_filtro: bool = False) -> None:
        if self.ruta_actual is None:
            return

        self._recalcular_vista(mantener_filtro)
        self._aplicar_orden_actual()
        self._actualizar_titulo()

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

        muestra = self.vista_actual[:50]
        for col in campos:
            indicador = ""
            if self._orden_columna == col:
                indicador = " ▲" if self._orden_ascendente else " ▼"
            self.tree.heading(
                col,
                text=f"{col}{indicador}",
                command=lambda c=col: self._ordenar_por_columna(c),
            )
            max_chars = max(
                [len(col) + 2]
                + [
                    len("NULL" if fila.get(col) is None else str(fila.get(col)))
                    for fila in muestra
                ]
            )
            ancho = max(90, min(280, max_chars * 8 + 20))
            self.tree.column(col, width=ancho, minwidth=80, anchor=tk.W)

        for idx, fila in enumerate(self.vista_actual, start=1):
            valores = [idx] + [
                "NULL" if fila.get(col) is None else str(fila.get(col))
                for col in campos
            ]
            tag = "par" if idx % 2 == 0 else "impar"
            self.tree.insert("", tk.END, values=valores, tags=(tag,))

    def _ordenar_por_columna(self, columna: str) -> None:
        if self._orden_columna == columna:
            self._orden_ascendente = not self._orden_ascendente
        else:
            self._orden_columna = columna
            self._orden_ascendente = True
        self._refrescar_interfaz(mantener_filtro=True)

    # ==========================================================================
    # ACCIONES DE CARGA, CONSULTA Y EXPORTACIÓN
    # ==========================================================================

    def _confirmar_descartar_cambios(self) -> bool:
        if not self.modificado:
            return True
        return messagebox.askyesno(
            "Cambios sin guardar",
            "Hay cambios sin guardar en el fichero actual. ¿Deseas descartarlos y continuar?",
        )

    def _confirmar_salida(self) -> None:
        if self._confirmar_descartar_cambios():
            self.destroy()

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
        if not self._confirmar_descartar_cambios():
            return
        try:
            ruta, formato, registros, metadatos = cargar(ruta_archivo)
            self.ruta_actual = ruta
            self.formato_actual = formato
            self.registros = registros
            self.metadatos_actuales = metadatos
            self.modificado = False
            self.filtro_activo = None
            self._orden_columna = None
            self._orden_ascendente = True
            self._habilitar_controles(True)
            self._refrescar_interfaz(mantener_filtro=False)
            self._establecer_estado(
                f"Cargado '{ruta.name}' ({len(registros)} registros, formato {formato.upper()})."
            )
        except (ExcepcionManipulador, OSError) as exc:
            messagebox.showerror("Error al cargar fichero", str(exc))

    def _aplicar_filtro(self) -> None:
        campo = self.combo_campo_filtro.get()
        operador = self.combo_operador.get()
        valor = _parsear_valor(self.entry_valor_filtro.get())
        if not campo:
            messagebox.showwarning("Filtro", "Selecciona un campo para filtrar.")
            return
        try:
            coincidencias = filtrar(self.registros, campo, valor, operador)
            self.filtro_activo = (campo, operador, valor)
            self.vista_actual = coincidencias
            self._refrescar_interfaz(mantener_filtro=True)
            self._establecer_estado(
                f"Filtro aplicado: {campo} {operador} {valor!r} -> {len(coincidencias)} coincidencia(s)."
            )
        except ExcepcionManipulador as exc:
            messagebox.showerror("Error en filtro", str(exc))

    def _restaurar_vista(self) -> None:
        self._refrescar_interfaz(mantener_filtro=False)
        self._establecer_estado(
            f"Filtro limpiado. Mostrando todos los registros ({len(self.registros)})."
        )

    def _obtener_indices_seleccionados(self) -> list[int]:
        indices: list[int] = []
        for item_id in self.tree.selection():
            valores = self.tree.item(item_id, "values")
            if valores:
                idx = int(valores[0]) - 1
                if 0 <= idx < len(self.vista_actual):
                    indices.append(idx)
        return indices

    def _mostrar_menu_contextual(self, event: tk.Event) -> None:
        fila_id = self.tree.identify_row(event.y)
        if not fila_id:
            return
        if fila_id not in self.tree.selection():
            self.tree.selection_set(fila_id)
        self.menu_contextual.tk_popup(event.x_root, event.y_root)

    def _mostrar_detalle_fila(self, event: tk.Event) -> None:
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        self._editar_fila_seleccionada()

    def _editar_fila_seleccionada(self) -> None:
        indices = self._obtener_indices_seleccionados()
        if not indices:
            return
        indice = indices[0]
        registro = self.vista_actual[indice]
        campos = obtener_campos(self.registros)

        dlg = tk.Toplevel(self)
        dlg.title(f"Detalle / Edición del registro #{indice + 1}")
        dlg.geometry("540x460")
        dlg.transient(self)
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        marco_sup = ttk.Frame(dlg, padding=(12, 10, 12, 4))
        marco_sup.pack(fill=tk.X)
        ttk.Label(
            marco_sup,
            text="Inspecciona o edita los valores del registro (usa 'None' para valores nulos):",
            font=(self._fuente_ui, 9, "bold"),
        ).pack(anchor=tk.W)

        canvas = tk.Canvas(dlg, highlightthickness=0)
        scrollbar = ttk.Scrollbar(dlg, orient=tk.VERTICAL, command=canvas.yview)
        contenedor = ttk.Frame(canvas, padding=(12, 6))
        contenedor.bind(
            "<Configure>",
            lambda _e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=contenedor, anchor=tk.NW)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        widgets_campo: dict[str, tk.Text | ttk.Entry] = {}
        for campo in campos:
            valor_actual = registro.get(campo)
            texto_val = "None" if valor_actual is None else str(valor_actual)
            es_largo = len(texto_val) > 60 or "\n" in texto_val

            fila_frm = ttk.Frame(contenedor)
            fila_frm.pack(fill=tk.X, pady=4)
            ttk.Label(fila_frm, text=f"{campo}:", width=18, anchor=tk.NW).pack(
                side=tk.LEFT, padx=(0, 6)
            )
            if es_largo:
                txt = tk.Text(
                    fila_frm, height=4, width=42, wrap=tk.WORD, font=(self._fuente_mono, 9)
                )
                txt.insert("1.0", texto_val)
                txt.pack(side=tk.LEFT, fill=tk.X, expand=True)
                widgets_campo[campo] = txt
            else:
                ent = ttk.Entry(fila_frm, width=44)
                ent.insert(0, texto_val)
                ent.pack(side=tk.LEFT, fill=tk.X, expand=True)
                widgets_campo[campo] = ent

        barra_btn = ttk.Frame(dlg, padding=(12, 8))
        barra_btn.pack(fill=tk.X, side=tk.BOTTOM)

        def guardar_cambios_fila() -> None:
            cambios = False
            for campo, widget in widgets_campo.items():
                if isinstance(widget, tk.Text):
                    crudo = widget.get("1.0", "end-1c")
                else:
                    crudo = widget.get()
                nuevo_val = _parsear_valor(crudo)
                if registro.get(campo) != nuevo_val or (
                    campo not in registro and nuevo_val is not None
                ):
                    registro[campo] = nuevo_val
                    cambios = True
            if cambios:
                self.modificado = True
                self._refrescar_interfaz(mantener_filtro=True)
                self._establecer_estado(f"Registro #{indice + 1} actualizado.")
            dlg.destroy()

        ttk.Button(barra_btn, text="Cancelar", command=dlg.destroy).pack(
            side=tk.RIGHT, padx=(6, 0)
        )
        ttk.Button(
            barra_btn, text="Guardar cambios", command=guardar_cambios_fila
        ).pack(side=tk.RIGHT)

    def _eliminar_filas_seleccionadas(self) -> None:
        indices = self._obtener_indices_seleccionados()
        if not indices:
            return
        if not messagebox.askyesno(
            "Confirmar eliminación",
            f"¿Eliminar los {len(indices)} registro(s) seleccionado(s) en memoria?",
        ):
            return
        ids_a_borrar = {id(self.vista_actual[i]) for i in indices}
        antes = len(self.registros)
        self.registros[:] = [r for r in self.registros if id(r) not in ids_a_borrar]
        borrados = antes - len(self.registros)
        if borrados > 0:
            self.modificado = True
            self._refrescar_interfaz(mantener_filtro=True)
            self._establecer_estado(
                f"Eliminado(s) {borrados} registro(s) seleccionado(s)."
            )

    def _guardar_dialogo_archivo(self) -> None:
        if self.ruta_actual is None:
            return

        tipos_por_formato = {
            "csv": ("Fichero CSV", "*.csv"),
            "json": ("Fichero JSON", "*.json"),
            "xml": ("Fichero XML", "*.xml"),
        }
        orden_formatos = [self.formato_actual] + [
            f for f in ("csv", "json", "xml") if f != self.formato_actual
        ]
        filetypes = [tipos_por_formato[f] for f in orden_formatos if f in tipos_por_formato]

        sugerido = f"{self.ruta_actual.stem}_salida.{self.formato_actual}"
        destino = filedialog.asksaveasfilename(
            title="Guardar / Exportar datos en memoria",
            initialdir=str(self.ruta_actual.parent),
            initialfile=sugerido,
            defaultextension=f".{self.formato_actual}",
            filetypes=filetypes,
        )
        if not destino:
            return

        destino_path = Path(destino).expanduser().resolve()
        if destino_path == self.ruta_actual.resolve() and not messagebox.askyesno(
            "Sobrescribir fichero original",
            "Vas a sobrescribir el fichero original cargado. ¿Deseas continuar?",
        ):
            return

        try:
            ruta_guardada = guardar(
                destino_path, self.registros, self.formato_actual, self.metadatos_actuales
            )
            self.modificado = False
            self._refrescar_interfaz(mantener_filtro=True)
            self._establecer_estado(f"Exportado correctamente en: {ruta_guardada}")
            messagebox.showinfo(
                "Exportación completada",
                f"Se guardaron {len(self.registros)} registro(s) en:\n{ruta_guardada}",
            )
        except (ExcepcionManipulador, OSError) as exc:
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
        dlg.geometry("480x440")
        dlg.transient(self)
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        cabecera = ttk.Frame(dlg, padding=(14, 12, 14, 6))
        cabecera.pack(fill=tk.X)
        ttk.Label(
            cabecera,
            text="Introduce los valores del nuevo registro (usa 'None' para valores nulos):",
            wraplength=440,
        ).pack(anchor=tk.W)

        marco_scroll = ttk.Frame(dlg)
        marco_scroll.pack(fill=tk.BOTH, expand=True, padx=14, pady=4)

        canvas = tk.Canvas(marco_scroll, highlightthickness=0)
        scrollbar = ttk.Scrollbar(marco_scroll, orient=tk.VERTICAL, command=canvas.yview)
        contenedor = ttk.Frame(canvas)
        contenedor.bind(
            "<Configure>",
            lambda _e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=contenedor, anchor=tk.NW)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        entradas: dict[str, ttk.Entry] = {}
        primer_entry: ttk.Entry | None = None
        for campo in campos:
            fila_frm = ttk.Frame(contenedor)
            fila_frm.pack(fill=tk.X, pady=3)
            ttk.Label(fila_frm, text=f"{campo}:", width=18).pack(side=tk.LEFT)
            ent = ttk.Entry(fila_frm, width=32)
            ent.pack(side=tk.LEFT, fill=tk.X, expand=True)
            entradas[campo] = ent
            if primer_entry is None:
                primer_entry = ent

        def confirmar_insercion(_event: tk.Event | None = None) -> None:
            nuevo = {c: _parsear_valor(ent.get()) for c, ent in entradas.items()}
            insertar(self.registros, nuevo)
            self.modificado = True
            self._refrescar_interfaz(mantener_filtro=False)
            self._establecer_estado(
                f"Nuevo registro insertado. Total en memoria: {len(self.registros)}."
            )
            dlg.destroy()

        dlg.bind("<Return>", confirmar_insercion)

        barra_btn = ttk.Frame(dlg, padding=(14, 8, 14, 12))
        barra_btn.pack(fill=tk.X)
        ttk.Button(barra_btn, text="Cancelar", command=dlg.destroy).pack(
            side=tk.RIGHT, padx=(6, 0)
        )
        ttk.Button(
            barra_btn, text="Guardar registro", command=confirmar_insercion
        ).pack(side=tk.RIGHT)

        if primer_entry is not None:
            primer_entry.focus_set()

    def _dialogo_actualizar(self) -> None:
        campos = obtener_campos(self.registros)
        if not campos:
            messagebox.showwarning(
                "Sin campos", "No hay campos disponibles para actualizar registros."
            )
            return

        dlg = tk.Toplevel(self)
        dlg.title("Actualizar registros por filtro")
        dlg.geometry("460x390")
        dlg.transient(self)
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frm, text="1. Condición de selección", font=(self._fuente_ui, 9, "bold")
        ).pack(anchor=tk.W)

        ttk.Label(frm, text="Campo de filtro:").pack(anchor=tk.W, pady=(4, 0))
        cb_filtro = ttk.Combobox(frm, state="readonly", values=campos)
        cb_filtro.set(campos[0])
        cb_filtro.pack(fill=tk.X, pady=(2, 4))

        ttk.Label(frm, text="Operador:").pack(anchor=tk.W)
        cb_op = ttk.Combobox(frm, state="readonly", values=list(OPERADORES_VALIDOS))
        cb_op.set("==")
        cb_op.pack(fill=tk.X, pady=(2, 4))

        ttk.Label(frm, text="Valor de filtro (usa 'None' para nulos):").pack(anchor=tk.W)
        ent_val_filtro = ttk.Entry(frm)
        ent_val_filtro.pack(fill=tk.X, pady=(2, 6))

        ttk.Label(
            frm,
            text="2. Campo a modificar y nuevo valor",
            font=(self._fuente_ui, 9, "bold"),
        ).pack(anchor=tk.W, pady=(8, 0))

        ttk.Label(frm, text="Campo destino:").pack(anchor=tk.W, pady=(4, 0))
        cb_destino = ttk.Combobox(frm, state="readonly", values=campos)
        cb_destino.set(campos[0])
        cb_destino.pack(fill=tk.X, pady=(2, 4))

        ttk.Label(frm, text="Nuevo valor (usa 'None' para nulos):").pack(anchor=tk.W)
        ent_nuevo_val = ttk.Entry(frm)
        ent_nuevo_val.pack(fill=tk.X, pady=(2, 8))

        def ejecutar_actualizacion(_event: tk.Event | None = None) -> None:
            try:
                campo_f = cb_filtro.get()
                op = cb_op.get()
                val_f = _parsear_valor(ent_val_filtro.get())
                campo_d = cb_destino.get()
                nuevo_v = _parsear_valor(ent_nuevo_val.get())

                coinciden = len(filtrar(self.registros, campo_f, val_f, op))
                if coinciden == 0:
                    messagebox.showinfo(
                        "Sin coincidencias", "Ningún registro cumple el filtro indicado."
                    )
                    return

                n = actualizar(self.registros, campo_f, val_f, campo_d, nuevo_v, op)
                if n > 0:
                    self.modificado = True
                self._refrescar_interfaz(mantener_filtro=False)
                self._establecer_estado(
                    f"Actualizados {n} registro(s): {campo_d} = {nuevo_v!r}."
                )
                dlg.destroy()
                messagebox.showinfo(
                    "Actualización completada", f"Se actualizaron {n} registro(s)."
                )
            except ExcepcionManipulador as exc:
                messagebox.showerror("Error al actualizar", str(exc))

        dlg.bind("<Return>", ejecutar_actualizacion)

        barra_btn = ttk.Frame(frm)
        barra_btn.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(barra_btn, text="Cancelar", command=dlg.destroy).pack(
            side=tk.RIGHT, padx=(6, 0)
        )
        ttk.Button(
            barra_btn, text="Aplicar actualización", command=ejecutar_actualizacion
        ).pack(side=tk.RIGHT)

        ent_val_filtro.focus_set()

    def _dialogo_eliminar(self) -> None:
        campos = obtener_campos(self.registros)
        if not campos:
            messagebox.showwarning(
                "Sin campos", "No hay campos disponibles para filtrar eliminaciones."
            )
            return

        dlg = tk.Toplevel(self)
        dlg.title("Eliminar registros por filtro")
        dlg.geometry("420x260")
        dlg.transient(self)
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="Campo de filtro:").pack(anchor=tk.W)
        cb_campo = ttk.Combobox(frm, state="readonly", values=campos)
        cb_campo.set(campos[0])
        cb_campo.pack(fill=tk.X, pady=(2, 6))

        ttk.Label(frm, text="Operador:").pack(anchor=tk.W)
        cb_op = ttk.Combobox(frm, state="readonly", values=list(OPERADORES_VALIDOS))
        cb_op.set("==")
        cb_op.pack(fill=tk.X, pady=(2, 6))

        ttk.Label(frm, text="Valor (usa 'None' para nulos):").pack(anchor=tk.W)
        ent_val = ttk.Entry(frm)
        ent_val.pack(fill=tk.X, pady=(2, 8))

        def ejecutar_borrado(_event: tk.Event | None = None) -> None:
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
                    self._establecer_estado(
                        f"Eliminados {borrados} registro(s). Restantes: {len(self.registros)}."
                    )
                    dlg.destroy()
                    messagebox.showinfo(
                        "Eliminación completada", f"Eliminados {borrados} registro(s)."
                    )
            except ExcepcionManipulador as exc:
                messagebox.showerror("Error al eliminar", str(exc))

        dlg.bind("<Return>", ejecutar_borrado)

        barra_btn = ttk.Frame(frm)
        barra_btn.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(barra_btn, text="Cancelar", command=dlg.destroy).pack(
            side=tk.RIGHT, padx=(6, 0)
        )
        ttk.Button(
            barra_btn, text="Eliminar registros coincidentes", command=ejecutar_borrado
        ).pack(side=tk.RIGHT)

        ent_val.focus_set()

    def _dialogo_agregar_campo(self) -> None:
        if not self.registros:
            messagebox.showwarning(
                "Sin registros",
                "No hay registros en memoria a los que añadir un nuevo campo.",
            )
            return

        dlg = tk.Toplevel(self)
        dlg.title("Añadir nuevo campo al esquema")
        dlg.geometry("400x210")
        dlg.transient(self)
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="Nombre del nuevo campo:").pack(anchor=tk.W)
        ent_nombre = ttk.Entry(frm)
        ent_nombre.pack(fill=tk.X, pady=(2, 8))

        ttk.Label(frm, text="Valor por defecto (usa 'None' para nulo):").pack(
            anchor=tk.W
        )
        ent_defecto = ttk.Entry(frm)
        ent_defecto.pack(fill=tk.X, pady=(2, 8))

        def confirmar_campo(_event: tk.Event | None = None) -> None:
            try:
                nombre = ent_nombre.get().strip()
                defecto = _parsear_valor(ent_defecto.get())
                añadidos = agregar_campo(self.registros, nombre, defecto)
                if añadidos > 0:
                    self.modificado = True
                self._refrescar_interfaz(mantener_filtro=True)
                self._establecer_estado(
                    f"Campo '{nombre}' incorporado en {añadidos} registro(s)."
                )
                dlg.destroy()
            except ExcepcionManipulador as exc:
                messagebox.showerror("Error al añadir campo", str(exc))

        dlg.bind("<Return>", confirmar_campo)

        barra_btn = ttk.Frame(frm)
        barra_btn.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(barra_btn, text="Cancelar", command=dlg.destroy).pack(
            side=tk.RIGHT, padx=(6, 0)
        )
        ttk.Button(barra_btn, text="Añadir campo", command=confirmar_campo).pack(
            side=tk.RIGHT
        )

        ent_nombre.focus_set()

    def _dialogo_quitar_campo(self) -> None:
        campos = obtener_campos(self.registros)
        if not campos:
            messagebox.showwarning(
                "Sin campos", "No hay campos disponibles para suprimir."
            )
            return

        dlg = tk.Toplevel(self)
        dlg.title("Eliminar campo del esquema")
        dlg.geometry("380x165")
        dlg.transient(self)
        dlg.grab_set()
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="Selecciona el campo a suprimir:").pack(anchor=tk.W)
        cb_campo = ttk.Combobox(frm, state="readonly", values=campos)
        cb_campo.set(campos[0])
        cb_campo.pack(fill=tk.X, pady=(4, 10))

        def confirmar_borrado_campo() -> None:
            campo = cb_campo.get()
            if messagebox.askyesno(
                "Confirmar", f"¿Suprimir el campo '{campo}' de todos los registros?"
            ):
                eliminados = quitar_campo(self.registros, campo)
                if eliminados > 0:
                    self.modificado = True
                self._refrescar_interfaz(mantener_filtro=True)
                self._establecer_estado(
                    f"Campo '{campo}' suprimido de {eliminados} registro(s)."
                )
                dlg.destroy()

        barra_btn = ttk.Frame(frm)
        barra_btn.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(barra_btn, text="Cancelar", command=dlg.destroy).pack(
            side=tk.RIGHT, padx=(6, 0)
        )
        ttk.Button(
            barra_btn, text="Suprimir campo", command=confirmar_borrado_campo
        ).pack(side=tk.RIGHT)

    def _ejecutar_pruebas_gui(self) -> None:
        buffer = io.StringIO()
        exito = True
        try:
            with contextlib.redirect_stdout(buffer):
                ejecutar_pruebas_aceptacion()
            salida = buffer.getvalue()
        except (ExcepcionManipulador, AssertionError, OSError) as exc:
            exito = False
            salida = f"{buffer.getvalue()}\n[ERROR] {exc}"

        dlg = tk.Toplevel(self)
        dlg.title("Resultado de pruebas de aceptación (assert)")
        dlg.geometry("620x300")
        dlg.transient(self)
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        texto = tk.Text(
            dlg, wrap=tk.WORD, font=(self._fuente_mono, 9), padx=12, pady=12
        )
        texto.pack(fill=tk.BOTH, expand=True)
        texto.insert("1.0", salida.strip())
        texto.configure(state=tk.DISABLED)

        ttk.Button(dlg, text="Cerrar", command=dlg.destroy).pack(pady=8)
        self._establecer_estado(
            "Pruebas de aceptación superadas." if exito else "Fallo en las pruebas de aceptación."
        )


def ejecutar_gui() -> None:
    """Inicia el bucle principal de la interfaz gráfica."""
    app = AplicacionGUI()
    app.mainloop()
