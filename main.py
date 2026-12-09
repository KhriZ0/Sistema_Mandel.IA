from pathlib import Path
import shutil
import eel
from database import (
    validar_credenciales,
    obtener_usuario_sesion,
    obtener_estado_periodo_academico,
    guardar_periodo_academico_bd,
    listar_secciones_primaria_bd,
    guardar_seccion_primaria_bd,
    asignar_estudiantes_seccion_primaria_bd,
    asignar_docente_seccion_primaria_bd,
    evaluar_reinscripcion_estudiante_bd,
    listar_estudiantes_bd,
    guardar_estudiante_bd,
    actualizar_estado_estudiante_bd,
    actualizar_estudiante_bd,
    listar_docentes_bd,
    guardar_docente_bd,
    actualizar_docente_bd,
)

ROOT_DIR = Path(__file__).parent
PERFIL_APP = ROOT_DIR / ".chrome_profile"
eel.init(str(ROOT_DIR))


@eel.expose
def autenticar_usuario(usuario: str, password: str, rol: str) -> dict:
    return validar_credenciales(usuario, password, rol)


@eel.expose
def obtener_datos_sesion(usuario: str, rol: str = "") -> dict:
    return obtener_usuario_sesion(usuario, rol)


@eel.expose
def obtener_estado_periodo(confirmar_reloj: bool = False) -> dict:
    return obtener_estado_periodo_academico(confirmar_reloj=confirmar_reloj)


@eel.expose
def guardar_periodo_academico(datos: dict) -> dict:
    return guardar_periodo_academico_bd(datos)


@eel.expose
def listar_secciones_primaria() -> dict:
    return listar_secciones_primaria_bd()


@eel.expose
def guardar_seccion_primaria(datos: dict) -> dict:
    return guardar_seccion_primaria_bd(datos)


@eel.expose
def asignar_estudiantes_seccion_primaria(id_seccion: str) -> dict:
    return asignar_estudiantes_seccion_primaria_bd(id_seccion)


@eel.expose
def asignar_docente_seccion_primaria(id_seccion: str, cedula_docente: str) -> dict:
    return asignar_docente_seccion_primaria_bd(id_seccion, cedula_docente)


@eel.expose
def evaluar_reinscripcion_estudiante(cedula: str) -> dict:
    return evaluar_reinscripcion_estudiante_bd(cedula)


@eel.expose
def listar_estudiantes() -> dict:
    return listar_estudiantes_bd()


@eel.expose
def guardar_estudiante(datos: dict) -> dict:
    return guardar_estudiante_bd(datos)


@eel.expose
def actualizar_estado_estudiante(cedula: str, activo: bool) -> dict:
    return actualizar_estado_estudiante_bd(cedula, activo)


@eel.expose
def actualizar_estudiante(cedula_original: str, datos: dict) -> dict:
    return actualizar_estudiante_bd(cedula_original, datos)


@eel.expose
def listar_docentes() -> dict:
    return listar_docentes_bd()


@eel.expose
def guardar_docente(datos: dict) -> dict:
    return guardar_docente_bd(datos)


@eel.expose
def actualizar_docente(cedula_original: str, datos: dict) -> dict:
    return actualizar_docente_bd(cedula_original, datos)


if __name__ == "__main__":
    if PERFIL_APP.exists():
        shutil.rmtree(PERFIL_APP, ignore_errors=True)

    opciones_app = {
        "size": (1280, 800),
        "shutdown_delay": 3.0,
        "cmdline_args": [
            f"--user-data-dir={PERFIL_APP}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-save-password-bubble",
            "--disable-autofill-keyboard-accessory-view",
            "--password-store=basic",
            "--disable-features=PasswordManagerOnboarding,AutofillServerCommunication,OfferToSavePasswords",
        ],
    }

    try:
        eel.start("login/login.html", mode="chrome", **opciones_app)
    except EnvironmentError:
        try:
            eel.start("login/login.html", mode="edge", **opciones_app)
        except EnvironmentError:
            eel.start("login/login.html", mode="default", size=(1280, 800), shutdown_delay=3.0)