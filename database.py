import hashlib
import os
from pathlib import Path
import re
import unicodedata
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
    return hashlib.sha256(str(password or "").encode("utf-8")).hexdigest()


def _resolver_nombre_visible(fila: dict) -> str:
    completo = str(fila.get("nombre_completo") or "").strip()
    if completo:
        return completo
    return str(fila.get("nombre_usuario") or "").strip()


def _limpiar_telefono_ve(valor: str) -> str | None:
    digitos = "".join(ch for ch in str(valor or "") if ch.isdigit())[:11]
    return digitos if digitos else None


def _solo_digitos_cedula(cedula_raw: str) -> str:
    return "".join(ch for ch in str(cedula_raw or "") if ch.isdigit())[:9]


def _normalizar_cedula_ve_ext(cedula_raw: str, nacionalidad_raw: str = "") -> tuple[str, str]:
    texto = str(cedula_raw or "").strip().upper()
    prefijo = (
        "E"
        if (
            str(nacionalidad_raw or "").strip().lower().startswith("ext")
            or texto.startswith("E-")
            or texto.startswith("E")
        )
        else "V"
    )
    digitos = _solo_digitos_cedula(texto)
    cedula_formateada = f"{prefijo}-{digitos}" if digitos else ""
    nacionalidad_texto = "Extranjero" if prefijo == "E" else "Venezolano"
    return cedula_formateada[:10], nacionalidad_texto


def _cargo_desde_nivel(nivel: str) -> str:
    n = str(nivel or "").strip().lower()
    if n == "primaria":
        return "Docente - Primaria"
    if n == "ambos":
        return "Docente - Integral"
    return "Docente - Liceo"


def _inferir_nivel_docente(asignatura_impartida: str, cargo: str) -> str:
    texto = f"{asignatura_impartida or ''} {cargo or ''}".lower()
    if "integral" in texto or "ambos" in texto:
        return "Ambos"
    if "primaria" in texto or "aula" in texto:
        return "Primaria"
    return "Liceo"


def _es_docente_integral_para_usuario(cursor, fila_usuario: dict, nombre_visible: str) -> bool:
    password_hash = str(fila_usuario.get("contrasena") or "").strip()
    limpio = str(nombre_visible or "").strip().lower()

    try:
        cursor.execute(
            """
            SELECT cedula, nombre, apellido, asignatura_impartida, cargo
            FROM public.empleados;
            """
        )
        empleados = cursor.fetchall()
        for emp in empleados:
            ced = str(emp.get("cedula") or "").strip().upper()
            dig = _solo_digitos_cedula(ced)
            nom_ap = f"{emp.get('nombre') or ''} {emp.get('apellido') or ''}".strip().lower()
            ap_nom = f"{emp.get('apellido') or ''}, {emp.get('nombre') or ''}".strip().lower()

            coincide_clave = bool(password_hash) and (
                (dig and _hash_password(dig) == password_hash)
                or (ced and _hash_password(ced) == password_hash)
            )
            coincide_nombre = bool(limpio) and (limpio == nom_ap or limpio == ap_nom)

            if coincide_clave or coincide_nombre:
                return _inferir_nivel_docente(emp.get("asignatura_impartida"), emp.get("cargo")) == "Ambos"
    except Exception:
        return False

    return False


