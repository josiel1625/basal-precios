"""Lógica de cálculo de precios. No depende de Streamlit, se puede probar sola."""

import io

import numpy as np
import pandas as pd

# Nombres de columnas en el CSV. Ajusta aquí si cambian en el archivo.
COL_COSTO = "Costo Caja"
COL_MONEDA = "Moneda"
COL_PROVEEDOR = "Proveedor"
COL_DESCRIPCION = "Descripcion_Producto"
COL_FECHA = "Fecha"
COL_CODIGO = "Codigo_Basal"
COL_LINEA = "Linea"
COL_CAJAS = "Total Cajas"
COL_TARIMAS = "Total Tarimas"

# Columnas que no se muestran en la app
COLUMNAS_OCULTAS = ["RFC PROVEEDOR", "Status"]


def leer_csv(contenido) -> pd.DataFrame:
    """Lee un CSV desde bytes o un archivo; intenta UTF-8 y luego Latin-1."""
    datos = contenido if isinstance(contenido, bytes) else contenido.read()
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(datos), encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("No se pudo leer el CSV con UTF-8 ni Latin-1.")


def parsear_margenes(texto: str) -> list[float]:
    """Convierte '3, 4.5, 6' en [3.0, 4.5, 6.0]."""
    margenes = []
    for parte in texto.replace(";", ",").split(","):
        parte = parte.strip().replace("%", "")
        if parte:
            margenes.append(float(parte))
    if not margenes:
        raise ValueError("Escribe al menos un margen.")
    return margenes


def formato_pct(valor: float) -> str:
    """3.0 -> '3', 4.5 -> '4.5'."""
    return f"{valor:g}"


def _normalizar(serie: pd.Series) -> pd.Series:
    return serie.fillna("").astype(str).str.strip().str.upper()


def limpiar_costo(serie: pd.Series) -> pd.Series:
    """Quita $ y comas, convierte a número; vacíos y $0.00 quedan como NaN."""
    costo = pd.to_numeric(
        serie.astype(str).str.replace(r"[$,\s]", "", regex=True),
        errors="coerce",
    )
    return costo.replace(0, np.nan)


def _coincide(proveedor: pd.Series, nombres: list[str], exacta: bool) -> pd.Series:
    """True para las filas cuyo proveedor coincide con alguno de los nombres."""
    nombres = [n.strip().upper() for n in nombres if n and n.strip()]
    if not nombres:
        return pd.Series(False, index=proveedor.index)
    if exacta:
        return proveedor.isin(nombres)
    return proveedor.apply(lambda p: any(n in p for n in nombres))


def calcular_precios(
    df: pd.DataFrame,
    tipo_de_cambio: float,
    margenes: list[float],
    proveedores_recargo: list[str],
    recargo_pct: float,
    coincidencia_exacta: bool = False,
    proveedores_mxn: list[str] = (),
    rellenar_por_proveedor: bool = True,
) -> pd.DataFrame:
    """Agrega Costo MXN, marca de recargo, observación y una columna de precio por margen.

    Orden del cálculo:
      1. Costo en MXN (multiplica por tipo de cambio si Moneda == USD).
         Los proveedores de `proveedores_mxn` siempre facturan en pesos: si una compra
         suya aparece en USD se toma como error de captura y se descarta ese costo.
      2. Si una compra no tiene costo, usa el costo más reciente del mismo proveedor.
      3. Recargo adicional a los proveedores indicados (p. ej. Vera +4%).
      4. Margen sobre el costo con recargo: costo_base * (1 + margen).
    """
    faltantes = [c for c in (COL_COSTO, COL_MONEDA, COL_PROVEEDOR) if c not in df.columns]
    if faltantes:
        raise KeyError(
            "Faltan columnas en el CSV: " + ", ".join(faltantes)
            + ". Columnas encontradas: " + ", ".join(map(str, df.columns))
        )

    salida = df.copy()
    costo = limpiar_costo(salida[COL_COSTO])
    proveedor = _normalizar(salida[COL_PROVEEDOR])
    observacion = pd.Series("", index=salida.index)

    es_usd = _normalizar(salida[COL_MONEDA]) == "USD"
    solo_mxn = _coincide(proveedor, list(proveedores_mxn), coincidencia_exacta)
    usd_invalido = es_usd & solo_mxn & costo.notna()
    costo = costo.mask(usd_invalido)
    observacion[usd_invalido] = "Capturado en USD; se usó el costo en pesos del proveedor"

    costo_mxn = costo.where(~es_usd, costo * tipo_de_cambio)
    salida[COL_MONEDA] = np.where(es_usd & ~solo_mxn, "USD", "MXN")

    if rellenar_por_proveedor:
        orden = pd.Series(range(len(salida)), index=salida.index)
        fecha = (
            pd.to_datetime(salida[COL_FECHA], dayfirst=True, errors="coerce")
            if COL_FECHA in salida.columns else pd.Series(pd.NaT, index=salida.index)
        )
        validos = pd.DataFrame({"prov": proveedor, "costo": costo_mxn, "fecha": fecha, "orden": orden})
        validos = validos[validos["costo"].notna()].sort_values(["fecha", "orden"], na_position="first")
        referencia = validos.groupby("prov")["costo"].last()
        faltante = costo_mxn.isna()
        relleno = proveedor[faltante].map(referencia)
        costo_mxn = costo_mxn.fillna(relleno)
        rellenado = faltante & costo_mxn.notna()
        observacion[rellenado & (observacion == "")] = "Sin costo; se usó el costo más reciente del proveedor"

    con_recargo = _coincide(proveedor, proveedores_recargo, coincidencia_exacta)
    costo_base = costo_mxn.where(~con_recargo, costo_mxn * (1 + recargo_pct / 100))

    salida["Costo MXN"] = costo_mxn.round(2)
    salida["Costo estimado"] = observacion != ""
    salida["Observación"] = observacion
    salida["Recargo aplicado"] = con_recargo
    for margen in margenes:
        salida[f"Precio Caja {formato_pct(margen)}%"] = (costo_base * (1 + margen / 100)).round(2)

    return salida


