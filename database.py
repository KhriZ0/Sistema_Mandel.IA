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


def _limpiar_telefono_ve(valor: str) -> str | None:
    digitos = "".join(ch for ch in str(valor or "") if ch.isdigit())[:11]
    return digitos if digitos else None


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


def listar_estudiantes_bd() -> dict:
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            """
            SELECT
                cedula,
                nombre,
                apellido,
                TO_CHAR(fecha_nacimiento, 'YYYY-MM-DD') AS fecha_nacimiento,
                direccion,
                grado_cursando,
                codigo_grupo,
                foto,
                sexo,
                telefono_representante,
                telefono_estudiante,
                estado_estudiante,
                asignatura_pendiente
            FROM public.estudiantes
            ORDER BY apellido ASC NULLS LAST, nombre ASC NULLS LAST, cedula ASC;
            """
        )
        filas = cursor.fetchall()
    except Exception as exc:
        return {
            "ok": False,
            "mensaje": f"No se pudieron consultar los estudiantes: {exc}",
            "estudiantes": [],
        }
    finally:
        cursor.close()
        conn.close()

    estudiantes = []
    for fila in filas:
        estado_texto = str(fila.get("estado_estudiante") or "ACTIVO").strip().upper()
        estudiantes.append(
            {
                "cedula": str(fila.get("cedula") or "").strip(),
                "nombre": str(fila.get("nombre") or "").strip(),
                "apellido": str(fila.get("apellido") or "").strip(),
                "fecha_nacimiento": fila.get("fecha_nacimiento") or "",
                "direccion": str(fila.get("direccion") or "").strip(),
                "grado_cursando": str(fila.get("grado_cursando") or "").strip(),
                "codigo_grupo": str(fila.get("codigo_grupo") or "").strip(),
                "foto": str(fila.get("foto") or "").strip(),
                "sexo": str(fila.get("sexo") or "").strip(),
                "telefono_representante": str(fila.get("telefono_representante") or "").strip(),
                "telefono_estudiante": str(fila.get("telefono_estudiante") or "").strip(),
                "estado_estudiante": estado_texto,
                "estado": estado_texto != "INACTIVO",
                "asignatura_pendiente": str(fila.get("asignatura_pendiente") or "").strip(),
            }
        )

    return {"ok": True, "estudiantes": estudiantes}


def guardar_estudiante_bd(datos: dict) -> dict:
    datos = datos or {}
    cedula = str(datos.get("cedula") or "").strip().upper()
    nombre = str(datos.get("nombre") or "").strip()
    apellido = str(datos.get("apellido") or "").strip()
    fecha_nacimiento = str(datos.get("fecha_nacimiento") or "").strip()

    if not cedula or not nombre or not apellido or not fecha_nacimiento:
        return {
            "ok": False,
            "mensaje": "Cédula, nombres, apellidos y fecha de nacimiento son obligatorios.",
        }

    direccion = str(datos.get("direccion") or "").strip() or None
    grado_cursando = str(datos.get("grado_cursando") or "").strip()[:20] or None
    codigo_grupo = str(datos.get("codigo_grupo") or "").strip().upper()[:10] or None
    sexo = str(datos.get("sexo") or "").strip()[:50] or None
    tel_estudiante = _limpiar_telefono_ve(datos.get("telefono_estudiante"))
    tel_representante = _limpiar_telefono_ve(datos.get("telefono_representante"))
    asignatura_pendiente = str(datos.get("asignatura_pendiente") or "").strip()[:20] or None
    estado_estudiante = str(datos.get("estado_estudiante") or "ACTIVO").strip().upper()[:20] or "ACTIVO"

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            """
            INSERT INTO public.estudiantes (
                cedula,
                nombre,
                apellido,
                fecha_nacimiento,
                direccion,
                grado_cursando,
                codigo_grupo,
                sexo,
                telefono_representante,
                telefono_estudiante,
                estado_estudiante,
                asignatura_pendiente
            )
            VALUES (%s, %s, %s, %s::date, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (cedula) DO UPDATE SET
                nombre = EXCLUDED.nombre,
                apellido = EXCLUDED.apellido,
                fecha_nacimiento = EXCLUDED.fecha_nacimiento,
                direccion = EXCLUDED.direccion,
                grado_cursando = EXCLUDED.grado_cursando,
                codigo_grupo = EXCLUDED.codigo_grupo,
                sexo = EXCLUDED.sexo,
                telefono_representante = EXCLUDED.telefono_representante,
                telefono_estudiante = EXCLUDED.telefono_estudiante,
                estado_estudiante = EXCLUDED.estado_estudiante,
                asignatura_pendiente = EXCLUDED.asignatura_pendiente
            RETURNING cedula, nombre, apellido, grado_cursando, codigo_grupo, estado_estudiante;
            """,
            (
                cedula,
                nombre,
                apellido,
                fecha_nacimiento,
                direccion,
                grado_cursando,
                codigo_grupo,
                sexo,
                tel_representante,
                tel_estudiante,
                estado_estudiante,
                asignatura_pendiente,
            ),
        )
        guardado = cursor.fetchone()
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {
            "ok": False,
            "mensaje": f"Error al guardar el estudiante en la base de datos: {exc}",
        }
    finally:
        cursor.close()
        conn.close()

    return {
        "ok": True,
        "mensaje": f"Estudiante {nombre} {apellido} ({cedula}) guardado en la base de datos.",
        "estudiante": dict(guardado) if guardado else {},
    }


