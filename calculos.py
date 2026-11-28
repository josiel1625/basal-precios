"""Lógica de cálculo de precios. No depende de Streamlit, se puede probar sola."""

import io

import numpy as np
import pandas as pd

# Nombres de columnas en el CSV. Ajusta aquí si cambian en el archivo.
COL_COSTO = "Costo Caja"
COL_MONEDA = "Moneda"
COL_PROVEEDOR = "Proveedor"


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


def calcular_precios(
    df: pd.DataFrame,
    tipo_de_cambio: float,
    margenes: list[float],
    proveedores_recargo: list[str],
    recargo_pct: float,
    coincidencia_exacta: bool = True,
) -> pd.DataFrame:
    """Agrega Costo MXN, marca de recargo y una columna de precio por margen.

    Orden del cálculo:
      1. Costo en MXN (multiplica por tipo de cambio si Moneda == USD).
      2. Recargo adicional a los proveedores indicados (p. ej. Vera +4%).
      3. Margen sobre el costo con recargo: costo_base * (1 + margen).
    """
    faltantes = [c for c in (COL_COSTO, COL_MONEDA, COL_PROVEEDOR) if c not in df.columns]
    if faltantes:
        raise KeyError(
            "Faltan columnas en el CSV: " + ", ".join(faltantes)
            + ". Columnas encontradas: " + ", ".join(map(str, df.columns))
        )

    salida = df.copy()
    costo = limpiar_costo(salida[COL_COSTO])

    es_usd = _normalizar(salida[COL_MONEDA]) == "USD"
    costo_mxn = costo.where(~es_usd, costo * tipo_de_cambio)

    proveedor = _normalizar(salida[COL_PROVEEDOR])
    nombres = [p.strip().upper() for p in proveedores_recargo if p.strip()]
    if not nombres:
        con_recargo = pd.Series(False, index=salida.index)
    elif coincidencia_exacta:
        con_recargo = proveedor.isin(nombres)
    else:
        con_recargo = proveedor.apply(lambda p: any(n in p for n in nombres))

    costo_base = costo_mxn.where(~con_recargo, costo_mxn * (1 + recargo_pct / 100))

    salida["Costo MXN"] = costo_mxn.round(2)
    salida["Recargo aplicado"] = con_recargo
    for margen in margenes:
        salida[f"Precio Caja {formato_pct(margen)}%"] = (costo_base * (1 + margen / 100)).round(2)

    return salida
