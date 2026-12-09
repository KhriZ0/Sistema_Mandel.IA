from datetime import date, datetime
import hashlib
import json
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

PERIODO_ESTADO_PATH = Path(__file__).parent / "periodo_academico_estado.json"

LAPSOS_POR_DEFECTO = [
    {"numero": 1, "nombre": "I Momento", "fecha_inicio": "", "fecha_fin": ""},
    {"numero": 2, "nombre": "II Momento", "fecha_inicio": "", "fecha_fin": ""},
    {"numero": 3, "nombre": "III Momento", "fecha_inicio": "", "fecha_fin": ""},
]

GRADOS_PRIMARIA_FIJOS = [
    "1er Grado",
    "2do Grado",
    "3er Grado",
    "4to Grado",
    "5to Grado",
    "6to Grado",
]

LETRAS_SECCION_FIJAS = ["A", "B", "C", "D", "E"]
CUPO_MAXIMO_PRIMARIA = 36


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


def _buscar_empleado_admin(cursor) -> dict | None:
    cursor.execute(
        """
        SELECT cedula, nombre, apellido, cargo, estado_laboral, asignatura_impartida
        FROM public.empleados
        WHERE UPPER(TRIM(cedula)) IN ('V-ADMIN123', 'V-19854321', 'V-10000001')
           OR LOWER(COALESCE(cargo, '')) LIKE '%admin%'
        ORDER BY
            CASE
                WHEN UPPER(TRIM(cedula)) = 'V-ADMIN123' THEN 0
                WHEN LOWER(COALESCE(cargo, '')) LIKE '%admin%' THEN 1
                ELSE 2
            END
        LIMIT 1;
        """
    )
    return cursor.fetchone()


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


