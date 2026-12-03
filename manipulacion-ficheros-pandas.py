import json
import operator as op
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pandas as pd

# ==============================================================================
# 1. ENTRADA / SALIDA UNIFICADA (CSV, JSON, XML -> DataFrame)
# ==============================================================================

OPS = {"==": op.eq, "!=": op.ne, ">": op.gt, ">=": op.ge, "<": op.lt, "<=": op.le}
TAG_VALIDO = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")


def _leer_xml(ruta: Path) -> tuple[pd.DataFrame, dict[str, str]]:
    raiz = ET.parse(ruta).getroot()
    nodos = list(raiz)
    filas = [
        {
            **{f"@{k}": v for k, v in n.attrib.items()},
            **{h.tag: " ".join((h.text or "").split()) for h in n},
            **{f"{h.tag}@{k}": v for h in n for k, v in h.attrib.items()},
        }
        for n in nodos
    ]
    return pd.DataFrame(filas), {
        "raiz": raiz.tag,
        "item": nodos[0].tag if nodos else "record",
    }


def _guardar_xml(ruta: Path, df: pd.DataFrame, meta: dict[str, str]) -> None:
    raiz = ET.Element(meta.get("raiz", "dataset"))
    for fila in df.to_dict(orient="records"):
        nodo = ET.SubElement(raiz, meta.get("item", "record"))
        hijos: dict[str, ET.Element] = {}
        for k, v in fila.items():
            if pd.isna(v):
                continue
            txt = str(v)
            if k.startswith("@") and TAG_VALIDO.fullmatch(k[1:]):
                nodo.set(k[1:], txt)
            elif "@" in k and all(TAG_VALIDO.fullmatch(p) for p in k.split("@", 1)):
                h_nombre, attr = k.split("@", 1)
                hijos.setdefault(h_nombre, ET.SubElement(nodo, h_nombre)).set(attr, txt)
            elif TAG_VALIDO.fullmatch(k):
                hijos.setdefault(k, ET.SubElement(nodo, k)).text = txt
            else:
                ET.SubElement(nodo, "field", {"name": k}).text = txt
    ET.indent(raiz, space="    ")
    ET.ElementTree(raiz).write(ruta, encoding="utf-8", xml_declaration=True)


def cargar(
    ruta_str: str | Path,
) -> tuple[Path, str, pd.DataFrame, dict[str, str]]:
    ruta = Path(ruta_str).expanduser().resolve()
    if not ruta.is_file():
        raise FileNotFoundError(f"No se encuentra el archivo: {ruta}")

    ext = ruta.suffix.lower()
    if ext == ".csv":
        df = pd.read_csv(
            ruta, encoding="utf-8-sig", keep_default_na=False, na_values=[""]
        )
        return ruta, "csv", df, {}
    if ext == ".json":
        return ruta, "json", pd.read_json(ruta), {}
    if ext == ".xml":
        df, meta = _leer_xml(ruta)
        return ruta, "xml", df, meta
    raise ValueError(f"Formato '{ext}' no admitido. Usa .csv, .json o .xml.")


