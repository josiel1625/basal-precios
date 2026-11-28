"""Lectura de CSV desde una carpeta de Google Drive con una cuenta de servicio."""

import io

import streamlit as st
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


def secreto(clave: str, default=None):
    """Lee un valor de st.secrets sin fallar si no existe el archivo de secrets."""
    try:
        return st.secrets[clave]
    except (KeyError, FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return default


def drive_configurado() -> bool:
    return secreto("gcp_service_account") is not None and secreto("drive_folder_id") is not None


@st.cache_resource
def _servicio():
    info = dict(st.secrets["gcp_service_account"])
    credenciales = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    return build("drive", "v3", credentials=credenciales, cache_discovery=False)


@st.cache_data(ttl=60, show_spinner=False)
def listar_csv(folder_id: str) -> list[dict]:
    """Devuelve los CSV de la carpeta, del más reciente al más antiguo."""
    consulta = (
        f"'{folder_id}' in parents and trashed = false "
        "and (mimeType = 'text/csv' or name contains '.csv')"
    )
    respuesta = (
        _servicio()
        .files()
        .list(
            q=consulta,
            orderBy="modifiedTime desc",
            fields="files(id, name, modifiedTime)",
            pageSize=50,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        )
        .execute()
    )
    return respuesta.get("files", [])


@st.cache_data(ttl=300, show_spinner=False)
def descargar(file_id: str, modified_time: str) -> bytes:
    """Descarga el archivo. modified_time forma parte de la caché: si el archivo cambia, se vuelve a bajar."""
    solicitud = _servicio().files().get_media(fileId=file_id, supportsAllDrives=True)
    buffer = io.BytesIO()
    descargador = MediaIoBaseDownload(buffer, solicitud)
    terminado = False
    while not terminado:
        _, terminado = descargador.next_chunk()
    return buffer.getvalue()
