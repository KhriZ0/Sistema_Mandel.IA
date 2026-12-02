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
    return hashlib.sha256(str(password or "").encode("utf-8")).hexdigest()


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
    return cedula_formateada[:12], nacionalidad_texto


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


def _resolver_rol_desde_usuario_y_empleado(fila_usuario: dict, empleado: dict | None) -> tuple[str | None, bool]:
    nivel_bd = str(fila_usuario.get("nivel") or "").strip().lower()
    rol_usuario = ROL_POR_NIVEL.get(nivel_bd)

    cargo = str((empleado or {}).get("cargo") or "").strip().lower()
    asignatura = str((empleado or {}).get("asignatura_impartida") or "").strip().lower()
    texto_emp = f"{cargo} {asignatura}"

    es_integral = "integral" in texto_emp or "ambos" in texto_emp

    if "admin" in cargo or "directivo" in cargo or "coordin" in cargo:
        rol_empleado = "administracion"
    elif es_integral:
        rol_empleado = rol_usuario if rol_usuario in ("docente", "docente_primaria") else "docente"
    elif "primaria" in texto_emp or "aula" in texto_emp:
        rol_empleado = "docente_primaria"
    elif "docente" in texto_emp or "liceo" in texto_emp or "media general" in texto_emp:
        rol_empleado = "docente"
    else:
        rol_empleado = None

    if rol_usuario and rol_empleado:
        if rol_usuario != rol_empleado and not es_integral:
            return None, False
        return rol_empleado, es_integral

    if rol_usuario:
        return rol_usuario, es_integral

    return rol_empleado, es_integral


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


def _buscar_empleado_por_cedula(cursor, cedula_o_usuario: str, contrasena_hash: str = "") -> dict | None:
    digitos = _solo_digitos_cedula(cedula_o_usuario)
    if digitos:
        cursor.execute(
            """
            SELECT cedula, nombre, apellido, cargo, estado_laboral, asignatura_impartida
            FROM public.empleados
            WHERE REGEXP_REPLACE(COALESCE(cedula, ''), '\\D', '', 'g') = %s
            LIMIT 1;
            """,
            (digitos,),
        )
        empleado = cursor.fetchone()
        if empleado:
            return empleado

    if contrasena_hash:
        cursor.execute(
            """
            SELECT cedula, nombre, apellido, cargo, estado_laboral, asignatura_impartida
            FROM public.empleados;
            """
        )
        for emp in cursor.fetchall():
            ced = str(emp.get("cedula") or "").strip().upper()
            dig_emp = _solo_digitos_cedula(ced)
            if (dig_emp and _hash_password(dig_emp) == contrasena_hash) or (
                ced and _hash_password(ced) == contrasena_hash
            ):
                return emp

    return None


def _buscar_usuario_por_cedula_empleado(cursor, cedula_raw: str) -> dict | None:
    digitos = _solo_digitos_cedula(cedula_raw)
    if not digitos:
        return None
    cursor.execute(
        """
        SELECT id_usuario, nombre_usuario, contrasena, nivel, estado
        FROM public.usuarios
        WHERE REGEXP_REPLACE(COALESCE(nombre_usuario, ''), '\\D', '', 'g') = %s
        LIMIT 1;
        """,
        (digitos,),
    )
    return cursor.fetchone()


def _primer_nombre_y_apellido(nombre: str, apellido: str, fallback: str = "") -> str:
    partes_nombre = [p for p in str(nombre or "").strip().split() if p]
    partes_apellido = [p for p in str(apellido or "").strip().split() if p]

    primer_nombre = partes_nombre[0] if partes_nombre else ""
    primer_apellido = partes_apellido[0] if partes_apellido else ""

    combinado = f"{primer_nombre} {primer_apellido}".strip()
    return combinado or str(fallback or "").strip()


