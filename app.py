"""Calculadora de precios de venta a partir del CSV de compras."""

import hmac
import io
from datetime import datetime

import pandas as pd
import requests
import streamlit as st

import drive
from calculos import (
    COLUMNAS_OCULTAS,
    calcular_precios,
    resumir_por_descripcion,
    formato_pct,
    leer_csv,
    parsear_margenes,
)

st.set_page_config(page_title="Precios Bodega F", layout="wide")

BANXICO_URL = "https://www.banxico.org.mx/SieAPIRest/service/v1/series/SF43718/datos/oportuno"


# ---------- Acceso ----------
def acceso_permitido() -> bool:
    clave = drive.secreto("app_password")
    if not clave:
        return True
    if st.session_state.get("autenticado"):
        return True
    ingresada = st.text_input("Contraseña", type="password")
    if ingresada:
        if hmac.compare_digest(ingresada, clave):
            st.session_state["autenticado"] = True
            st.rerun()
        st.error("Contraseña incorrecta.")
    return False


if not acceso_permitido():
    st.stop()


# ---------- Tipo de cambio ----------
@st.cache_data(ttl=3600, show_spinner=False)
def tipo_cambio_fix(token: str) -> tuple[float, str]:
    respuesta = requests.get(BANXICO_URL, headers={"Bmx-Token": token}, timeout=10)
    respuesta.raise_for_status()
    dato = respuesta.json()["bmx"]["series"][0]["datos"][0]
    return float(dato["dato"].replace(",", "")), dato["fecha"]


def cargar_fix():
    try:
        valor, fecha = tipo_cambio_fix(drive.secreto("banxico_token"))
        st.session_state["tc"] = valor
        st.session_state["tc_nota"] = f"FIX Banxico del {fecha}"
    except Exception as error:  # noqa: BLE001
        st.session_state["tc_nota"] = f"No se pudo obtener el FIX: {error}"


st.session_state.setdefault("tc", 19.20)

# ---------- Barra lateral ----------
with st.sidebar:
    st.header("Parámetros")

    st.number_input("Tipo de cambio (MXN por USD)", min_value=0.0, step=0.01, format="%.4f", key="tc")
    if drive.secreto("banxico_token"):
        st.button("Usar FIX de Banxico", on_click=cargar_fix)
    if st.session_state.get("tc_nota"):
        st.caption(st.session_state["tc_nota"])

    texto_margenes = st.text_input("Márgenes (%)", value="3, 4.5, 6", help="Separados por coma")

    st.subheader("Recargo por proveedor")
    texto_proveedores = st.text_input("Proveedores", value="VERA", help="Separados por coma")
    recargo_pct = st.number_input("Recargo adicional (%)", min_value=0.0, value=4.0, step=0.5)
    coincidencia_exacta = st.toggle(
        "Nombre exacto",
        value=False,
        help="Apagado: aplica el recargo a cualquier proveedor que contenga el texto (p. ej. 'VERA' encuentra 'VERA LUGO ANDRES MIGUEL').",
    )

    texto_mxn = st.text_input(
        "Proveedores siempre en pesos",
        value="VERA",
        help="Si una compra de estos proveedores aparece en USD, se descarta ese costo y se usa su costo en pesos más reciente.",
    )

    st.subheader("Tabla")
    separar_por_proveedor = st.toggle(
        "Separar por proveedor",
        value=True,
        help="Encendido: una fila por descripción y proveedor. Apagado: una fila por descripción con la compra más reciente.",
    )

try:
    margenes = parsear_margenes(texto_margenes)
except ValueError as error:
    st.sidebar.error(f"Márgenes inválidos: {error}")
    st.stop()

proveedores_recargo = texto_proveedores.split(",")

# ---------- Origen del archivo ----------
st.title("Precios Bodega F")

contenido, nombre_archivo = None, None
opciones = ["Google Drive", "Subir archivo"] if drive.drive_configurado() else ["Subir archivo"]
origen = st.radio("Origen del CSV", opciones, horizontal=True)