def guardar(
    ruta_str: str | Path,
    df: pd.DataFrame,
    formato_origen: str = "csv",
    meta: dict[str, str] | None = None,
) -> Path:
    destino = Path(ruta_str).expanduser().resolve()
    ext = destino.suffix.lower()
    if ext == ".csv":
        df.to_csv(destino, index=False, encoding="utf-8")
    elif ext == ".json":
        registros = df.apply(lambda r: r.dropna().to_dict(), axis=1).tolist()
        destino.write_text(
            json.dumps(registros, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    elif ext == ".xml":
        _guardar_xml(destino, df, meta if formato_origen == "xml" and meta else {})
    else:
        raise ValueError(f"Formato '{ext}' no admitido. Usa .csv, .json o .xml.")
    return destino


# ==============================================================================
# 2. OPERACIONES AGNÓSTICAS SOBRE DATAFRAME (APARTADOS a - e)
# ==============================================================================


def _mascara(
    df: pd.DataFrame, campo: str, valor: Any, operador: str = "=="
) -> pd.Series:
    if campo not in df.columns:
        raise KeyError(f"El campo '{campo}' no existe.")
    s = df[campo]

    if valor is None or str(valor).strip().lower() in {"none", "null", "nan"}:
        if operador in {"==", "!="}:
            return s.isna() if operador == "==" else s.notna()
        raise ValueError(f"El operador '{operador}' no admite valores nulos.")

    if operador == "contains":
        return (
            s.fillna("").astype(str).str.contains(str(valor), case=False, regex=False)
        )

    if operador not in OPS:
        raise ValueError(f"Operador no soportado: '{operador}'.")

    try:
        num_obj = float(valor)
        num_s = pd.to_numeric(s, errors="coerce")
        if num_s.notna().sum() > 0 or s.dropna().empty:
            return OPS[operador](num_s, num_obj).fillna(False)
    except (ValueError, TypeError):
        pass

    if operador in {">", ">=", "<", "<="}:
        raise ValueError(
            f"El operador '{operador}' requiere un campo y valor numéricos."
        )
    return s.notna() & OPS[operador](s.astype(str), str(valor))


def mostrar_info(ruta: Path, formato: str, df: pd.DataFrame) -> None:
    print(
        f"\nFichero  : {ruta}\nFormato  : {formato.upper()}\n"
        f"Registros: {len(df)}\nCampos   : {df.columns.tolist()}"
    )


def mostrar_registros(df: pd.DataFrame) -> None:
    if df.empty:
        print("\n[INFO] No hay registros.")
    else:
        print(f"\n{df.to_string()}\n[INFO] Total: {len(df)} registro(s).")


def filtrar(
    df: pd.DataFrame, campo: str, valor: Any, operador: str = "=="
) -> pd.DataFrame:
    return df[_mascara(df, campo, valor, operador)].copy()


def insertar(df: pd.DataFrame, registro: dict[str, Any]) -> pd.DataFrame:
    return pd.concat([df, pd.DataFrame([registro])], ignore_index=True)


def eliminar(
    df: pd.DataFrame, campo: str, valor: Any, operador: str = "=="
) -> tuple[pd.DataFrame, int]:
    m = _mascara(df, campo, valor, operador)
    return df[~m].reset_index(drop=True), int(m.sum())


def actualizar(
    df: pd.DataFrame,
    c_filtro: str,
    v_filtro: Any,
    c_dest: str,
    v_nuevo: Any,
    operador: str = "==",
) -> tuple[pd.DataFrame, int]:
    if c_dest not in df.columns:
        raise KeyError(f"El campo '{c_dest}' no existe.")
    m = _mascara(df, c_filtro, v_filtro, operador)
    df_mod = df.copy()
    if pd.api.types.is_numeric_dtype(df_mod[c_dest]):
        try:
            v_nuevo = float(v_nuevo)
        except (ValueError, TypeError):
            df_mod[c_dest] = df_mod[c_dest].astype(object)
    df_mod.loc[m, c_dest] = v_nuevo
    return df_mod, int(m.sum())


def agregar_campo(df: pd.DataFrame, campo: str, defecto: Any = "") -> pd.DataFrame:
    nombre = campo.strip()
    if not nombre:
        raise ValueError("El nombre del campo no puede estar vacío.")
    df_mod = df.copy()
    df_mod[nombre] = (
        df_mod[nombre].fillna(defecto) if nombre in df_mod.columns else defecto
    )
    return df_mod


def quitar_campo(df: pd.DataFrame, campo: str) -> pd.DataFrame:
    return df.drop(columns=[campo], errors="ignore")


# ==============================================================================
# 3. PRUEBAS DE ACEPTACIÓN E INTERFAZ DE CONSOLA
# ==============================================================================


def _resolver_dataset(nombre: str) -> Path:
    for candidato in (Path(nombre), Path("data") / nombre):
        if candidato.is_file():
            return candidato
    return Path(nombre)


def ejecutar_pruebas_aceptacion() -> None:
    print("\n=== PRUEBAS DE ACEPTACIÓN (PANDAS SIMPLIFICADO) ===")

    # 1. iris.csv
    _, fmt, df_i, _ = cargar(_resolver_dataset("iris.csv"))
    assert len(df_i) == 150 and len(filtrar(df_i, "iris", "Iris-setosa")) == 50
    df_i = insertar(
        df_i,
        {
            "sepal_length": 5.0,
            "sepal_width": 3.4,
            "petal_length": 1.5,
            "petal_width": 0.2,
            "iris": "Iris-setosa",
        },
    )
    df_i, elim = eliminar(df_i, "iris", "Iris-virginica")
    assert elim == 50 and len(df_i) == 101
    df_i, act = actualizar(df_i, "iris", "Iris-setosa", "iris", "SETOSA")
    assert act == 51
    df_i = quitar_campo(agregar_campo(df_i, "origen", "lab"), "origen")
    out_i = guardar("iris_verificado.json", df_i, fmt)
    assert len(cargar(out_i)[2]) == 101
    out_i.unlink(missing_ok=True)
    print("[OK] iris.csv verificado.")

    # 2. country.json
    _, fmt_c, df_c, _ = cargar(_resolver_dataset("country.json"))
    assert len(df_c) == 135
    assert len(filtrar(df_c, "code", "ES")) == 1
    assert len(filtrar(df_c, "code", None)) == 2
    out_c = guardar("country_verificado.csv", df_c, fmt_c)
    assert len(cargar(out_c)[2]) == 135
    out_c.unlink(missing_ok=True)
    print("[OK] country.json verificado.")

    # 3. movies.xml
    _, fmt_m, df_m, meta_m = cargar(_resolver_dataset("movies.xml"))
    assert len(df_m) == 14 and len(filtrar(df_m, "@favorite", "True")) == 7
    out_m = guardar("movies_verificado.xml", df_m, fmt_m, meta_m)
    _, _, rec_m, _ = cargar(out_m)
    assert rec_m.loc[0, "@title"] == "Indiana Jones: The raiders of the lost Ark"
    assert rec_m.loc[1, "format@multiple"] == "Yes"
    out_m.unlink(missing_ok=True)
    print("[OK] movies.xml verificado.")


def _pedir_filtro(df: pd.DataFrame) -> tuple[str, Any, str]:
    print(f"Campos disponibles: {df.columns.tolist()}")
    campo = input("Campo: ").strip()
    op_str = (
        input("Operador (==, !=, >, >=, <, <=, contains) [Enter = ==]: ").strip()
        or "=="
    )
    val = input("Valor (usa 'None' para ausentes): ").strip()
    return campo, (None if val.lower() in {"none", "null"} else val), op_str


def main() -> None:
    if "--test" in sys.argv:
        ejecutar_pruebas_aceptacion()
        return

    ruta: Path | None = None
    fmt = ""
    df: pd.DataFrame | None = None
    meta: dict[str, str] = {}

    while True:
        estado = (
            f"{ruta.name} ({fmt.upper()}, {len(df)} reg.)"
            if ruta and df is not None
            else "Sin fichero"
        )
        print(f"\n--- MENÚ PRINCIPAL [{estado}] ---")
        print(
            "1. Cargar | 2. [a] Info | 3. [b] Ver | 4. [c] Filtrar\n"
            "5. [d] Insertar | 6. [d] Eliminar | 7. [d] Actualizar\n"
            "8. [e] Añadir campo | 9. [e] Quitar campo | 10. [f] Guardar\n"
            "11. Ejecutar pruebas (--test) | 0. Salir"
        )
        opcion = input("Opción: ").strip()

        try:
            if opcion == "0":
                break
            elif opcion == "1":
                ruta, fmt, df, meta = cargar(_resolver_dataset(input("Ruta: ").strip()))
                mostrar_info(ruta, fmt, df)
            elif opcion == "11":
                ejecutar_pruebas_aceptacion()
            elif ruta is None or df is None:
                print("[AVISO] Carga primero un fichero con la opción 1.")
            elif opcion == "2":
                mostrar_info(ruta, fmt, df)
            elif opcion == "3":
                mostrar_registros(df)
            elif opcion == "4":
                c, v, o = _pedir_filtro(df)
                mostrar_registros(filtrar(df, c, v, o))
            elif opcion == "5":
                nuevo = {col: input(f"  {col}: ").strip() for col in df.columns}
                df = insertar(df, nuevo)
                print(f"[OK] Total actual: {len(df)}")
            elif opcion == "6":
                c, v, o = _pedir_filtro(df)
                df, n = eliminar(df, c, v, o)
                print(f"[OK] Eliminados: {n} | Restantes: {len(df)}")
            elif opcion == "7":
                c_f, v_f, o = _pedir_filtro(df)
                c_d = input("Campo destino: ").strip()
                v_n = input("Nuevo valor: ").strip()
                df, n = actualizar(df, c_f, v_f, c_d, v_n, o)
                print(f"[OK] Actualizados: {n}")
            elif opcion == "8":
                df = agregar_campo(
                    df,
                    input("Nuevo campo: ").strip(),
                    input("Valor por defecto: ").strip(),
                )
                print("[OK] Campo añadido.")
            elif opcion == "9":
                print(f"Campos: {df.columns.tolist()}")
                df = quitar_campo(df, input("Campo a quitar: ").strip())
                print("[OK] Campo eliminado.")
            elif opcion == "10":
                sug = f"{ruta.stem}_salida.{fmt}"
                dest = input(f"Salida [Enter = '{sug}']: ").strip() or sug
                print(f"[OK] Guardado en: {guardar(dest, df, fmt, meta)}")
            else:
                print("[AVISO] Opción no válida.")
        except (
            FileNotFoundError,
            json.JSONDecodeError,
            ET.ParseError,
            KeyError,
            ValueError,
        ) as err:
            print(f"[ERROR] {err}")


if __name__ == "__main__":
    main()
