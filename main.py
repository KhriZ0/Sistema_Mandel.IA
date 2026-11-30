from pathlib import Path
import eel
from database import validar_credenciales, obtener_usuario_sesion

ROOT_DIR = Path(__file__).parent
PERFIL_APP = ROOT_DIR / ".chrome_profile"
eel.init(str(ROOT_DIR))


@eel.expose
def autenticar_usuario(usuario: str, password: str, rol: str) -> dict:
    return validar_credenciales(usuario, password, rol)


@eel.expose
def obtener_datos_sesion(usuario: str, rol: str = "") -> dict:
    return obtener_usuario_sesion(usuario, rol)


if __name__ == "__main__":
    opciones_app = {
        "size": (1280, 800),
        "shutdown_delay": 3.0,
        "cmdline_args": [
            f"--user-data-dir={PERFIL_APP}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-save-password-bubble",
        ],
    }

    try:
        eel.start("login/login.html", mode="chrome", **opciones_app)
    except EnvironmentError:
        try:
            eel.start("login/login.html", mode="edge", **opciones_app)
        except EnvironmentError:
            eel.start("login/login.html", mode="default", size=(1280, 800), shutdown_delay=3.0)