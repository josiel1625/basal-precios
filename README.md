# Precios Bodega F

App de Streamlit que lee el CSV de **Detalle Compras** desde una carpeta de Google Drive y calcula precios de venta:

1. Convierte el costo a MXN si la moneda es USD (tipo de cambio manual o FIX de Banxico).
2. Aplica un recargo adicional a ciertos proveedores (por defecto Vera +4%).
3. Calcula los márgenes que indiques (por defecto 3%, 4.5% y 6%) sobre el costo con recargo.

Permite filtrar por proveedor, buscar y descargar el resultado en CSV o Excel.

## Estructura

```
basal-precios/
├── app.py                         # Interfaz de Streamlit
├── calculos.py                    # Lógica de precios (sin Streamlit)
├── drive.py                       # Lectura de la carpeta de Google Drive
├── requirements.txt
├── .gitignore
└── .streamlit/
    └── secrets.toml.example       # Plantilla de credenciales
```

Si las columnas del CSV cambian de nombre, ajústalas al inicio de `calculos.py` (`COL_COSTO`, `COL_MONEDA`, `COL_PROVEEDOR`).

---

## 1. Subir el código a GitHub

1. Entra a github.com > **New repository**. Nombre: `basal-precios`. Márcalo como **Private**. No agregues README ni .gitignore (ya vienen).
2. En la página del repositorio vacío, haz clic en **uploading an existing file** y arrastra `app.py`, `calculos.py`, `drive.py`, `requirements.txt`, `README.md` y `.gitignore`.
3. La carpeta `.streamlit/` no se puede arrastrar si Windows oculta los archivos que empiezan con punto. No pasa nada: el ejemplo de secrets solo es una referencia y no es necesario en GitHub.
4. **Commit changes**.

Desde la terminal sería:

```bash
cd basal-precios
git init
git add .
git commit -m "App de precios Bodega F"
git branch -M main
git remote add origin https://github.com/TU-USUARIO/basal-precios.git
git push -u origin main
```

## 2. Crear la cuenta de servicio en Google Cloud

La app necesita una "cuenta robot" con permiso de solo lectura sobre la carpeta de Drive.

1. Entra a console.cloud.google.com y crea un proyecto (por ejemplo `basal-precios`).
2. **APIs y servicios > Biblioteca** > busca **Google Drive API** > **Habilitar**.
3. **IAM y administración > Cuentas de servicio > Crear cuenta de servicio**. Nombre: `precios-bodega`. No necesita roles; termina el asistente.
4. Abre la cuenta creada > pestaña **Claves** > **Agregar clave > Crear clave nueva > JSON**. Se descarga un archivo `.json`. Guárdalo en un lugar seguro y **no lo subas a GitHub**.
5. Copia el correo de la cuenta (`precios-bodega@tu-proyecto.iam.gserviceaccount.com`).

> Si al crear la clave aparece un error de política de la organización (`iam.disableServiceAccountKeyCreation`), es porque usas una cuenta de Workspace con restricciones. Usa una cuenta personal de Gmail para el proyecto de Google Cloud.

## 3. Preparar la carpeta de Google Drive

1. En Drive, crea una carpeta (por ejemplo `Basal - Compras CSV`).
2. **Compartir** > pega el correo de la cuenta de servicio > permiso **Lector** > desmarca "Notificar" > **Compartir**.
3. Abre la carpeta y copia su ID de la URL: `https://drive.google.com/drive/folders/`**`1AbCdEf...`**.
4. Sube ahí el CSV de Detalle Compras.

## 4. Publicar en Streamlit Community Cloud

1. Entra a share.streamlit.io e inicia sesión con tu cuenta de GitHub (autoriza el acceso a repositorios privados).
2. **Create app > Deploy a public app from GitHub**. Repositorio: `basal-precios`, rama: `main`, archivo principal: `app.py`.
3. Abre **Advanced settings > Secrets** y pega el contenido de `secrets.toml.example` con tus datos:
   - `drive_folder_id`: el ID del paso 3.
   - `[gcp_service_account]`: copia cada campo del JSON descargado. En `private_key` pega la clave completa entre las triples comillas, con sus saltos de línea.
   - `app_password` (opcional): la contraseña para entrar.
   - `banxico_token` (opcional): token de la API SIE de Banxico para el botón de FIX. Se pide gratis en el portal SIE API de Banxico.
4. **Deploy**. En uno o dos minutos tendrás la URL `https://basal-precios.streamlit.app` (o similar).
5. Para restringir quién la ve: en la app, **Settings > Sharing** > hazla privada e invita los correos autorizados. Esto se suma a la contraseña.

## 5. Uso diario

1. Descarga el CSV actualizado y súbelo a la carpeta de Drive (puedes reemplazar el anterior o dejar varios).
2. Abre la app y presiona **Actualizar**. Toma el archivo más reciente por defecto; puedes elegir otro en la lista.
3. Ajusta tipo de cambio, márgenes o recargo en la barra lateral y descarga el resultado.

Si Drive no está configurado, la app muestra solo la opción **Subir archivo**.

## Correr en tu computadora

```bash
pip install -r requirements.txt
copy .streamlit\secrets.toml.example .streamlit\secrets.toml   # y llena tus datos
streamlit run app.py
```