# ================= PERÍODO ACADÉMICO, LAPSOS Y SECCIONES PRIMARIA (JSON) =================
def _parsear_fecha_iso(valor: str) -> date | None:
    texto = str(valor or "").strip()
    if not texto:
        return None
    try:
        return datetime.strptime(texto[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _estado_inicial_periodo() -> dict:
    return {
        "fecha_inicio_periodo": "",
        "fecha_fin_periodo": "",
        "lapsos": [dict(item) for item in LAPSOS_POR_DEFECTO],
        "secciones_primaria": [],
        "ultima_fecha_valida_dispositivo": "",
        "actualizado_en": "",
    }


def _normalizar_lapsos(lapsos_raw, fecha_inicio_periodo: date | None, fecha_fin_periodo: date | None) -> list[dict]:
    normalizados = []
    mapa_entradas = {}
    if isinstance(lapsos_raw, list):
        for item in lapsos_raw:
            if isinstance(item, dict):
                try:
                    num = int(item.get("numero") or 0)
                except (TypeError, ValueError):
                    num = 0
                if num in (1, 2, 3):
                    mapa_entradas[num] = item

    etiquetas = {1: "I Momento", 2: "II Momento", 3: "III Momento"}
    for num in (1, 2, 3):
        origen = mapa_entradas.get(num, {})
        f_ini = _parsear_fecha_iso(origen.get("fecha_inicio"))
        f_fin = _parsear_fecha_iso(origen.get("fecha_fin"))

        if not f_ini and fecha_inicio_periodo:
            span_total = (
                (fecha_fin_periodo - fecha_inicio_periodo).days
                if fecha_fin_periodo and fecha_fin_periodo > fecha_inicio_periodo
                else 270
            )
            tramo = max(30, span_total // 3)
            f_ini = date.fromordinal(fecha_inicio_periodo.toordinal() + ((num - 1) * tramo))

        if not f_fin and f_ini:
            if num < 3 and fecha_inicio_periodo:
                span_total = (
                    (fecha_fin_periodo - fecha_inicio_periodo).days
                    if fecha_fin_periodo and fecha_fin_periodo > fecha_inicio_periodo
                    else 270
                )
                tramo = max(30, span_total // 3)
                siguiente_ini = date.fromordinal(fecha_inicio_periodo.toordinal() + (num * tramo))
                f_fin = date.fromordinal(max(f_ini.toordinal(), siguiente_ini.toordinal() - 1))
            elif fecha_fin_periodo:
                f_fin = fecha_fin_periodo

        normalizados.append(
            {
                "numero": num,
                "nombre": str(origen.get("nombre") or etiquetas[num]).strip() or etiquetas[num],
                "fecha_inicio": f_ini.isoformat() if f_ini else "",
                "fecha_fin": f_fin.isoformat() if f_fin else "",
            }
        )

    return normalizados


def _leer_secciones_primaria_json(estado: dict) -> list[dict]:
    raw = estado.get("secciones_primaria")
    if not isinstance(raw, list):
        return []
    limpias = []
    for idx, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            continue
        etapa = str(item.get("etapa") or "").strip()
        letra = str(item.get("letra") or "").strip().upper()
        if etapa not in GRADOS_PRIMARIA_FIJOS or letra not in LETRAS_SECCION_FIJAS:
            continue
        cupo = int(item.get("cupo") or CUPO_MAXIMO_PRIMARIA)
        cupo = max(1, min(cupo, CUPO_MAXIMO_PRIMARIA))
        limpias.append(
            {
                "id": str(item.get("id") or f"PRI-{idx}").strip(),
                "nivel": "Primaria",
                "etapa": etapa,
                "letra": letra,
                "nombre": f"{etapa} {letra}",
                "cupo": cupo,
                "docente_cedula": str(item.get("docente_cedula") or "").strip(),
                "docente": str(item.get("docente") or item.get("docente_nombre") or "").strip(),
                "habilitada": bool(item.get("habilitada", True)),
            }
        )
    return limpias


def _guardar_json_completo(estado: dict) -> dict:
    PERIODO_ESTADO_PATH.parent.mkdir(parents=True, exist_ok=True)
    contenido = {
        "fecha_inicio_periodo": str(estado.get("fecha_inicio_periodo") or "").strip(),
        "fecha_fin_periodo": str(estado.get("fecha_fin_periodo") or "").strip(),
        "lapsos": estado.get("lapsos") if isinstance(estado.get("lapsos"), list) else LAPSOS_POR_DEFECTO,
        "secciones_primaria": estado.get("secciones_primaria") if isinstance(estado.get("secciones_primaria"), list) else [],
        "ultima_fecha_valida_dispositivo": str(estado.get("ultima_fecha_valida_dispositivo") or "").strip(),
        "actualizado_en": datetime.now().isoformat(timespec="seconds"),
    }
    with open(PERIODO_ESTADO_PATH, "w", encoding="utf-8") as f:
        json.dump(contenido, f, ensure_ascii=False, indent=2)
    return contenido


def leer_estado_periodo_archivo() -> dict:
    base = _estado_inicial_periodo()
    if not PERIODO_ESTADO_PATH.exists():
        return base

    try:
        with open(PERIODO_ESTADO_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return base
    except Exception:
        return base

    f_ini = _parsear_fecha_iso(data.get("fecha_inicio_periodo"))
    f_fin = _parsear_fecha_iso(data.get("fecha_fin_periodo"))
    f_ult = _parsear_fecha_iso(data.get("ultima_fecha_valida_dispositivo"))

    return {
        "fecha_inicio_periodo": f_ini.isoformat() if f_ini else "",
        "fecha_fin_periodo": f_fin.isoformat() if f_fin else "",
        "lapsos": _normalizar_lapsos(data.get("lapsos"), f_ini, f_fin),
        "secciones_primaria": _leer_secciones_primaria_json(data),
        "ultima_fecha_valida_dispositivo": f_ult.isoformat() if f_ult else "",
        "actualizado_en": str(data.get("actualizado_en") or "").strip(),
    }


def guardar_estado_periodo_archivo(estado: dict) -> dict:
    actual = leer_estado_periodo_archivo()
    combinado = {
        **actual,
        **(estado or {}),
        "secciones_primaria": (
            estado.get("secciones_primaria")
            if isinstance((estado or {}).get("secciones_primaria"), list)
            else actual.get("secciones_primaria", [])
        ),
    }
    return _guardar_json_completo(combinado)


def _evaluar_reloj_dispositivo(fecha_dispositivo: date, estado: dict) -> dict:
    f_ini = _parsear_fecha_iso(estado.get("fecha_inicio_periodo"))
    f_fin = _parsear_fecha_iso(estado.get("fecha_fin_periodo"))
    f_ult = _parsear_fecha_iso(estado.get("ultima_fecha_valida_dispositivo"))

    anomalias = []

    if fecha_dispositivo.year < 2024 or fecha_dispositivo.year > 2040:
        anomalias.append(
            f"La fecha del dispositivo ({fecha_dispositivo.isoformat()}) tiene un año fuera de rango ({fecha_dispositivo.year})."
        )

    if f_ult:
        diff_dias = (fecha_dispositivo - f_ult).days
        if diff_dias < -7:
            anomalias.append(
                f"El reloj del dispositivo retrocedió de {f_ult.isoformat()} a {fecha_dispositivo.isoformat()} ({abs(diff_dias)} días atrás)."
            )
        elif diff_dias > 365:
            anomalias.append(
                f"El reloj del dispositivo avanzó bruscamente de {f_ult.isoformat()} a {fecha_dispositivo.isoformat()} ({diff_dias} días adelante)."
            )

    if f_ini:
        diff_inicio = (fecha_dispositivo - f_ini).days
        if diff_inicio < -30:
            anomalias.append(
                f"La fecha del dispositivo ({fecha_dispositivo.isoformat()}) es anterior al inicio del período ({f_ini.isoformat()}) por {abs(diff_inicio)} días."
            )
        elif diff_inicio > 550:
            anomalias.append(
                f"La fecha del dispositivo ({fecha_dispositivo.isoformat()}) excede largamente el año escolar iniciado el {f_ini.isoformat()}."
            )

    if f_fin and fecha_dispositivo.year > (f_fin.year + 1):
        anomalias.append(
            f"La fecha del dispositivo ({fecha_dispositivo.isoformat()}) supera el cierre previsto ({f_fin.isoformat()})."
        )

    return {
        "fecha_dispositivo": fecha_dispositivo.isoformat(),
        "requiere_validacion_reloj": len(anomalias) > 0,
        "anomalias": anomalias,
    }


def _calcular_momento_actual(fecha_referencia: date | None, lapsos: list[dict], f_ini: date | None, f_fin: date | None) -> tuple[str, int]:
    if not f_ini:
        return "Sin definir", 0

    ref = fecha_referencia or f_ini
    if ref <= f_ini:
        return lapsos[0]["nombre"] if lapsos else "I Momento", 1

    for lapso in lapsos:
        ini_l = _parsear_fecha_iso(lapso.get("fecha_inicio"))
        fin_l = _parsear_fecha_iso(lapso.get("fecha_fin"))
        if ini_l and fin_l and ini_l <= ref <= fin_l:
            return lapso["nombre"], int(lapso.get("numero") or 1)
        if ini_l and not fin_l and ref >= ini_l:
            return lapso["nombre"], int(lapso.get("numero") or 1)

    if f_fin and ref > f_fin:
        return lapsos[-1]["nombre"] if lapsos else "III Momento", 3

    return lapsos[0]["nombre"] if lapsos else "I Momento", 1


def obtener_estado_periodo_academico(confirmar_reloj: bool = False) -> dict:
    estado = leer_estado_periodo_archivo()
    hoy_dispositivo = date.today()
    chequeo_reloj = _evaluar_reloj_dispositivo(hoy_dispositivo, estado)

    f_ini = _parsear_fecha_iso(estado.get("fecha_inicio_periodo"))
    f_fin = _parsear_fecha_iso(estado.get("fecha_fin_periodo"))
    lapsos = _normalizar_lapsos(estado.get("lapsos"), f_ini, f_fin)

    configurado = bool(f_ini)
    requiere_validacion = chequeo_reloj["requiere_validacion_reloj"] and not confirmar_reloj

    fecha_segura = hoy_dispositivo
    if chequeo_reloj["requiere_validacion_reloj"]:
        f_ult = _parsear_fecha_iso(estado.get("ultima_fecha_valida_dispositivo"))
        if f_ult:
            fecha_segura = f_ult
        elif f_ini:
            fecha_segura = f_ini
    else:
        estado["ultima_fecha_valida_dispositivo"] = hoy_dispositivo.isoformat()
        guardar_estado_periodo_archivo(estado)

    if not f_fin and f_ini:
        f_fin = date(f_ini.year + 1, f_ini.month, f_ini.day)

    if f_ini and f_fin:
        anio_escolar = f"{f_ini.year} - {f_fin.year}"
    elif f_ini:
        anio_escolar = f"{f_ini.year} - {f_ini.year + 1}"
    else:
        anio_escolar = "Sin asignar"

    momento_actual, numero_momento = _calcular_momento_actual(
        fecha_segura if configurado else None,
        lapsos,
        f_ini,
        f_fin,
    )

    if not configurado:
        estado_label = "Asignar"
        estado_codigo = "pending"
    elif requiere_validacion:
        estado_label = "Asignar"
        estado_codigo = "clock-warning"
    else:
        estado_label = "En curso"
        estado_codigo = "in-progress"

    return {
        "ok": True,
        "configurado": configurado,
        "requiere_modal_asignacion": not configurado,
        "requiere_validacion_reloj": requiere_validacion,
        "anomalias_reloj": chequeo_reloj["anomalias"],
        "fecha_dispositivo": hoy_dispositivo.isoformat(),
        "fecha_referencia_calculo": fecha_segura.isoformat(),
        "fecha_inicio_periodo": f_ini.isoformat() if f_ini else "",
        "fecha_fin_periodo": f_fin.isoformat() if f_fin else "",
        "anio_escolar": anio_escolar,
        "momento_actual": momento_actual,
        "numero_momento": numero_momento,
        "lapsos": lapsos,
        "estado_label": estado_label,
        "estado_codigo": estado_codigo,
        "actualizado_en": estado.get("actualizado_en") or "",
    }


def guardar_periodo_academico_bd(datos: dict) -> dict:
    datos = datos or {}
    f_ini = _parsear_fecha_iso(datos.get("fecha_inicio_periodo"))
    f_fin = _parsear_fecha_iso(datos.get("fecha_fin_periodo"))

    if not f_ini:
        return {
            "ok": False,
            "mensaje": "Debes indicar la fecha de inicio del período académico.",
        }

    if not f_fin:
        f_fin = date(f_ini.year + 1, f_ini.month, f_ini.day)

    if f_fin <= f_ini:
        return {
            "ok": False,
            "mensaje": "La fecha de cierre del período debe ser posterior a la fecha de inicio.",
        }

    lapsos_entrada = datos.get("lapsos")
    lapsos_validos = []
    if isinstance(lapsos_entrada, list) and lapsos_entrada:
        for item in lapsos_entrada:
            if not isinstance(item, dict):
                continue
            l_ini = _parsear_fecha_iso(item.get("fecha_inicio"))
            l_fin = _parsear_fecha_iso(item.get("fecha_fin"))
            if l_ini and l_fin and l_fin < l_ini:
                return {
                    "ok": False,
                    "mensaje": f"En {item.get('nombre') or 'un lapso'}, la fecha fin no puede ser menor que la fecha inicio.",
                }
            lapsos_validos.append(item)

    lapsos_finales = _normalizar_lapsos(lapsos_validos, f_ini, f_fin)
    estado_actual = leer_estado_periodo_archivo()
    hoy_dispositivo = date.today()
    chequeo_reloj = _evaluar_reloj_dispositivo(hoy_dispositivo, estado_actual)

    fecha_valida_guardar = (
        estado_actual.get("ultima_fecha_valida_dispositivo")
        if chequeo_reloj["requiere_validacion_reloj"]
        else hoy_dispositivo.isoformat()
    )

    nuevo_estado = {
        "fecha_inicio_periodo": f_ini.isoformat(),
        "fecha_fin_periodo": f_fin.isoformat(),
        "lapsos": lapsos_finales,
        "secciones_primaria": estado_actual.get("secciones_primaria", []),
        "ultima_fecha_valida_dispositivo": fecha_valida_guardar,
    }
    guardar_estado_periodo_archivo(nuevo_estado)

    return {
        "ok": True,
        "mensaje": f"Período académico ({f_ini.year} - {f_fin.year}) y lapsos guardados correctamente.",
        "periodo": obtener_estado_periodo_academico(confirmar_reloj=True),
    }


def _docente_apto_para_primaria(nivel_docente: str, cargo_docente: str = "", asignatura_docente: str = "") -> bool:
    nivel = str(nivel_docente or "").strip().lower()
    if nivel in ("primaria", "ambos", "integral"):
        return True
    texto = f"{cargo_docente or ''} {asignatura_docente or ''}".lower()
    return ("primaria" in texto) or ("integral" in texto) or ("ambos" in texto)


def listar_secciones_primaria_bd() -> dict:
    estado = leer_estado_periodo_archivo()
    secciones_base = _leer_secciones_primaria_json(estado)

    estudiantes_filas = []
    try:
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
                    sexo,
                    grado_cursando,
                    codigo_grupo,
                    estado_estudiante,
                    telefono_estudiante
                FROM public.estudiantes
                ORDER BY apellido ASC NULLS LAST, nombre ASC NULLS LAST, cedula ASC;
                """
            )
            estudiantes_filas = cursor.fetchall()
        finally:
            cursor.close()
            conn.close()
    except Exception as exc:
        return {
            "ok": False,
            "mensaje": f"No se pudieron consultar los estudiantes para las secciones: {exc}",
            "secciones": [],
        }

    secciones = []
    for sec in secciones_base:
        etapa = sec["etapa"]
        letra = sec["letra"]
        alumnos_sec = [
            {
                "cedula": str(est.get("cedula") or "").strip(),
                "nombre": str(est.get("nombre") or "").strip(),
                "apellido": str(est.get("apellido") or "").strip(),
                "fecha_nacimiento": est.get("fecha_nacimiento") or "",
                "sexo": str(est.get("sexo") or "").strip(),
                "grado_cursando": str(est.get("grado_cursando") or "").strip(),
                "codigo_grupo": str(est.get("codigo_grupo") or "").strip(),
                "estado_estudiante": str(est.get("estado_estudiante") or "ACTIVO").strip(),
                "telefono_estudiante": str(est.get("telefono_estudiante") or "").strip(),
            }
            for est in estudiantes_filas
            if str(est.get("grado_cursando") or "").strip().lower() == etapa.lower()
            and str(est.get("codigo_grupo") or "").strip().upper() == letra
        ]

        secciones.append(
            {
                **sec,
                "inscritos": len(alumnos_sec),
                "alumnos": alumnos_sec,
            }
        )

    return {"ok": True, "secciones": secciones}


def guardar_seccion_primaria_bd(datos: dict) -> dict:
    datos = datos or {}
    etapa = str(datos.get("etapa") or "").strip()
    letra = str(datos.get("letra") or "").strip().upper()
    cupo = int(datos.get("cupo") or CUPO_MAXIMO_PRIMARIA)
    cupo = max(1, min(cupo, CUPO_MAXIMO_PRIMARIA))

    if etapa not in GRADOS_PRIMARIA_FIJOS:
        return {"ok": False, "mensaje": "Para Primaria debes seleccionar un grado válido de 1er Grado a 6to Grado."}
    if letra not in LETRAS_SECCION_FIJAS:
        return {"ok": False, "mensaje": "Para Primaria la sección debe ser A, B, C, D o E."}

    estado = leer_estado_periodo_archivo()
    secciones = _leer_secciones_primaria_json(estado)
    nombre_sec = f"{etapa} {letra}"

    existente = next(
        (item for item in secciones if item["etapa"].lower() == etapa.lower() and item["letra"].upper() == letra),
        None,
    )

    if existente:
        existente["cupo"] = cupo
        existente["habilitada"] = True
        mensaje = f"Sección {nombre_sec} actualizada en el JSON (cupo: {cupo})."
    else:
        nueva = {
            "id": f"PRI-{len(secciones) + 1}-{datetime.now().strftime('%H%M%S')}",
            "nivel": "Primaria",
            "etapa": etapa,
            "letra": letra,
            "nombre": nombre_sec,
            "cupo": cupo,
            "docente_cedula": "",
            "docente": "",
            "habilitada": True,
        }
        secciones.append(nueva)
        mensaje = f"Sección {nombre_sec} creada en el JSON (cupo: {cupo})."

    estado["secciones_primaria"] = secciones
    _guardar_json_completo(estado)
    return {"ok": True, "mensaje": mensaje}


def asignar_estudiantes_seccion_primaria_bd(id_seccion: str) -> dict:
    estado = leer_estado_periodo_archivo()
    secciones = _leer_secciones_primaria_json(estado)
    sec = next((item for item in secciones if str(item["id"]) == str(id_seccion)), None)
    if not sec:
        return {"ok": False, "mensaje": "No se encontró la sección de Primaria seleccionada."}

    etapa = sec["etapa"]
    letra = sec["letra"]
    cupo_max = int(sec["cupo"] or CUPO_MAXIMO_PRIMARIA)

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM public.estudiantes
            WHERE LOWER(COALESCE(grado_cursando, '')) = LOWER(%s)
              AND UPPER(COALESCE(codigo_grupo, '')) = %s;
            """,
            (etapa, letra),
        )
        actuales = int((cursor.fetchone() or {}).get("total") or 0)
        cupos_disponibles = max(0, cupo_max - actuales)

        if cupos_disponibles <= 0:
            return {
                "ok": False,
                "mensaje": f"La sección {sec['nombre']} ya alcanzó su cupo máximo ({actuales}/{cupo_max}).",
            }

        cursor.execute(
            """
            SELECT cedula, nombre, apellido
            FROM public.estudiantes
            WHERE (codigo_grupo IS NULL OR TRIM(codigo_grupo) = '')
              AND UPPER(COALESCE(estado_estudiante, 'ACTIVO')) <> 'INACTIVO'
            ORDER BY
                CASE
                    WHEN (grado_cursando IS NULL OR TRIM(grado_cursando) = '') THEN 0
                    ELSE 1
                END ASC,
                cedula ASC
            LIMIT %s;
            """,
            (cupos_disponibles,),
        )
        candidatos = cursor.fetchall()

        if not candidatos:
            return {
                "ok": False,
                "mensaje": "No hay estudiantes sin sección asignada para completar cupos.",
            }

        asignados = 0
        for est in candidatos:
            cursor.execute(
                """
                UPDATE public.estudiantes
                SET grado_cursando = %s,
                    codigo_grupo = %s
                WHERE cedula = %s;
                """,
                (etapa, letra, est["cedula"]),
            )
            asignados += 1

        conn.commit()
    except Exception as exc:
        conn.rollback()
        return {"ok": False, "mensaje": f"Error al asignar estudiantes: {exc}"}
    finally:
        cursor.close()
        conn.close()

    return {
        "ok": True,
        "asignados": asignados,
        "mensaje": f"Se asignaron {asignados} estudiante(s) a {sec['nombre']} ({actuales + asignados}/{cupo_max} cupos).",
    }


def asignar_docente_seccion_primaria_bd(id_seccion: str, cedula_docente: str) -> dict:
    digitos = _solo_digitos_cedula(cedula_docente)
    if not digitos:
        return {"ok": False, "mensaje": "Debes seleccionar un docente válido."}

    estado = leer_estado_periodo_archivo()
    secciones = _leer_secciones_primaria_json(estado)
    sec = next((item for item in secciones if str(item["id"]) == str(id_seccion)), None)
    if not sec:
        return {"ok": False, "mensaje": "No se encontró la sección de Primaria."}

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cursor.execute(
            """
            SELECT cedula, nombre, apellido, cargo, estado_laboral, asignatura_impartida
            FROM public.empleados
            WHERE REGEXP_REPLACE(COALESCE(cedula, ''), '\\D', '', 'g') = %s
            LIMIT 1;
            """,
            (digitos,),
        )
        emp = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()

    if not emp:
        return {"ok": False, "mensaje": "El docente seleccionado no existe en la tabla de empleados."}

    if str(emp.get("estado_laboral") or "ACTIVO").strip().upper() in ("INACTIVO", "DESHABILITADO"):
        return {"ok": False, "mensaje": "No se puede asignar un docente que está inactivo."}

    nivel_emp = _inferir_nivel_docente(emp.get("asignatura_impartida"), emp.get("cargo"))
    if not _docente_apto_para_primaria(nivel_emp, emp.get("cargo"), emp.get("asignatura_impartida")):
        nombre_doc = f"{emp.get('apellido') or ''}, {emp.get('nombre') or ''}".strip(", ")
        return {
            "ok": False,
            "codigo": "NIVEL_DOCENTE_INVALIDO",
            "mensaje": (
                f"No se puede asignar a {nombre_doc} ({emp.get('cedula')}) a una sección de Primaria "
                f"porque su perfil es {nivel_emp}. Solo se admiten docentes de Primaria o Integral."
            ),
        }

    nombre_formateado = f"{emp.get('apellido') or ''}, {emp.get('nombre') or ''}".strip(", ") or str(emp.get("cedula"))
    sec["docente_cedula"] = str(emp.get("cedula") or "").strip()
    sec["docente"] = nombre_formateado

    estado["secciones_primaria"] = secciones
    _guardar_json_completo(estado)

    return {
        "ok": True,
        "mensaje": f"Docente {nombre_formateado} asignado a {sec['nombre']}.",
        "docente_nombre": nombre_formateado,
        "docente_cedula": str(emp.get("cedula") or "").strip(),
    }


def _siguiente_grado_cursando(grado_texto: str) -> str:
    limpio = str(grado_texto or "").strip().lower()
    orden_grados = ["1er grado", "2do grado", "3er grado", "4to grado", "5to grado", "6to grado"]
    orden_anos = ["1er año", "2do año", "3er año", "4to año", "5to año", "6to año"]

    if limpio in orden_grados:
        idx = orden_grados.index(limpio)
        return orden_grados[idx + 1] if idx + 1 < len(orden_grados) else "1er año"
    if limpio in orden_anos:
        idx = orden_anos.index(limpio)
        return orden_anos[idx + 1] if idx + 1 < len(orden_anos) else orden_anos[idx]
    return str(grado_texto or "").strip()


def _periodo_anterior_esperado(anio_escolar_actual: str) -> str:
    partes = [p.strip() for p in str(anio_escolar_actual or "").split("-") if p.strip().isdigit()]
    if len(partes) == 2:
        ini_prev = int(partes[0]) - 1
        fin_prev = int(partes[1]) - 1
        return f"{ini_prev} - {fin_prev}"
    return ""


def evaluar_reinscripcion_estudiante_bd(cedula_raw: str) -> dict:
    cedula_limpia, _ = _normalizar_cedula_ve_ext(cedula_raw, "")
    digitos = _solo_digitos_cedula(cedula_limpia)
    if not digitos:
        return {"ok": True, "mostrar_cuadro": False, "motivo": "sin_cedula"}

    estado_periodo = obtener_estado_periodo_academico(confirmar_reloj=True)
    periodo_actual = str(estado_periodo.get("anio_escolar") or "").strip()
    periodo_anterior = _periodo_anterior_esperado(periodo_actual)

    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cursor.execute(
            """
            SELECT
                cedula,
                nombre,
                apellido,
                grado_cursando,
                codigo_grupo,
                estado_estudiante
            FROM public.estudiantes
            WHERE UPPER(cedula) = %s
               OR REGEXP_REPLACE(COALESCE(cedula, ''), '\\D', '', 'g') = %s
            LIMIT 1;
            """,
            (cedula_limpia, digitos),
        )
        est = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()

    if not est:
        return {"ok": True, "mostrar_cuadro": False, "motivo": "no_existe"}

    if not periodo_anterior:
        return {"ok": True, "mostrar_cuadro": False, "motivo": "sin_periodo_anterior"}

    estado_est = str(est.get("estado_estudiante") or "").strip().upper()
    grado_previo = str(est.get("grado_cursando") or "").strip()

    if not grado_previo:
        return {"ok": True, "mostrar_cuadro": False, "motivo": "sin_grado_previo"}

    if "REPROB" in estado_est:
        return {
            "ok": True,
            "mostrar_cuadro": True,
            "condicion": "reprobado",
            "periodo_anterior": periodo_anterior,
            "grado_correspondiente": grado_previo,
            "mensaje": f"Reprobó el período {periodo_anterior}. Le corresponde cursar nuevamente: {grado_previo}.",
        }

    grado_siguiente = _siguiente_grado_cursando(grado_previo)
    return {
        "ok": True,
        "mostrar_cuadro": True,
        "condicion": "aprobado",
        "periodo_anterior": periodo_anterior,
        "grado_correspondiente": grado_siguiente,
        "mensaje": f"Aprobó el período {periodo_anterior}. Le corresponde este período: {grado_siguiente}.",
    }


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

        if str(fila.get("nombre_usuario") or "").strip().lower() == "admin":
            empleado = _buscar_empleado_admin(cursor)
        else:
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
                  OR LOWER(TRIM(COALESCE(u.nombre_usuario, ''))) = 'admin'
                WHERE LOWER(TRIM(COALESCE(e.nombre, '') || ' ' || COALESCE(e.apellido, ''))) = LOWER(%s)
                   OR LOWER(TRIM(COALESCE(e.apellido, '') || ', ' || COALESCE(e.nombre, ''))) = LOWER(%s)
                LIMIT 1;
                """,
                (usuario_limpio, usuario_limpio),
            )
            fila = cursor.fetchone()

        if not fila and usuario_limpio.lower() == "admin":
            cursor.execute(
                """
                SELECT id_usuario, nombre_usuario, contrasena, nivel, estado
                FROM public.usuarios
                WHERE LOWER(TRIM(nombre_usuario)) = 'admin'
                LIMIT 1;
                """
            )
            fila = cursor.fetchone()

        if not fila:
            return {"ok": False, "mensaje": "El usuario no existe en la base de datos."}

        if str(fila.get("estado") or "").strip().upper() != "ACTIVO":
            return {"ok": False, "mensaje": "El usuario está inactivo."}

        if str(fila.get("nombre_usuario") or "").strip().lower() == "admin":
            empleado = _buscar_empleado_admin(cursor)
        else:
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
            return {
                "ok": False,
                "mensaje": "El cargo del empleado no coincide con el nivel del usuario.",
            }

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