def _resolver_nombre_empleado_o_usuario(empleado: dict | None, fila_usuario: dict) -> str:
    if empleado:
        nombre_corto = _primer_nombre_y_apellido(
            empleado.get("nombre"),
            empleado.get("apellido"),
            fallback=fila_usuario.get("nombre_usuario"),
        )
        if nombre_corto:
            return nombre_corto
    return str(fila_usuario.get("nombre_usuario") or "").strip()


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
    cedula_anterior: str = "",
) -> tuple[str, str]:
    nivel_usuario = _nivel_usuario_desde_docente(nivel)
    usuario_cedula = _solo_digitos_cedula(cedula) or cedula.strip()
    clave_cedula = usuario_cedula
    password_hash = _hash_password(clave_cedula)

    digitos_anteriores = _solo_digitos_cedula(cedula_anterior) if cedula_anterior else ""
    candidatos_usuario = [usuario_cedula]
    if digitos_anteriores and digitos_anteriores not in candidatos_usuario:
        candidatos_usuario.append(digitos_anteriores)

    existente = None
    for cand in candidatos_usuario:
        cursor.execute(
            """
            SELECT id_usuario, nombre_usuario
            FROM public.usuarios
            WHERE REGEXP_REPLACE(COALESCE(nombre_usuario, ''), '\\D', '', 'g') = %s
               OR LOWER(nombre_usuario) = LOWER(%s)
            LIMIT 1;
            """,
            (cand, cand),
        )
        existente = cursor.fetchone()
        if existente:
            break

    if not existente:
        cursor.execute(
            "SELECT id_usuario, nombre_usuario FROM public.usuarios WHERE contrasena = %s LIMIT 1;",
            (password_hash,),
        )
        existente = cursor.fetchone()

    if existente:
        cursor.execute(
            """
            UPDATE public.usuarios
            SET nombre_usuario = %s,
                contrasena = %s,
                nivel = %s,
                estado = 'ACTIVO'
            WHERE id_usuario = %s;
            """,
            (usuario_cedula, password_hash, nivel_usuario, existente["id_usuario"]),
        )
        return usuario_cedula, clave_cedula

    cursor.execute(
        """
        INSERT INTO public.usuarios (nombre_usuario, contrasena, nivel, estado)
        VALUES (%s, %s, %s, 'ACTIVO');
        """,
        (usuario_cedula, password_hash, nivel_usuario),
    )
    return usuario_cedula, clave_cedula


def get_connection():
    return psycopg2.connect(DATABASE_URL)


