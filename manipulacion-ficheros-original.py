import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, ClassVar
from xml.dom import minidom


class DataExplorer:
    """Carga, explora, transforma y exporta ficheros CSV, JSON y XML en memoria."""

    SUPPORTED_FORMATS: ClassVar[set[str]] = {"csv", "json", "xml"}

    def __init__(self) -> None:
        self.filepath: Path | None = None
        self.source_format: str | None = None
        self.records: list[dict[str, Any]] = []
        self.fields: list[str] = []
        self.xml_root_tag: str = "collection"
        self.xml_item_tag: str = "record"

    def load_file(self, path_str: str) -> None:
        path = Path(path_str).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"No se encontró el fichero: {path}")

        ext = path.suffix.lower().lstrip(".")
        if ext not in self.SUPPORTED_FORMATS:
            raise ValueError(f"Formato no soportado: '.{ext}'. Use csv, json o xml.")

        self.filepath = path
        self.source_format = ext
        self.records = []
        self.fields = []
        self.xml_root_tag = "collection"
        self.xml_item_tag = "record"

        if ext == "csv":
            self._load_csv(path)
        elif ext == "json":
            self._load_json(path)
        elif ext == "xml":
            self._load_xml(path)

    def _load_csv(self, path: Path) -> None:
        with open(path, mode="r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            self.fields = list(reader.fieldnames or [])
            for row in reader:
                self.records.append({k: self._auto_cast(v) for k, v in row.items()})

    def _load_json(self, path: Path) -> None:
        with open(path, mode="r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, dict):
            for val in data.values():
                if isinstance(val, list):
                    data = val
                    break
            else:
                data = [data]

        if not isinstance(data, list):
            raise TypeError("El fichero JSON debe contener una lista de registros.")

        field_order: list[str] = []
        for item in data:
            if isinstance(item, dict):
                for key in item:
                    if key not in field_order:
                        field_order.append(key)

        self.fields = field_order
        for item in data:
            if isinstance(item, dict):
                self.records.append(
                    {field: item.get(field, None) for field in self.fields}
                )

    def _load_xml(self, path: Path) -> None:
        tree = ET.parse(path)
        root = tree.getroot()
        self.xml_root_tag = root.tag

        children = list(root)
        if children:
            self.xml_item_tag = children[0].tag

        field_order: list[str] = []
        parsed_records: list[dict[str, Any]] = []

        for elem in children:
            rec: dict[str, Any] = {}
            # Atributos del elemento principal (ej. favorite, title en <movie>)
            for attr_k, attr_v in elem.attrib.items():
                rec[attr_k] = self._auto_cast(attr_v)
                if attr_k not in field_order:
                    field_order.append(attr_k)

            # Elementos hijos y sus atributos (ej. <format multiple="No">DVD</format>)
            for child in elem:
                tag = child.tag
                text_val = (
                    " ".join(child.text.split())
                    if child.text and child.text.strip()
                    else None
                )
                rec[tag] = self._auto_cast(text_val)
                if tag not in field_order:
                    field_order.append(tag)

                for c_attr_k, c_attr_v in child.attrib.items():
                    composite_key = f"{tag}_{c_attr_k}"
                    rec[composite_key] = self._auto_cast(c_attr_v)
                    if composite_key not in field_order:
                        field_order.append(composite_key)

            parsed_records.append(rec)

        self.fields = field_order
        for rec in parsed_records:
            self.records.append({field: rec.get(field, None) for field in self.fields})

    @staticmethod
    def _auto_cast(value: Any) -> Any:
        if value is None or not isinstance(value, str):
            return value
        stripped = value.strip()
        if stripped == "":
            return None
        try:
            if "." in stripped:
                return float(stripped)
            return int(stripped)
        except ValueError:
            return stripped

    @staticmethod
    def _compare(a: Any, op: str, b: Any) -> bool:
        if a is None:
            if op == "==":
                return b is None or str(b).lower() in {"none", "null", ""}
            if op == "!=":
                return not (b is None or str(b).lower() in {"none", "null", ""})
            return False

        try:
            if op == "==":
                if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                    return float(a) == float(b)
                return str(a).lower() == str(b).lower()
            if op == "!=":
                if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                    return float(a) != float(b)
                return str(a).lower() != str(b).lower()
            if op == ">":
                return float(a) > float(b)
            if op == ">=":
                return float(a) >= float(b)
            if op == "<":
                return float(a) < float(b)
            if op == "<=":
                return float(a) <= float(b)
            if op == "contains":
                return str(b).lower() in str(a).lower()
        except (ValueError, TypeError):
            return False

        raise ValueError(
            f"Operador no soportado: '{op}'. Use ==, !=, >, >=, <, <= o contains."
        )

    # a) Mostrar nombre completo del fichero y número de registros
    def show_info(self) -> None:
        self._ensure_loaded()
        print(f"\nFichero cargado : {self.filepath}")
        print(f"Formato origen  : {self.source_format.upper()}")
        print(f"Total registros : {len(self.records)}")
        print(f"Campos ({len(self.fields)})     : {', '.join(self.fields)}")

    # b) Mostrar contenido completo del fichero en pantalla
    def show_records(self, subset: list[dict[str, Any]] | None = None) -> None:
        self._ensure_loaded()
        data = self.records if subset is None else subset
        if not data:
            print("\n[Sin registros para mostrar]")
            return

        col_widths = {
            field: min(
                42,
                max(
                    len(field),
                    *(len(self._format_cell(rec.get(field))) for rec in data),
                ),
            )
            for field in self.fields
        }

        header = " | ".join(field.ljust(col_widths[field]) for field in self.fields)
        separator = "-+-".join("-" * col_widths[field] for field in self.fields)
        print(f"\n{header}\n{separator}")

        for rec in data:
            row = " | ".join(
                self._truncate(
                    self._format_cell(rec.get(field)), col_widths[field]
                ).ljust(col_widths[field])
                for field in self.fields
            )
            print(row)
        print(f"\nMostrando {len(data)} registro(s).")

    # c) Mostrar subconjuntos aplicando un filtro simple
    def filter_records(
        self, field: str, operator: str, value: str
    ) -> list[dict[str, Any]]:
        self._ensure_loaded()
        self._validate_field(field)
        target = self._auto_cast(value)
        return [
            rec
            for rec in self.records
            if self._compare(rec.get(field), operator, target)
        ]

    # d) Operaciones de manipulación de datos (DML)
    def insert_record(self, values: dict[str, str]) -> None:
        self._ensure_loaded()
        new_rec = {
            field: self._auto_cast(values.get(field, "")) for field in self.fields
        }
        self.records.append(new_rec)

    def delete_records(self, field: str, operator: str, value: str) -> int:
        self._ensure_loaded()
        self._validate_field(field)
        target = self._auto_cast(value)
        before = len(self.records)
        self.records = [
            rec
            for rec in self.records
            if not self._compare(rec.get(field), operator, target)
        ]
        return before - len(self.records)

    def update_records(
        self,
        filter_field: str,
        operator: str,
        filter_value: str,
        target_field: str,
        new_value: str,
    ) -> int:
        self._ensure_loaded()
        self._validate_field(filter_field)
        self._validate_field(target_field)
        target = self._auto_cast(filter_value)
        casted_new = self._auto_cast(new_value)
        updated = 0
        for rec in self.records:
            if self._compare(rec.get(filter_field), operator, target):
                rec[target_field] = casted_new
                updated += 1
        return updated

    # e) Operaciones de definición de datos (DDL)
    def add_field(self, field_name: str, default_value: str = "") -> None:
        self._ensure_loaded()
        clean_name = field_name.strip()
        if not clean_name:
            raise ValueError("El nombre del campo no puede estar vacío.")
        if clean_name in self.fields:
            raise ValueError(f"El campo '{clean_name}' ya existe.")
        self.fields.append(clean_name)
        casted_default = self._auto_cast(default_value)
        for rec in self.records:
            rec[clean_name] = casted_default

    def remove_field(self, field_name: str) -> None:
        self._ensure_loaded()
        self._validate_field(field_name)
        self.fields.remove(field_name)
        for rec in self.records:
            rec.pop(field_name, None)

    # f) Salvar datos en memoria (mismo formato por defecto u otro elegido)
    def save_file(
        self, output_path: str | None = None, target_format: str | None = None
    ) -> Path:
        self._ensure_loaded()
        fmt = (target_format or self.source_format or "csv").strip().lower().lstrip(".")
        if fmt not in self.SUPPORTED_FORMATS:
            raise ValueError(
                f"Formato de destino no soportado: '{fmt}'. Use csv, json o xml."
            )

        if output_path and output_path.strip():
            out = Path(output_path.strip()).expanduser()
            if out.suffix.lower().lstrip(".") != fmt:
                out = out.with_suffix(f".{fmt}")
        else:
            out = self.filepath.with_name(f"{self.filepath.stem}_salida.{fmt}")

        if fmt == "csv":
            self._save_csv(out)
        elif fmt == "json":
            self._save_json(out)
        elif fmt == "xml":
            self._save_xml(out)

        return out.resolve()

    def _save_csv(self, path: Path) -> None:
        with open(path, mode="w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=self.fields)
            writer.writeheader()
            for rec in self.records:
                writer.writerow(
                    {k: ("" if rec.get(k) is None else rec.get(k)) for k in self.fields}
                )

    def _save_json(self, path: Path) -> None:
        with open(path, mode="w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=4)

    def _save_xml(self, path: Path) -> None:
        root = ET.Element(self._sanitize_xml_tag(self.xml_root_tag))
        item_tag = self._sanitize_xml_tag(self.xml_item_tag)
        for rec in self.records:
            item_elem = ET.SubElement(root, item_tag)
            for field in self.fields:
                child = ET.SubElement(item_elem, self._sanitize_xml_tag(field))
                val = rec.get(field)
                child.text = "" if val is None else str(val)

        raw_xml = ET.tostring(root, encoding="utf-8")
        pretty_xml = minidom.parseString(raw_xml).toprettyxml(
            indent="    ", encoding="utf-8"
        )
        with open(path, mode="wb") as f:
            f.write(pretty_xml)

    @staticmethod
    def _sanitize_xml_tag(tag: str) -> str:
        sanitized = re.sub(r"[^a-zA-Z0-9_.-]", "_", tag.strip())
        if not sanitized or not re.match(r"^[a-zA-Z_]", sanitized):
            sanitized = f"field_{sanitized}"
        return sanitized

    @staticmethod
    def _format_cell(val: Any) -> str:
        return "NULL" if val is None else str(val)

    @staticmethod
    def _truncate(text: str, width: int) -> str:
        return text if len(text) <= width else f"{text[: width - 3]}..."

    def _ensure_loaded(self) -> None:
        if self.filepath is None:
            raise RuntimeError("Primero debe cargar un fichero en memoria (opción 1).")

    def _validate_field(self, field: str) -> None:
        if field not in self.fields:
            raise KeyError(
                f"El campo '{field}' no existe. Campos válidos: {self.fields}"
            )


def menu() -> None:
    explorer = DataExplorer()
    opciones = """
================ EXPLORADOR DE FICHEROS (CSV / JSON / XML) ================
1. Cargar fichero en memoria (iris.csv, movies.xml, country.json...)
2. [a] Mostrar nombre del fichero y número de registros
3. [b] Mostrar contenido completo en pantalla
4. [c] Filtrar registros (==, !=, >, >=, <, <=, contains)
5. [d] Insertar nuevo registro
6. [d] Actualizar campo en registros filtrados
7. [d] Eliminar registros filtrados
8. [e] Añadir nuevo campo (DDL)
9. [e] Eliminar campo existente (DDL)
10.[f] Guardar datos en fichero (mismo formato o conversión)
0. Salir
===========================================================================
"""
    while True:
        print(opciones)
        opcion = input("Seleccione una opción: ").strip()

        try:
            if opcion == "0":
                print("Saliendo del programa.")
                break

            elif opcion == "1":
                ruta = input("Ruta del fichero: ").strip()
                explorer.load_file(ruta)
                explorer.show_info()

            elif opcion == "2":
                explorer.show_info()

            elif opcion == "3":
                explorer.show_records()

            elif opcion == "4":
                explorer._ensure_loaded()
                print(f"Campos disponibles: {explorer.fields}")
                campo = input("Campo a filtrar: ").strip()
                op = input("Operador (==, !=, >, >=, <, <=, contains): ").strip()
                valor = input("Valor (use 'null' para nulos): ").strip()
                filtrados = explorer.filter_records(campo, op, valor)
                explorer.show_records(filtrados)

            elif opcion == "5":
                explorer._ensure_loaded()
                nuevo: dict[str, str] = {}
                for campo in explorer.fields:
                    nuevo[campo] = input(f"  Valor para '{campo}' (Enter = NULL): ")
                explorer.insert_record(nuevo)
                print("Registro insertado correctamente.")

            elif opcion == "6":
                explorer._ensure_loaded()
                print(f"Campos disponibles: {explorer.fields}")
                f_campo = input("Campo de filtro: ").strip()
                op = input("Operador (==, !=, >, >=, <, <=, contains): ").strip()
                f_valor = input("Valor del filtro: ").strip()
                t_campo = input("Campo a actualizar: ").strip()
                n_valor = input("Nuevo valor: ")
                modificados = explorer.update_records(
                    f_campo, op, f_valor, t_campo, n_valor
                )
                print(f"Se actualizaron {modificados} registro(s).")

            elif opcion == "7":
                explorer._ensure_loaded()
                print(f"Campos disponibles: {explorer.fields}")
                campo = input("Campo de filtro para borrar: ").strip()
                op = input("Operador (==, !=, >, >=, <, <=, contains): ").strip()
                valor = input("Valor del filtro: ").strip()
                borrados = explorer.delete_records(campo, op, valor)
                print(f"Se eliminaron {borrados} registro(s).")

            elif opcion == "8":
                explorer._ensure_loaded()
                nuevo_campo = input("Nombre del nuevo campo: ").strip()
                defecto = input(
                    "Valor por defecto para registros existentes (Enter = NULL): "
                )
                explorer.add_field(nuevo_campo, defecto)
                print(f"Campo '{nuevo_campo}' añadido.")

            elif opcion == "9":
                explorer._ensure_loaded()
                print(f"Campos disponibles: {explorer.fields}")
                campo_borrar = input("Nombre del campo a suprimir: ").strip()
                explorer.remove_field(campo_borrar)
                print(f"Campo '{campo_borrar}' eliminado.")

            elif opcion == "10":
                explorer._ensure_loaded()
                fmt = input(
                    f"Formato destino [csv/json/xml] (Enter = '{explorer.source_format}'): "
                ).strip()
                ruta_salida = input(
                    "Ruta de salida (Enter = nombre automático): "
                ).strip()
                destino = explorer.save_file(ruta_salida or None, fmt or None)
                print(f"Fichero guardado en: {destino}")

            else:
                print("Opción no válida.")

        except (
            AssertionError,
            IndexError,
            KeyError,
            OSError,
            ET.ParseError,
            TypeError,
            ValueError,
        ) as exc:
            print(f"[Error] {exc}")


if __name__ == "__main__":
    menu()