def _numero(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(serie.astype(str).str.replace(r"[$,\s]", "", regex=True), errors="coerce")


def resumir_por_descripcion(
    df_calculado: pd.DataFrame,
    margenes: list[float],
    separar_por_proveedor: bool = False,
) -> pd.DataFrame:
    """Una fila por descripción (o por descripción y proveedor).

    Toma el costo y los precios de la compra más reciente que tenga costo;
    suma cajas y tarimas de todas las compras de esa descripción.
    """
    if COL_DESCRIPCION not in df_calculado.columns:
        raise KeyError(f"No se encontró la columna '{COL_DESCRIPCION}' en el CSV.")

    df = df_calculado.copy()
    df["_desc"] = df[COL_DESCRIPCION].fillna("").astype(str).str.strip()
    df = df[df["_desc"] != ""]
    llaves = ["_desc", COL_PROVEEDOR] if separar_por_proveedor else ["_desc"]

    # Orden cronológico; el orden del archivo desempata compras del mismo día
    df["_orden"] = range(len(df))
    if COL_FECHA in df.columns:
        df["_fecha"] = pd.to_datetime(df[COL_FECHA], dayfirst=True, errors="coerce")
    else:
        df["_fecha"] = pd.NaT
    df = df.sort_values(["_fecha", "_orden"], na_position="first")

    # Última compra con costo; si una descripción nunca tuvo costo, su última compra
    estimado = df["Costo estimado"] if "Costo estimado" in df.columns else False
    prioridad = np.where(df["Costo MXN"].isna(), 0, np.where(estimado, 1, 2))
    df["_prioridad"] = prioridad
    ultimas = df.sort_values(["_prioridad", "_fecha", "_orden"], na_position="first").groupby(llaves, sort=False).tail(1)

    totales = {}
    if COL_CAJAS in df.columns:
        totales["Cajas compradas"] = df.assign(_v=_numero(df[COL_CAJAS])).groupby(llaves)["_v"].sum()
    if COL_TARIMAS in df.columns:
        totales["Tarimas compradas"] = df.assign(_v=_numero(df[COL_TARIMAS])).groupby(llaves)["_v"].sum()
    totales["Compras"] = df.groupby(llaves).size()
    resumen = ultimas.set_index(llaves).join(pd.DataFrame(totales)).reset_index()

    resumen["Última compra"] = resumen["_fecha"].dt.strftime("%d/%m/%Y")
    columnas_precio = [f"Precio Caja {formato_pct(m)}%" for m in margenes]
    columnas = [
        "_desc", COL_CODIGO, COL_LINEA, COL_PROVEEDOR, "Última compra",
        "Compras", "Cajas compradas", "Tarimas compradas",
        COL_MONEDA, COL_COSTO, "Costo MXN", "Recargo aplicado", *columnas_precio, "Observación",
    ]
    resumen = resumen[[c for c in columnas if c in resumen.columns]]
    resumen = resumen.rename(columns={
        "_desc": "Descripción",
        COL_CODIGO: "Código",
        COL_LINEA: "Línea",
        COL_PROVEEDOR: "Proveedor (última compra)" if not separar_por_proveedor else "Proveedor",
        COL_COSTO: "Costo Caja (última compra)",
    })
    orden = ["Descripción", "Proveedor"] if separar_por_proveedor else ["Descripción"]
    return resumen.sort_values(orden).reset_index(drop=True)
