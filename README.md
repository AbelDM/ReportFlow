# ReportFlow

Aplicación de escritorio para Windows desarrollada en Python con **CustomTkinter** y **SQLite3** para registrar actividades de proyectos, organizarlas en carpetas, filtrarlas en tiempo real y generar informes profesionales en **Word (.docx)** y **Excel (.xlsx)**.

**Autor:** Abel Daza  
**Versión:** 1.0.0

---

## Características principales

- **Organización jerárquica:** Carpetas (áreas o periodos), Proyectos dentro de cada carpeta y Categorías editables (con 10 categorías precargadas por defecto).
- **Dashboard moderno (Claro / Oscuro):** Sidebar con árbol desplegable de carpetas/proyectos, 3 tarjetas KPI en vivo y tabla ordenable por columnas.
- **Filtros en tiempo real:** Búsqueda libre (título, indicador, observaciones), filtro por Carpeta, Proyecto dinámico, Categoría y rango de fechas (`DD/MM/YYYY`) con calendario en español.
- **Gestión rápida de actividades:** Crear, Editar, Duplicar y Eliminar registros con enlace de evidencia clicable (URL web o archivo/carpeta local).
- **Exportación a Word (`.docx`):** Orientación horizontal (`Landscape`), encabezado institucional editable, resumen ejecutivo con tabla por categoría, encabezados repetidos en cada página e **hipervínculos reales clicables**.
- **Exportación a PDF (`.pdf`):** Informe horizontal generado 100 % offline con ReportLab, resumen ejecutivo, tabla detallada con encabezados repetidos e **hipervínculos clicables**.
- **Exportación a Excel (`.xlsx`):** Hoja `Actividades` (con encabezados estilizados, autofiltros, columnas autoajustadas e hipervínculos reales) y hoja `Resumen` (conteo por categoría y por proyecto).
- **Recordatorios diarios programables:** Pregunta durante el día si tienes actividades por reportar, permitiendo elegir cuántas veces al día (1 a 6) o definir horarios exactos personalizados.
- **Actualizaciones automáticas (GitHub Releases):** Verifica en segundo plano al iniciar si hay una nueva versión en `AbelDM/ReportFlow`, muestra las novedades y descarga/ejecuta el instalador conservando intacta tu base de datos.
- **Base de datos local y respaldos:** Almacenamiento 100 % offline en `%APPDATA%\ReportFlow\reportflow.db`, con respaldo y restauración manual desde la interfaz.

---

## Estructura del proyecto

```text
ReportFlow/
├── main.py                     # Punto de entrada con AppUserModelID para Windows
├── requirements.txt            # Dependencias del proyecto
├── build.bat                   # Script automatizado para compilar con PyInstaller
├── installer.iss               # Script de Inno Setup para generar ReportFlow_Setup.exe
├── assets/
│   ├── app_icon.ico            # Ícono multi-resolución (16 a 256 px)
│   └── app_icon.png            # Logotipo PNG (256x256)
├── database/
│   └── db_manager.py           # Esquema SQLite, CRUD, KPIs y backup/restauración
├── ui/
│   ├── app.py                  # Ventana principal (Dashboard)
│   ├── sidebar.py              # Navegación lateral por carpetas/proyectos
│   ├── activity_modal.py       # Modal crear / editar / duplicar actividad
│   ├── settings_modal.py       # Ajustes, carpetas, proyectos, categorías y backup
│   └── theme.py                # Paleta Claro/Oscuro y selector de fecha
├── exporters/
│   ├── docx_exporter.py        # Exportador Word (.docx) con hipervínculos XML
│   ├── pdf_exporter.py         # Exportador PDF (.pdf) con ReportLab e hipervínculos
│   └── xlsx_exporter.py        # Exportador Excel (.xlsx) con autofiltros y resumen
└── utils/
    ├── version.py              # Constantes APP_VERSION y GITHUB_REPO
    ├── updater.py              # Verificación y descarga desde GitHub Releases
    ├── reminders.py            # Programación y control de recordatorios diarios
    ├── helpers.py              # Rutas PyInstaller, fechas, validaciones y enlaces
    └── generate_icon.py        # Generador automático de los íconos con Pillow
```

---

## Ejecución en desarrollo

### 1. Requisitos
- Windows 10 / 11
- Python 3.11 o superior

### 2. Instalar dependencias
```powershell
python -m pip install -r requirements.txt
```

### 3. (Opcional) Regenerar íconos
```powershell
python utils\generate_icon.py
```

### 4. Ejecutar ReportFlow
```powershell
python main.py
```

---

## Compilación y creación del instalador de Windows

### 1. Generar el ejecutable (`dist\ReportFlow\ReportFlow.exe`)
Ejecuta `build.bat` (doble clic o desde PowerShell/CMD):
```powershell
.\build.bat
```
El script regenera los íconos, limpia compilaciones previas y ejecuta:
```cmd
pyinstaller --noconfirm --onedir --windowed --collect-all customtkinter --hidden-import babel.numbers --icon="assets/app_icon.ico" --add-data "assets;assets" --name "ReportFlow" main.py
```

### 2. Generar el instalador tradicional (`ReportFlow_Setup.exe`)
1. Instala [Inno Setup 6](https://jrsoftware.org/isinfo.php).
2. Abre `installer.iss` con Inno Setup Compiler y haz clic en **Build → Compile** (o desde consola con `ISCC.exe installer.iss`).
3. El instalador final se generará en `installer_output\ReportFlow_Setup.exe`.

---

## Almacenamiento de datos y modo portable

- Por defecto, la base de datos se guarda en:
  `%APPDATA%\ReportFlow\reportflow.db`
- **Modo portable (opcional):** Si deseas que el ejecutable compilado guarde la base de datos junto a la aplicación, crea un archivo vacío llamado `portable.flag` junto a `ReportFlow.exe`; los datos se guardarán en `data\reportflow.db`.
- Desde **Configuración / Respaldo → Respaldo BD** puedes crear copias de seguridad `.db` y restaurarlas en cualquier momento.