if origen == "Google Drive":
    col_a, col_b = st.columns([4, 1])
    with col_b:
        if st.button("Actualizar", width="stretch"):
            drive.listar_csv.clear()
    try:
        archivos = drive.listar_csv(drive.secreto("drive_folder_id"))
    except Exception as error:  # noqa: BLE001
        st.error(f"No se pudo leer la carpeta de Drive: {error}")
        st.stop()
    if not archivos:
        st.warning("La carpeta de Drive no tiene archivos CSV. Sube uno y presiona Actualizar.")
        st.stop()
    with col_a:
        etiquetas = [
            f"{a['name']}  ·  {datetime.fromisoformat(a['modifiedTime'].replace('Z', '+00:00')):%d/%m/%Y %H:%M} UTC"
            for a in archivos
        ]
        indice = st.selectbox("Archivo (el más reciente primero)", range(len(archivos)), format_func=lambda i: etiquetas[i])
    elegido = archivos[indice]
    with st.spinner("Descargando de Drive…"):
        contenido = drive.descargar(elegido["id"], elegido["modifiedTime"])
    nombre_archivo = elegido["name"]
else:
    subido = st.file_uploader("CSV de compras", type="csv")
    if subido is None:
        st.info("Sube el CSV de Detalle Compras para calcular los precios.")
        st.stop()
    contenido, nombre_archivo = subido.getvalue(), subido.name

# ---------- Cálculo ----------
try:
    original = leer_csv(contenido)
    original.columns = [str(c).strip() for c in original.columns]
    original = original.drop(columns=[c for c in COLUMNAS_OCULTAS if c in original.columns])
    detalle = calcular_precios(
        original,
        tipo_de_cambio=st.session_state["tc"],
        margenes=margenes,
        proveedores_recargo=proveedores_recargo,
        recargo_pct=recargo_pct,
        coincidencia_exacta=coincidencia_exacta,
        proveedores_mxn=texto_mxn.split(","),
    )
    resumen = resumir_por_descripcion(detalle, margenes, separar_por_proveedor)
except (KeyError, ValueError) as error:
    st.error(str(error))
    st.stop()

columnas_precio = [f"Precio Caja {formato_pct(m)}%" for m in margenes]
col_proveedor = "Proveedor" if separar_por_proveedor else "Proveedor (última compra)"

m1, m2, m3 = st.columns(3)
m1.metric("Productos", f"{len(resumen):,}")
m2.metric("Con recargo", f"{int(resumen['Recargo aplicado'].sum()):,}")
m3.metric("Sin costo", f"{int(resumen['Costo MXN'].isna().sum()):,}")

# ---------- Filtros ----------
f1, f2 = st.columns([1, 2])
with f1:
    proveedores = sorted(resumen[col_proveedor].dropna().astype(str).str.strip().unique())
    seleccion = st.multiselect("Proveedor", proveedores)
with f2:
    busqueda = st.text_input("Buscar producto")

vista = resumen
if seleccion:
    vista = vista[vista[col_proveedor].astype(str).str.strip().isin(seleccion)]
if busqueda:
    coincide = vista.astype(str).apply(lambda col: col.str.contains(busqueda, case=False, regex=False)).any(axis=1)
    vista = vista[coincide]

formato_dinero = st.column_config.NumberColumn(format="$%.2f")
st.dataframe(
    vista,
    width="stretch",
    hide_index=True,
    column_config={
        **{c: formato_dinero for c in ["Costo MXN", *columnas_precio]},
        "Recargo aplicado": st.column_config.CheckboxColumn("Recargo"),
        "Cajas compradas": st.column_config.NumberColumn(format="%d"),
    },
)
st.caption(
    "Costo y precios de la compra más reciente con costo registrado. Si un producto no tiene costo, "
    "se usa el costo más reciente del mismo proveedor (ver Observación). "
    "Compras, cajas y tarimas suman todas las compras del archivo."
)

with st.expander("Ver detalle por compra"):
    st.dataframe(
        detalle,
        width="stretch",
        hide_index=True,
        column_config={c: formato_dinero for c in ["Costo MXN", *columnas_precio]},
    )

# ---------- Descargas ----------
base = nombre_archivo.rsplit(".", 1)[0] + " - precios"
d1, d2 = st.columns(2)
d1.download_button(
    "Descargar CSV",
    vista.to_csv(index=False).encode("utf-8-sig"),
    file_name=f"{base}.csv",
    mime="text/csv",
    width="stretch",
)
excel = io.BytesIO()
with pd.ExcelWriter(excel) as writer:
    vista.to_excel(writer, index=False, sheet_name="Precios")
    detalle.to_excel(writer, index=False, sheet_name="Detalle")
d2.download_button(
    "Descargar Excel",
    excel.getvalue(),
    file_name=f"{base}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    width="stretch",
)