def validar_credenciales(usuario: str, password: str, rol: str = "") -> dict:
    usuario_limpio = (usuario or "").strip()
    rol_solicitado = (rol or "").strip()

    if not usuario_limpio or not password:
        return {"ok": False, "mensaje": "Debe ingresar usuario y contraseña."}

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            """
            SELECT id_usuario, nombre_usuario, contrasena, nivel, estado
            FROM public.usuarios
            WHERE LOWER(nombre_usuario) = LOWER(%s)
            LIMIT 1;
            """,
            (usuario_limpio,),
        )
        fila = cursor.fetchone()

        if not fila:
            empleado_sin_usuario = _buscar_empleado_por_cedula(cursor, usuario_limpio)
            if empleado_sin_usuario:
                return {
                    "ok": False,
                    "codigo": "EMPLEADO_SIN_USUARIO",
                    "mensaje": (
                        f"El empleado {empleado_sin_usuario.get('nombre', '')} "
                        f"{empleado_sin_usuario.get('apellido', '')} ({empleado_sin_usuario.get('cedula', '')}) "
                        "no tiene un usuario asignado en el sistema."
                    ).strip(),
                }
            return {"ok": False, "mensaje": "Usuario o contraseña incorrectos."}

        if str(fila.get("estado") or "").strip().upper() != "ACTIVO":
            return {"ok": False, "mensaje": "Este usuario está inactivo."}

        if not _password_valida(password, fila.get("contrasena")):
            return {"ok": False, "mensaje": "Usuario o contraseña incorrectos."}

        candidato_cedula = usuario_limpio if _solo_digitos_cedula(usuario_limpio) else password
        empleado = _buscar_empleado_por_cedula(
            cursor,
            candidato_cedula,
            str(fila.get("contrasena") or "").strip(),
        )
        if not empleado:
            return {
                "ok": False,
                "mensaje": "Inconsistencia de datos: el usuario no tiene un empleado asociado por cédula.",
            }

        estado_lab = str(empleado.get("estado_laboral") or "ACTIVO").strip().upper()
        if estado_lab in ("INACTIVO", "DESHABILITADO"):
            return {"ok": False, "mensaje": "El empleado asociado a este usuario está inactivo."}

        rol_resuelto, es_integral = _resolver_rol_desde_usuario_y_empleado(fila, empleado)
        if not rol_resuelto:
            return {
                "ok": False,
                "mensaje": "El cargo del empleado no coincide con el nivel del usuario.",
            }

        if rol_solicitado and rol_solicitado != rol_resuelto:
            if not (es_integral and rol_solicitado in ("docente", "docente_primaria")):
                return {
                    "ok": False,
                    "mensaje": "El perfil seleccionado no corresponde al nivel de este usuario.",
                }
            rol_final = rol_solicitado
        else:
            rol_final = rol_resuelto

        destino = RUTAS_POR_PERFIL.get(rol_final)
        if not destino:
            return {"ok": False, "mensaje": "No se pudo determinar la ruta del panel."}

        nombre_visible = _resolver_nombre_empleado_o_usuario(empleado, fila)
    finally:
        cursor.close()
        conn.close()

    return {
        "ok": True,
        "usuario": nombre_visible,
        "nombre_usuario": fila["nombre_usuario"],
        "nombre_completo": nombre_visible,
        "rol": rol_final,
        "es_integral": es_integral,
        "cargo": ETIQUETAS_POR_PERFIL[rol_final],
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
            SELECT id_usuario, nombre_usuario, contrasena, nivel, estado
            FROM public.usuarios
            WHERE LOWER(nombre_usuario) = LOWER(%s)
            LIMIT 1;
            """,
            (usuario_limpio,),
        )
        fila = cursor.fetchone()
        if not fila:
            cursor.execute(
                """
                SELECT u.id_usuario, u.nombre_usuario, u.contrasena, u.nivel, u.estado
                FROM public.usuarios u
                JOIN public.empleados e
                  ON REGEXP_REPLACE(COALESCE(e.cedula, ''), '\\D', '', 'g') =
                     REGEXP_REPLACE(COALESCE(u.nombre_usuario, ''), '\\D', '', 'g')
                WHERE LOWER(TRIM(COALESCE(e.nombre, '') || ' ' || COALESCE(e.apellido, ''))) = LOWER(%s)
                   OR LOWER(TRIM(COALESCE(e.apellido, '') || ', ' || COALESCE(e.nombre, ''))) = LOWER(%s)
                LIMIT 1;
                """,
                (usuario_limpio, usuario_limpio),
            )
            fila = cursor.fetchone()

        if not fila:
            return {"ok": False, "mensaje": "El usuario no existe en la base de datos."}

        if str(fila.get("estado") or "").strip().upper() != "ACTIVO":
            return {"ok": False, "mensaje": "El usuario está inactivo."}

        empleado = _buscar_empleado_por_cedula(
            cursor,
            str(fila.get("nombre_usuario") or usuario_limpio),
            str(fila.get("contrasena") or "").strip(),
        )
        if not empleado:
            return {
                "ok": False,
                "mensaje": "Inconsistencia de datos: el usuario no tiene un empleado asociado por cédula.",
            }

        estado_lab = str(empleado.get("estado_laboral") or "ACTIVO").strip().upper()
        if estado_lab in ("INACTIVO", "DESHABILITADO"):
            return {"ok": False, "mensaje": "El empleado asociado está inactivo."}

        rol_resuelto, es_integral = _resolver_rol_desde_usuario_y_empleado(fila, empleado)
        if not rol_resuelto:
            return {"ok": False, "mensaje": "El cargo del empleado no coincide con el nivel del usuario."}

        if rol_limpio in ETIQUETAS_POR_PERFIL and (
            rol_limpio == rol_resuelto
            or (es_integral and rol_limpio in ("docente", "docente_primaria"))
        ):
            rol_efectivo = rol_limpio
        else:
            rol_efectivo = rol_resuelto

        nombre_visible = _resolver_nombre_empleado_o_usuario(empleado, fila)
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


def _formatear_fila_estudiante(fila: dict) -> dict:
    estado_texto = str(fila.get("estado_estudiante") or "ACTIVO").strip().upper()
    cedula_norm, _ = _normalizar_cedula_ve_ext(fila.get("cedula"), "")
    return {
        "cedula": cedula_norm or str(fila.get("cedula") or "").strip(),
        "nombre": str(fila.get("nombre") or "").strip(),
        "apellido": str(fila.get("apellido") or "").strip(),
        "fecha_nacimiento": fila.get("fecha_nacimiento") or "",
        "direccion": str(fila.get("direccion") or "").strip(),
        "grado_cursando": str(fila.get("grado_cursando") or "").strip(),
        "codigo_grupo": str(fila.get("codigo_grupo") or "").strip(),
        "foto": str(fila.get("foto") or "").strip(),
        "sexo": str(fila.get("sexo") or "").strip(),
        "telefono_estudiante": str(fila.get("telefono_estudiante") or "").strip(),
        "estado_estudiante": estado_texto,
        "estado": estado_texto != "INACTIVO",
        "asignatura_pendiente": str(fila.get("asignatura_pendiente") or "").strip(),
        "condicion_salud": str(fila.get("condicion_salud") or "").strip(),
        "apoyo_pedagogico": str(fila.get("apoyo_pedagogico") or "").strip(),
        "observacion_biopsicosocial": str(fila.get("observacion_biopsicosocial") or "").strip(),
        "cedula_representante": str(fila.get("cedula_representante") or "").strip(),
        "nombre_representante": str(fila.get("nombre_representante") or "").strip(),
        "parentesco_representante": str(fila.get("parentesco_representante") or "").strip(),
        "telefono_representante": str(fila.get("telefono_representante") or "").strip(),
    }


def listar_estudiantes_bd() -> dict:
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            """
            SELECT
                e.cedula,
                e.nombre,
                e.apellido,
                TO_CHAR(e.fecha_nacimiento, 'YYYY-MM-DD') AS fecha_nacimiento,
                e.direccion,
                e.grado_cursando,
                e.codigo_grupo,
                e.foto,
                e.sexo,
                e.telefono_estudiante,
                e.estado_estudiante,
                e.asignatura_pendiente
            FROM public.estudiantes e
            ORDER BY e.apellido ASC NULLS LAST, e.nombre ASC NULLS LAST, e.cedula ASC;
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

    return {"ok": True, "estudiantes": [_formatear_fila_estudiante(fila) for fila in filas]}


def guardar_estudiante_bd(datos: dict) -> dict:
    datos = datos or {}
    cedula, _ = _normalizar_cedula_ve_ext(datos.get("cedula"), datos.get("nacionalidad"))
    nombre = str(datos.get("nombre") or "").strip()
    apellido = str(datos.get("apellido") or "").strip()
    fecha_nacimiento = str(datos.get("fecha_nacimiento") or "").strip()

    if not cedula or not nombre or not apellido or not fecha_nacimiento:
        return {
            "ok": False,
            "mensaje": "Cédula, nombres, apellidos y fecha de nacimiento son obligatorios.",
        }

    digitos = _solo_digitos_cedula(cedula)
    direccion = str(datos.get("direccion") or "").strip() or None
    grado_cursando = str(datos.get("grado_cursando") or "").strip()[:20] or None
    codigo_grupo = str(datos.get("codigo_grupo") or "").strip().upper()[:10] or None
    sexo = str(datos.get("sexo") or "").strip()[:50] or None
    tel_estudiante = _limpiar_telefono_ve(datos.get("telefono_estudiante"))
    asignatura_pendiente = str(datos.get("asignatura_pendiente") or "").strip()[:20] or None
    estado_estudiante = str(datos.get("estado_estudiante") or "ACTIVO").strip().upper()[:20] or "ACTIVO"

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            """
            SELECT cedula, nombre, apellido
            FROM public.estudiantes
            WHERE UPPER(cedula) = %s
               OR REGEXP_REPLACE(COALESCE(cedula, ''), '\\D', '', 'g') = %s
            LIMIT 1;
            """,
            (cedula, digitos),
        )
        existente = cursor.fetchone()
        if existente:
            nombre_existente = f"{existente.get('nombre') or ''} {existente.get('apellido') or ''}".strip()
            return {
                "ok": False,
                "codigo": "CEDULA_DUPLICADA",
                "mensaje": (
                    f"Ya existe un estudiante registrado con la cédula {existente.get('cedula') or cedula}"
                    f"{f' ({nombre_existente})' if nombre_existente else ''}. "
                    "Usa la opción Editar en la tabla si deseas actualizarlo."
                ),
            }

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
                telefono_estudiante,
                estado_estudiante,
                asignatura_pendiente
            )
            VALUES (%s, %s, %s, %s::date, %s, %s, %s, %s, %s, %s, %s)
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
    cedula_vieja, _ = _normalizar_cedula_ve_ext(cedula_original, "")
    cedula_nueva, _ = _normalizar_cedula_ve_ext(datos.get("cedula"), datos.get("nacionalidad"))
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
    asignatura_pendiente = str(datos.get("asignatura_pendiente") or "").strip()[:20] or None
    estado_estudiante = str(datos.get("estado_estudiante") or "ACTIVO").strip().upper()[:20] or "ACTIVO"

    digitos_viejos = _solo_digitos_cedula(cedula_vieja)
    digitos_nuevos = _solo_digitos_cedula(cedula_nueva)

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
                telefono_estudiante = %s,
                estado_estudiante = %s,
                asignatura_pendiente = %s
            WHERE UPPER(cedula) = %s
               OR REGEXP_REPLACE(COALESCE(cedula, ''), '\\D', '', 'g') = %s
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
                tel_estudiante,
                estado_estudiante,
                asignatura_pendiente,
                cedula_vieja,
                digitos_viejos or digitos_nuevos,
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
            tiene_usuario = bool(_buscar_usuario_por_cedula_empleado(cursor, cedula_str))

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
                    "tiene_usuario": tiene_usuario,
                }
            )
    except Exception as exc:
        return {
            "ok": False,
            "mensaje": f"No se pudieron consultar los docentes: {exc}",
            "docentes": [],
        }
    finally:
        cursor.close()
        conn.close()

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

    digitos = _solo_digitos_cedula(cedula)
    if not cedula or len(digitos) < 7 or not nombre or not apellido:
        return {
            "ok": False,
            "mensaje": "Cédula (mínimo 7 dígitos), nombres y apellidos son obligatorios para registrar el docente.",
        }

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    clave_numerica = digitos

    try:
        cursor.execute(
            """
            SELECT cedula, nombre, apellido
            FROM public.empleados
            WHERE UPPER(TRIM(cedula)) = %s
               OR REGEXP_REPLACE(COALESCE(cedula, ''), '\\D', '', 'g') = %s
            LIMIT 1;
            """,
            (cedula, digitos),
        )
        empleado_existente = cursor.fetchone()
        if empleado_existente:
            nombre_existente = (
                f"{empleado_existente.get('nombre') or ''} {empleado_existente.get('apellido') or ''}"
            ).strip()
            return {
                "ok": False,
                "codigo": "CEDULA_DUPLICADA",
                "mensaje": (
                    f"No se puede crear: ya existe un empleado con la cédula "
                    f"{empleado_existente.get('cedula') or cedula}"
                    f"{f' ({nombre_existente})' if nombre_existente else ''}. "
                    "Usa Editar en la tabla para modificarlo."
                ),
            }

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
            cedula_anterior=cedula_vieja,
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