def actualizar_estudiante_bd(cedula_original: str, datos: dict) -> dict:
    datos = datos or {}
    cedula_vieja = str(cedula_original or "").strip().upper()
    cedula_nueva = str(datos.get("cedula") or "").strip().upper()
    nombre = str(datos.get("nombre") or "").strip()
    apellido = str(datos.get("apellido") or "").strip()
    fecha_nacimiento = str(datos.get("fecha_nacimiento") or "").strip()

    if not cedula_vieja or not cedula_nueva or not nombre or not apellido or not fecha_nacimiento:
        return {
            "ok": False,
            "mensaje": "Cédula, nombres, apellidos y fecha de nacimiento son obligatorios.",
        }

    direccion = str(datos.get("direccion") or "").strip() or None
    grado_cursando = str(datos.get("grado_cursando") or "").strip()[:20] or None
    codigo_grupo = str(datos.get("codigo_grupo") or "").strip().upper()[:10] or None
    sexo = str(datos.get("sexo") or "").strip()[:50] or None
    tel_estudiante = _limpiar_telefono_ve(datos.get("telefono_estudiante"))
    tel_representante = _limpiar_telefono_ve(datos.get("telefono_representante"))
    asignatura_pendiente = str(datos.get("asignatura_pendiente") or "").strip()[:20] or None
    estado_estudiante = str(datos.get("estado_estudiante") or "ACTIVO").strip().upper()[:20] or "ACTIVO"

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            """
            UPDATE public.estudiantes
            SET
                cedula = %s,
                nombre = %s,
                apellido = %s,
                fecha_nacimiento = %s::date,
                direccion = %s,
                grado_cursando = %s,
                codigo_grupo = %s,
                sexo = %s,
                telefono_representante = %s,
                telefono_estudiante = %s,
                estado_estudiante = %s,
                asignatura_pendiente = %s
            WHERE UPPER(cedula) = %s
            RETURNING cedula, nombre, apellido, grado_cursando, codigo_grupo, estado_estudiante;
            """,
            (
                cedula_nueva,
                nombre,
                apellido,
                fecha_nacimiento,
                direccion,
                grado_cursando,
                codigo_grupo,
                sexo,
                tel_representante,
                tel_estudiante,
                estado_estudiante,
                asignatura_pendiente,
                cedula_vieja,
            ),
        )
        actualizado = cursor.fetchone()
        if not actualizado:
            conn.rollback()
            return {"ok": False, "mensaje": "No se encontró el estudiante original para actualizar."}
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {
            "ok": False,
            "mensaje": f"Error al actualizar el estudiante en la base de datos: {exc}",
        }
    finally:
        cursor.close()
        conn.close()

    return {
        "ok": True,
        "mensaje": f"Datos actualizados para {nombre} {apellido} ({cedula_nueva}).",
        "estudiante": dict(actualizado),
    }


def actualizar_estado_estudiante_bd(cedula: str, activo: bool) -> dict:
    cedula_limpia = str(cedula or "").strip().upper()
    if not cedula_limpia:
        return {"ok": False, "mensaje": "Cédula no válida."}

    nuevo_estado = "ACTIVO" if activo else "INACTIVO"
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            UPDATE public.estudiantes
            SET estado_estudiante = %s
            WHERE UPPER(cedula) = %s;
            """,
            (nuevo_estado, cedula_limpia),
        )
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {"ok": False, "mensaje": f"No se pudo actualizar el estado: {exc}"}
    finally:
        cursor.close()
        conn.close()

    return {"ok": True, "estado_estudiante": nuevo_estado}