def _slug_minusculas(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFD", str(texto or ""))
    sin_acentos = "".join(ch for ch in sin_acentos if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]", "", sin_acentos.lower())


def _generar_usuario_docente(cursor, nombre: str, fecha_nacimiento: str) -> str:
    primer_nombre = str(nombre or "").strip().split()[0] if str(nombre or "").strip() else "docente"
    base_usuario = _slug_minusculas(primer_nombre) or "docente"
    match_anio = re.match(r"^(\d{4})-", str(fecha_nacimiento or "").strip())
    dos_digitos_anio = match_anio.group(1)[-2:] if match_anio else "00"
    candidato = f"{base_usuario}{dos_digitos_anio}"[:50]

    cursor.execute(
        "SELECT 1 FROM public.usuarios WHERE LOWER(nombre_usuario) = LOWER(%s) LIMIT 1;",
        (candidato,),
    )
    if not cursor.fetchone():
        return candidato

    contador = 1
    while True:
        sufijo = str(contador)
        pref = candidato[: max(1, 50 - len(sufijo))]
        propuesto = f"{pref}{sufijo}"
        cursor.execute(
            "SELECT 1 FROM public.usuarios WHERE LOWER(nombre_usuario) = LOWER(%s) LIMIT 1;",
            (propuesto,),
        )
        if not cursor.fetchone():
            return propuesto
        contador += 1


def _nivel_usuario_desde_docente(nivel: str) -> str:
    nivel_limpio = str(nivel or "").strip().lower()
    if nivel_limpio == "primaria":
        return "docente_primaria"
    return "docente"


def _crear_o_actualizar_usuario_docente(
    cursor,
    nombre: str,
    apellido: str,
    fecha_nacimiento: str,
    cedula: str,
    nivel: str,
) -> tuple[str, str]:
    nivel_usuario = _nivel_usuario_desde_docente(nivel)
    nombre_completo = f"{nombre} {apellido}".strip()[:120]
    clave_numerica = _solo_digitos_cedula(cedula) or cedula.strip()
    password_hash = _hash_password(clave_numerica)
    hash_con_prefijo = _hash_password(cedula.strip()) if cedula.strip() != clave_numerica else ""

    existente = None
    if hash_con_prefijo:
        cursor.execute(
            "SELECT id_usuario, nombre_usuario FROM public.usuarios WHERE contrasena = %s LIMIT 1;",
            (hash_con_prefijo,),
        )
        existente = cursor.fetchone()

    if not existente:
        cursor.execute(
            "SELECT id_usuario, nombre_usuario FROM public.usuarios WHERE contrasena = %s LIMIT 1;",
            (password_hash,),
        )
        existente = cursor.fetchone()

    if existente:
        try:
            cursor.execute(
                """
                UPDATE public.usuarios
                SET nombre_completo = %s,
                    contrasena = %s,
                    nivel = %s,
                    estado = 'ACTIVO'
                WHERE id_usuario = %s;
                """,
                (nombre_completo, password_hash, nivel_usuario, existente["id_usuario"]),
            )
        except Exception:
            cursor.execute(
                """
                UPDATE public.usuarios
                SET contrasena = %s,
                    nivel = %s,
                    estado = 'ACTIVO'
                WHERE id_usuario = %s;
                """,
                (password_hash, nivel_usuario, existente["id_usuario"]),
            )
        return str(existente["nombre_usuario"]), clave_numerica

    usuario_generado = _generar_usuario_docente(cursor, nombre, fecha_nacimiento)
    try:
        cursor.execute(
            """
            INSERT INTO public.usuarios (nombre_usuario, nombre_completo, contrasena, nivel, estado)
            VALUES (%s, %s, %s, %s, 'ACTIVO');
            """,
            (usuario_generado, nombre_completo, password_hash, nivel_usuario),
        )
    except Exception:
        cursor.execute(
            """
            INSERT INTO public.usuarios (nombre_usuario, contrasena, nivel, estado)
            VALUES (%s, %s, %s, 'ACTIVO');
            """,
            (usuario_generado, password_hash, nivel_usuario),
        )
    return usuario_generado, clave_numerica


def get_connection():
    return psycopg2.connect(DATABASE_URL)


def _password_valida(password_ingresada: str, password_bd: str) -> bool:
    raw = str(password_ingresada or "")
    bd = str(password_bd or "")
    if not raw or not bd:
        return False
    if raw == bd or _hash_password(raw) == bd:
        return True
    digitos = _solo_digitos_cedula(raw)
    if digitos and _hash_password(digitos) == bd:
        return True
    return False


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
        if not fila:
            return {"ok": False, "mensaje": "Usuario o contraseña incorrectos."}

        if str(fila.get("estado") or "").strip().upper() != "ACTIVO":
            return {"ok": False, "mensaje": "Este usuario está inactivo."}

        if not _password_valida(password, fila.get("contrasena")):
            return {"ok": False, "mensaje": "Usuario o contraseña incorrectos."}

        nivel_bd = str(fila.get("nivel") or "").strip()
        rol_esperado = ROL_POR_NIVEL.get(nivel_bd)
        if not rol_esperado:
            return {"ok": False, "mensaje": "El nivel del usuario no es válido."}

        nombre_visible = _resolver_nombre_visible(fila)
        es_integral = _es_docente_integral_para_usuario(cursor, fila, nombre_visible)

        permite_rol = rol_solicitado == rol_esperado or (
            es_integral
            and rol_esperado in ("docente", "docente_primaria")
            and rol_solicitado in ("docente", "docente_primaria")
        )

        if not permite_rol:
            return {
                "ok": False,
                "mensaje": "El perfil seleccionado no corresponde al nivel de este usuario.",
            }
    finally:
        cursor.close()
        conn.close()

    return {
        "ok": True,
        "usuario": nombre_visible,
        "nombre_usuario": fila["nombre_usuario"],
        "nombre_completo": nombre_visible,
        "rol": rol_solicitado,
        "es_integral": es_integral,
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
            SELECT id_usuario, nombre_usuario, nombre_completo, contrasena, nivel, estado
            FROM public.usuarios
            WHERE LOWER(nombre_usuario) = LOWER(%s)
               OR LOWER(nombre_completo) = LOWER(%s)
            LIMIT 1;
            """,
            (usuario_limpio, usuario_limpio),
        )
        fila = cursor.fetchone()
        if not fila:
            return {"ok": False, "mensaje": "El usuario no existe en la base de datos."}

        if str(fila.get("estado") or "").strip().upper() != "ACTIVO":
            return {"ok": False, "mensaje": "El usuario está inactivo."}

        nivel_bd = str(fila.get("nivel") or "").strip()
        rol_esperado = ROL_POR_NIVEL.get(nivel_bd)
        if not rol_esperado:
            return {"ok": False, "mensaje": "Nivel de usuario no válido."}

        nombre_visible = _resolver_nombre_visible(fila)
        es_integral = _es_docente_integral_para_usuario(cursor, fila, nombre_visible)

        if rol_limpio in ETIQUETAS_POR_PERFIL and (
            rol_limpio == rol_esperado
            or (
                es_integral
                and rol_esperado in ("docente", "docente_primaria")
                and rol_limpio in ("docente", "docente_primaria")
            )
        ):
            rol_efectivo = rol_limpio
        else:
            rol_efectivo = rol_esperado
    finally:
        cursor.close()
        conn.close()

    return {
        "ok": True,
        "usuario": nombre_visible,
        "nombre_usuario": fila["nombre_usuario"],
        "nombre_completo": nombre_visible,
        "rol": rol_efectivo,
        "es_integral": es_integral,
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


def listar_docentes_bd() -> dict:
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
                telefono,
                correo,
                cargo,
                sexo,
                grado_academico,
                estado_laboral,
                asignatura_impartida
            FROM public.empleados
            ORDER BY apellido ASC NULLS LAST, nombre ASC NULLS LAST, cedula ASC;
            """
        )
        filas = cursor.fetchall()
    except Exception as exc:
        return {
            "ok": False,
            "mensaje": f"No se pudieron consultar los docentes: {exc}",
            "docentes": [],
        }
    finally:
        cursor.close()
        conn.close()

    docentes = []
    for fila in filas:
        estado_texto = str(fila.get("estado_laboral") or "ACTIVO").strip().upper()
        activo = estado_texto != "INACTIVO" and estado_texto != "DESHABILITADO"
        cedula_str = str(fila.get("cedula") or "").strip().upper()
        nacionalidad = "Extranjero" if cedula_str.startswith("E") else "Venezolano"
        asig_str = str(fila.get("asignatura_impartida") or "").strip()
        cargo_bd = str(fila.get("cargo") or "").strip()
        nivel_inferido = _inferir_nivel_docente(asig_str, cargo_bd)
        cargo_visible = _cargo_desde_nivel(nivel_inferido)

        docentes.append(
            {
                "cedula": cedula_str,
                "nacionalidad": nacionalidad,
                "nombre": str(fila.get("nombre") or "").strip(),
                "apellido": str(fila.get("apellido") or "").strip(),
                "fecha_nacimiento": fila.get("fecha_nacimiento") or "",
                "direccion": str(fila.get("direccion") or "").strip(),
                "telefono": str(fila.get("telefono") or "").strip(),
                "correo": str(fila.get("correo") or "").strip(),
                "cargo": cargo_visible,
                "sexo": str(fila.get("sexo") or "").strip(),
                "grado_academico": str(fila.get("grado_academico") or "").strip(),
                "estado_laboral": "ACTIVO" if activo else "INACTIVO",
                "estado": activo,
                "nivel": nivel_inferido,
                "asignatura_impartida": asig_str,
            }
        )

    return {"ok": True, "docentes": docentes}


def guardar_docente_bd(datos: dict) -> dict:
    datos = datos or {}
    cedula, nacionalidad = _normalizar_cedula_ve_ext(
        datos.get("cedula"),
        datos.get("nacionalidad"),
    )
    nombre = str(datos.get("nombre") or "").strip()
    apellido = str(datos.get("apellido") or "").strip()
    fecha_nacimiento = str(datos.get("fecha_nacimiento") or "").strip() or "1990-01-01"
    direccion = str(datos.get("direccion") or "").strip() or "No registrada"
    telefono = _limpiar_telefono_ve(datos.get("telefono")) or "00000000000"
    correo = str(datos.get("correo") or "").strip()[:100] or "sin.correo@mandelia.edu.ve"
    nivel = str(datos.get("nivel") or "").strip() or "Liceo"
    cargo = _cargo_desde_nivel(nivel)[:50]
    sexo = str(datos.get("sexo") or "").strip() or "No especificado"
    grado_academico = str(datos.get("grado_academico") or "").strip()[:50] or None
    asignatura_impartida = nivel[:500]
    estado_laboral = str(datos.get("estado_laboral") or "ACTIVO").strip().upper()[:100] or "ACTIVO"

    if not cedula or not nombre or not apellido:
        return {
            "ok": False,
            "mensaje": "Cédula, nombres y apellidos son obligatorios para registrar el docente.",
        }

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    clave_numerica = _solo_digitos_cedula(cedula) or cedula

    try:
        cursor.execute(
            """
            INSERT INTO public.empleados (
                cedula,
                nombre,
                apellido,
                fecha_nacimiento,
                direccion,
                telefono,
                correo,
                cargo,
                sexo,
                grado_academico,
                estado_laboral,
                asignatura_impartida
            )
            VALUES (%s, %s, %s, %s::date, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (cedula) DO UPDATE SET
                nombre = EXCLUDED.nombre,
                apellido = EXCLUDED.apellido,
                fecha_nacimiento = EXCLUDED.fecha_nacimiento,
                direccion = EXCLUDED.direccion,
                telefono = EXCLUDED.telefono,
                correo = EXCLUDED.correo,
                cargo = EXCLUDED.cargo,
                sexo = EXCLUDED.sexo,
                grado_academico = EXCLUDED.grado_academico,
                estado_laboral = EXCLUDED.estado_laboral,
                asignatura_impartida = EXCLUDED.asignatura_impartida
            RETURNING cedula, nombre, apellido, cargo, estado_laboral;
            """,
            (
                cedula,
                nombre,
                apellido,
                fecha_nacimiento,
                direccion,
                telefono,
                correo,
                cargo,
                sexo,
                grado_academico,
                estado_laboral,
                asignatura_impartida,
            ),
        )
        guardado = cursor.fetchone()
        usuario_creado, clave_numerica = _crear_o_actualizar_usuario_docente(
            cursor,
            nombre=nombre,
            apellido=apellido,
            fecha_nacimiento=fecha_nacimiento,
            cedula=cedula,
            nivel=nivel,
        )
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {
            "ok": False,
            "mensaje": f"Error al guardar el docente en la base de datos: {exc}",
        }
    finally:
        cursor.close()
        conn.close()

    return {
        "ok": True,
        "mensaje": (
            f"Docente {nombre} {apellido} ({cedula} • {nacionalidad} • {cargo}) guardado. "
            f"Usuario: {usuario_creado} (clave: {clave_numerica})."
        ),
        "usuario_generado": usuario_creado,
        "docente": dict(guardado) if guardado else {},
    }


def actualizar_docente_bd(cedula_original: str, datos: dict) -> dict:
    datos = datos or {}
    cedula_vieja, _ = _normalizar_cedula_ve_ext(cedula_original, "")
    cedula_nueva, nacionalidad = _normalizar_cedula_ve_ext(
        datos.get("cedula"),
        datos.get("nacionalidad"),
    )
    nombre = str(datos.get("nombre") or "").strip()
    apellido = str(datos.get("apellido") or "").strip()

    if not cedula_vieja or not cedula_nueva or not nombre or not apellido:
        return {
            "ok": False,
            "mensaje": "Cédula, nombres y apellidos son obligatorios para actualizar el docente.",
        }

    fecha_nacimiento = str(datos.get("fecha_nacimiento") or "").strip() or "1990-01-01"
    direccion = str(datos.get("direccion") or "").strip() or "No registrada"
    telefono = _limpiar_telefono_ve(datos.get("telefono")) or "00000000000"
    correo = str(datos.get("correo") or "").strip()[:100] or "sin.correo@mandelia.edu.ve"
    nivel = str(datos.get("nivel") or "").strip() or "Liceo"
    cargo = _cargo_desde_nivel(nivel)[:50]
    sexo = str(datos.get("sexo") or "").strip() or "No especificado"
    grado_academico = str(datos.get("grado_academico") or "").strip()[:50] or None
    asignatura_impartida = nivel[:500]
    estado_laboral = str(datos.get("estado_laboral") or "ACTIVO").strip().upper()[:100] or "ACTIVO"

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            """
            UPDATE public.empleados
            SET
                cedula = %s,
                nombre = %s,
                apellido = %s,
                fecha_nacimiento = %s::date,
                direccion = %s,
                telefono = %s,
                correo = %s,
                cargo = %s,
                sexo = %s,
                grado_academico = %s,
                estado_laboral = %s,
                asignatura_impartida = %s
            WHERE UPPER(cedula) = %s
            RETURNING cedula, nombre, apellido, cargo, estado_laboral;
            """,
            (
                cedula_nueva,
                nombre,
                apellido,
                fecha_nacimiento,
                direccion,
                telefono,
                correo,
                cargo,
                sexo,
                grado_academico,
                estado_laboral,
                asignatura_impartida,
                cedula_vieja,
            ),
        )
        actualizado = cursor.fetchone()
        if not actualizado:
            conn.rollback()
            return {"ok": False, "mensaje": "No se encontró el docente original para actualizar."}
        usuario_asignado, clave_numerica = _crear_o_actualizar_usuario_docente(
            cursor,
            nombre=nombre,
            apellido=apellido,
            fecha_nacimiento=fecha_nacimiento,
            cedula=cedula_nueva,
            nivel=nivel,
        )
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {
            "ok": False,
            "mensaje": f"Error al actualizar el docente en la base de datos: {exc}",
        }
    finally:
        cursor.close()
        conn.close()

    return {
        "ok": True,
        "mensaje": (
            f"Datos actualizados para {nombre} {apellido} ({cedula_nueva} • {nacionalidad} • {cargo}). "
            f"Usuario: {usuario_asignado} (clave: {clave_numerica})."
        ),
        "docente": dict(actualizado),
    }