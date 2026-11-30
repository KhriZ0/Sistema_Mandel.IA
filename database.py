import hashlib
import os
from pathlib import Path
import psycopg2
from psycopg2.extras import RealDictCursor


def _cargar_env():
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        with open(env_path, "r", encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if linea and not linea.startswith("#") and "=" in linea:
                    clave, valor = linea.split("=", 1)
                    os.environ.setdefault(clave.strip(), valor.strip())


_cargar_env()

DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "admin")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "mandelia_db")

DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

RUTAS_POR_PERFIL = {
    "administracion": "/administracion/admin_dashboard.html",
    "docente": "/liceo/liceo_dashboard.html",
    "docente_primaria": "/primaria/primaria_dashboard.html",
}

ETIQUETAS_POR_PERFIL = {
    "administracion": "Administración",
    "docente": "Docente • Media General",
    "docente_primaria": "Docente • Primaria",
}

ROL_POR_NIVEL = {
    "administracion": "administracion",
    "docente": "docente",
    "docente_primaria": "docente_primaria",
}


def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _resolver_nombre_visible(fila: dict) -> str:
    completo = str(fila.get("nombre_completo") or "").strip()
    if completo:
        return completo
    return str(fila.get("nombre_usuario") or "").strip()


def get_connection():
    return psycopg2.connect(DATABASE_URL)


def validar_credenciales(usuario: str, password: str, rol: str) -> dict:
    usuario_limpio = (usuario or "").strip()
    rol_solicitado = (rol or "").strip()

    if not usuario_limpio or not password:
        return {"ok": False, "mensaje": "Debe ingresar usuario y contraseña."}

    destino = RUTAS_POR_PERFIL.get(rol_solicitado)
    if not destino:
        return {"ok": False, "mensaje": "El perfil seleccionado no es válido."}

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            """
            SELECT id_usuario, nombre_usuario, nombre_completo, contrasena, nivel, estado
            FROM public.usuarios
            WHERE LOWER(nombre_usuario) = LOWER(%s)
            LIMIT 1;
            """,
            (usuario_limpio,),
        )
        fila = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()

    if not fila:
        return {"ok": False, "mensaje": "Usuario o contraseña incorrectos."}

    if str(fila.get("estado") or "").strip().upper() != "ACTIVO":
        return {"ok": False, "mensaje": "Este usuario está inactivo."}

    password_bd = str(fila.get("contrasena") or "")
    password_hash = _hash_password(password)
    if password_bd != password and password_bd != password_hash:
        return {"ok": False, "mensaje": "Usuario o contraseña incorrectos."}

    nivel_bd = str(fila.get("nivel") or "").strip()
    rol_esperado = ROL_POR_NIVEL.get(nivel_bd)
    if not rol_esperado or rol_solicitado != rol_esperado:
        return {
            "ok": False,
            "mensaje": "El perfil seleccionado no corresponde al nivel de este usuario.",
        }

    nombre_visible = _resolver_nombre_visible(fila)

    return {
        "ok": True,
        "usuario": nombre_visible,
        "nombre_usuario": fila["nombre_usuario"],
        "nombre_completo": nombre_visible,
        "rol": rol_solicitado,
        "cargo": ETIQUETAS_POR_PERFIL[rol_solicitado],
        "destino": destino,
    }


def obtener_usuario_sesion(usuario: str, rol_solicitado: str = "") -> dict:
    usuario_limpio = (usuario or "").strip()
    rol_limpio = (rol_solicitado or "").strip()

    if not usuario_limpio:
        return {"ok": False, "mensaje": "No hay sesión activa."}

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            """
            SELECT id_usuario, nombre_usuario, nombre_completo, nivel, estado
            FROM public.usuarios
            WHERE LOWER(nombre_usuario) = LOWER(%s)
               OR LOWER(nombre_completo) = LOWER(%s)
            LIMIT 1;
            """,
            (usuario_limpio, usuario_limpio),
        )
        fila = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()

    if not fila:
        return {"ok": False, "mensaje": "El usuario no existe en la base de datos."}

    if str(fila.get("estado") or "").strip().upper() != "ACTIVO":
        return {"ok": False, "mensaje": "El usuario está inactivo."}

    nivel_bd = str(fila.get("nivel") or "").strip()
    rol_esperado = ROL_POR_NIVEL.get(nivel_bd)
    if not rol_esperado:
        return {"ok": False, "mensaje": "Nivel de usuario no válido."}

    rol_efectivo = rol_limpio if rol_limpio in ETIQUETAS_POR_PERFIL else rol_esperado
    nombre_visible = _resolver_nombre_visible(fila)

    return {
        "ok": True,
        "usuario": nombre_visible,
        "nombre_usuario": fila["nombre_usuario"],
        "nombre_completo": nombre_visible,
        "rol": rol_efectivo,
        "cargo": ETIQUETAS_POR_PERFIL[rol_efectivo],
    }