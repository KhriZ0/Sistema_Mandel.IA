// ================= ESTADO GLOBAL Y VARIABLES DE CONTROL =================
const parametrosAcceso = new URLSearchParams(window.location.search);
let usuarioSesion = sessionStorage.getItem('mandel.usuario') || parametrosAcceso.get('usuario') || '';
let cargoSesion = sessionStorage.getItem('mandel.cargo') || parametrosAcceso.get('cargo') || '';

let estadoPeriodoActual = {
    configurado: true,
    requiere_modal_asignacion: false,
    requiere_validacion_reloj: false,
    anomalias_reloj: [],
    fecha_dispositivo: '',
    fecha_referencia_calculo: '',
    fecha_inicio_periodo: '',
    fecha_fin_periodo: '',
    anio_escolar: '2026 - 2027',
    momento_actual: 'I Momento',
    numero_momento: 1,
    lapsos: [],
    estado_label: 'En curso',
    estado_codigo: 'in-progress'
};
let temporizadorModalPeriodo = null;
let modalPeriodoPospuestoEnSesion = false;

const GRADOS_PRIMARIA_FIJOS_JS = [
    '1er Grado',
    '2do Grado',
    '3er Grado',
    '4to Grado',
    '5to Grado',
    '6to Grado'
];

const LETRAS_PRIMARIA_FIJAS_JS = ['A', 'B', 'C', 'D', 'E'];
const CUPO_MAXIMO_PRIMARIA_JS = 36;

const RANGO_EDAD_GRADO_PRIMARIA = {
    '1er Grado': [6, 7],
    '2do Grado': [7, 8],
    '3er Grado': [8, 9],
    '4to Grado': [9, 10],
    '5to Grado': [10, 11],
    '6to Grado': [11, 13]
};

function aplicarDatosEncabezadoAdmin(nombreUsuario, cargoUsuario) {
    if (nombreUsuario) {
        usuarioSesion = nombreUsuario;
        document.querySelectorAll('[data-session-user]').forEach(elemento => {
            elemento.textContent = nombreUsuario;
        });
    }
    if (cargoUsuario) {
        cargoSesion = cargoUsuario;
        document.querySelectorAll('[data-session-role]').forEach(elemento => {
            elemento.textContent = cargoUsuario;
        });
    }
}

function renderizarBotonPanelLateralIntegral(esIntegral, rolActual) {
    const navLateral = document.getElementById('actions-nav');
    if (!navLateral) return;
    const existente = document.getElementById('btn-nav-switch-panel');

    if (!esIntegral) {
        if (existente) existente.remove();
        return;
    }

    const enPrimaria = window.location.pathname.includes('/primaria/') || rolActual === 'docente_primaria';
    const destino = enPrimaria ? '/liceo/liceo_dashboard.html' : '/primaria/primaria_dashboard.html';
    const nuevoRol = enPrimaria ? 'docente' : 'docente_primaria';
    const textoBoton = enPrimaria ? 'Ir a liceo' : 'Ir a primaria';

    let btn = existente;
    if (!btn) {
        btn = document.createElement('button');
        btn.type = 'button';
        btn.id = 'btn-nav-switch-panel';
        btn.className = 'nav-btn';
        navLateral.appendChild(btn);
    }

    btn.textContent = textoBoton;
    btn.onclick = () => {
        sessionStorage.setItem('mandel.rol', nuevoRol);
        const params = new URLSearchParams({ usuario: usuarioSesion, rol: nuevoRol });
        window.location.href = `${destino}?${params.toString()}`;
    };
}

function renderizarIndicadorEstadoPeriodo(contenedorEstado, periodo) {
    if (!contenedorEstado) return;
    const requiereAsignar = Boolean(periodo.requiere_modal_asignacion || periodo.requiere_validacion_reloj || !periodo.configurado);
    const texto = periodo.estado_label || (requiereAsignar ? 'Asignar' : 'En curso');

    if (requiereAsignar) {
        contenedorEstado.className = '';
        contenedorEstado.removeAttribute('role');
        contenedorEstado.removeAttribute('aria-live');
        contenedorEstado.innerHTML = `<button type="button" class="period-assign-btn" data-open-period-modal>${texto}</button>`;
    } else {
        contenedorEstado.className = 'academic-period-status';
        contenedorEstado.setAttribute('role', 'status');
        contenedorEstado.setAttribute('aria-live', 'polite');
        contenedorEstado.innerHTML = `
            <span class="academic-period-status-dot" aria-hidden="true"></span>
            <span data-period-status-label>${texto}</span>
        `;
    }
}

function aplicarEstadoPeriodoEnInterfaz(periodo) {
    if (!periodo || typeof periodo !== 'object') return;
    estadoPeriodoActual = {
        ...estadoPeriodoActual,
        ...periodo
    };

    const anioTexto = estadoPeriodoActual.anio_escolar || 'Sin asignar';
    const momentoTexto = estadoPeriodoActual.momento_actual || 'Sin definir';
    const estadoCodigo = estadoPeriodoActual.estado_codigo || 'in-progress';

    document.querySelectorAll('[data-academic-period-year]').forEach(el => {
        el.textContent = anioTexto;
    });

    document.querySelectorAll('[data-academic-term]').forEach(el => {
        el.textContent = momentoTexto;
    });

    document.querySelectorAll('[data-period-status-container]').forEach(el => {
        renderizarIndicadorEstadoPeriodo(el, estadoPeriodoActual);
    });

    document.querySelectorAll('.academic-period-card').forEach(card => {
        card.setAttribute('data-period-status', estadoCodigo);
    });
}

function abrirModalPeriodoAcademico(periodo) {
    const backdrop = document.getElementById('academic-period-modal-backdrop');
    const modal = document.getElementById('academic-period-modal');
    const form = document.getElementById('academic-period-form');
    const badge = document.getElementById('period-modal-badge');
    const titulo = document.getElementById('period-modal-title');
    const desc = document.getElementById('period-modal-description');
    const alertaReloj = document.getElementById('period-clock-alert');
    const textoReloj = document.getElementById('period-clock-alert-text');
    const feedback = document.getElementById('period-modal-feedback');

    if (!backdrop || !modal || !form) return;

    const info = periodo || estadoPeriodoActual;
    if (feedback) {
        feedback.hidden = true;
        feedback.textContent = '';
    }

    if (info.requiere_validacion_reloj && Array.isArray(info.anomalias_reloj) && info.anomalias_reloj.length) {
        if (badge) badge.textContent = 'ALERTA DE RELOJ DEL EQUIPO';
        if (titulo) titulo.textContent = 'Se detectó un cambio brusco en la fecha del dispositivo';
        if (desc) {
            desc.textContent = 'Para evitar comprometer el cálculo del período y los lapsos sin conexión, el sistema no confió automáticamente en el reloj del equipo. Verifica o confirma las fechas del período académico.';
        }
        if (alertaReloj && textoReloj) {
            textoReloj.textContent = info.anomalias_reloj.join(' ');
            alertaReloj.hidden = false;
        }
    } else {
        if (badge) badge.textContent = 'PERÍODO ACADÉMICO';
        if (titulo) titulo.textContent = 'Período académico pendiente de asignar';
        if (desc) {
            desc.textContent = 'No se ha establecido la fecha de inicio del año escolar actual. Ingresa manualmente la fecha de inicio y cierre (y las fechas de cada momento/lapso si deseas detallarlas) para calcular el momento en curso de forma persistente.';
        }
        if (alertaReloj) {
            alertaReloj.hidden = true;
            if (textoReloj) textoReloj.textContent = '';
        }
    }

    const inpInicio = form.querySelector('[name="fecha_inicio_periodo"]');
    const inpFin = form.querySelector('[name="fecha_fin_periodo"]');
    if (inpInicio) inpInicio.value = info.fecha_inicio_periodo || '';
    if (inpFin) inpFin.value = info.fecha_fin_periodo || '';

    const lapsos = Array.isArray(info.lapsos) ? info.lapsos : [];
    [1, 2, 3].forEach(num => {
        const lapso = lapsos.find(item => Number(item.numero) === num) || {};
        const inpLIni = form.querySelector(`[name="lapso_${num}_inicio"]`);
        const inpLFin = form.querySelector(`[name="lapso_${num}_fin"]`);
        if (inpLIni) inpLIni.value = lapso.fecha_inicio || '';
        if (inpLFin) inpLFin.value = lapso.fecha_fin || '';
    });

    backdrop.hidden = false;
    modal.hidden = false;
    backdrop.classList.add('is-open');
    modal.classList.add('is-open');
    setTimeout(() => {
        if (inpInicio) inpInicio.focus();
    }, 120);
}

function cerrarModalPeriodoAcademico(posponerEnSesion = false) {
    if (posponerEnSesion) {
        modalPeriodoPospuestoEnSesion = true;
    }
    const backdrop = document.getElementById('academic-period-modal-backdrop');
    const modal = document.getElementById('academic-period-modal');
    if (backdrop) {
        backdrop.classList.remove('is-open');
        backdrop.hidden = true;
    }
    if (modal) {
        modal.classList.remove('is-open');
        modal.hidden = true;
    }
}

async function verificarPeriodoTrasCargaAdmin() {
    window.clearTimeout(temporizadorModalPeriodo);

    let respuesta = null;
    if (window.eel && typeof window.eel.obtener_estado_periodo === 'function') {
        try {
            respuesta = await window.eel.obtener_estado_periodo(false)();
        } catch (_error) {
            respuesta = null;
        }
    }

    if (respuesta && respuesta.ok) {
        aplicarEstadoPeriodoEnInterfaz(respuesta);
        const necesitaAtencion = Boolean(respuesta.requiere_modal_asignacion || respuesta.requiere_validacion_reloj);
        if (necesitaAtencion && !modalPeriodoPospuestoEnSesion) {
            temporizadorModalPeriodo = window.setTimeout(() => {
                abrirModalPeriodoAcademico(respuesta);
                temporizadorModalPeriodo = null;
            }, 1500);
        }
    }
}

function inicializarEventosModalPeriodo() {
    const form = document.getElementById('academic-period-form');
    const btnCerrar = document.getElementById('btn-close-period-modal');
    const btnPosponer = document.getElementById('btn-defer-period-modal');
    const backdrop = document.getElementById('academic-period-modal-backdrop');
    const feedback = document.getElementById('period-modal-feedback');

    if (btnCerrar) {
        btnCerrar.addEventListener('click', () => cerrarModalPeriodoAcademico(true));
    }
    if (btnPosponer) {
        btnPosponer.addEventListener('click', () => cerrarModalPeriodoAcademico(true));
    }
    if (backdrop) {
        backdrop.addEventListener('click', () => cerrarModalPeriodoAcademico(true));
    }

    if (form) {
        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            const datos = Object.fromEntries(new FormData(form).entries());

            const payload = {
                fecha_inicio_periodo: String(datos.fecha_inicio_periodo || '').trim(),
                fecha_fin_periodo: String(datos.fecha_fin_periodo || '').trim(),
                lapsos: [
                    {
                        numero: 1,
                        nombre: 'I Momento',
                        fecha_inicio: String(datos.lapso_1_inicio || '').trim(),
                        fecha_fin: String(datos.lapso_1_fin || '').trim()
                    },
                    {
                        numero: 2,
                        nombre: 'II Momento',
                        fecha_inicio: String(datos.lapso_2_inicio || '').trim(),
                        fecha_fin: String(datos.lapso_2_fin || '').trim()
                    },
                    {
                        numero: 3,
                        nombre: 'III Momento',
                        fecha_inicio: String(datos.lapso_3_inicio || '').trim(),
                        fecha_fin: String(datos.lapso_3_fin || '').trim()
                    }
                ]
            };

            if (!payload.fecha_inicio_periodo) return;

            if (!window.eel || typeof window.eel.guardar_periodo_academico !== 'function') {
                if (feedback) {
                    feedback.hidden = false;
                    feedback.textContent = 'No se pudo conectar con Python para guardar el período académico.';
                }
                return;
            }

            try {
                const res = await window.eel.guardar_periodo_academico(payload)();
                if (feedback) {
                    feedback.hidden = false;
                    feedback.textContent = (res && res.mensaje) || 'No se pudo guardar el período académico.';
                }
                if (res && res.ok && res.periodo) {
                    modalPeriodoPospuestoEnSesion = false;
                    aplicarEstadoPeriodoEnInterfaz(res.periodo);
                    setTimeout(() => {
                        cerrarModalPeriodoAcademico(false);
                    }, 450);
                }
            } catch (_error) {
                if (feedback) {
                    feedback.hidden = false;
                    feedback.textContent = 'Ocurrió un error al guardar el período académico.';
                }
            }
        });
    }
}

async function sincronizarSesionAdminDesdeBD() {
    const usuarioInicial = sessionStorage.getItem('mandel.usuario') || parametrosAcceso.get('usuario') || '';
    const rolInicial = sessionStorage.getItem('mandel.rol') || parametrosAcceso.get('rol') || '';

    if (!usuarioInicial) {
        window.location.replace('/login/login.html');
        return;
    }

    if (window.eel && typeof window.eel.obtener_datos_sesion === 'function') {
        try {
            const respuesta = await window.eel.obtener_datos_sesion(usuarioInicial, rolInicial)();
            if (respuesta && respuesta.ok) {
                sessionStorage.setItem('mandel.usuario', respuesta.usuario);
                sessionStorage.setItem('mandel.rol', respuesta.rol);
                sessionStorage.setItem('mandel.cargo', respuesta.cargo);
                sessionStorage.setItem('mandel.integral', respuesta.es_integral ? '1' : '0');
                aplicarDatosEncabezadoAdmin(respuesta.usuario, respuesta.cargo);
                renderizarBotonPanelLateralIntegral(Boolean(respuesta.es_integral), respuesta.rol);
                await verificarPeriodoTrasCargaAdmin();
                return;
            }
            if (respuesta && respuesta.ok === false) {
                sessionStorage.removeItem('mandel.usuario');
                sessionStorage.removeItem('mandel.rol');
                sessionStorage.removeItem('mandel.cargo');
                sessionStorage.removeItem('mandel.integral');
                window.location.replace('/login/login.html');
                return;
            }
        } catch (_error) {
            // Si aún se está conectando Eel, aplica lo guardado en sesión si existe
        }
    }

    const cargoGuardado = sessionStorage.getItem('mandel.cargo') || parametrosAcceso.get('cargo') || '';
    if (usuarioInicial) {
        aplicarDatosEncabezadoAdmin(usuarioInicial, cargoGuardado || 'Administración');
    }
    const integralGuardado = sessionStorage.getItem('mandel.integral') === '1';
    renderizarBotonPanelLateralIntegral(integralGuardado, rolInicial);
    await verificarPeriodoTrasCargaAdmin();
}

if (usuarioSesion || cargoSesion) {
    aplicarDatosEncabezadoAdmin(usuarioSesion, cargoSesion);
}

let temporizadorCargaModulo = null;
let observadorTablaCalificaciones = null;
let seccionesInstitucion = ['1er Año A', '1er Año B', '2do Año A', '3er Año A', '4to Año A', '5to Año A'];
let aplicarFiltroTablaCalificaciones = null;

// Se alimentan exclusivamente desde PostgreSQL vía Eel
let estudiantesBD = [];
let docentesBD = [];

const seccionesAdminDemo = [
    { id: 'LIC-1A', nivel: 'Liceo', etapa: '1er Año', letra: 'A', nombre: '1er Año A', cupo: 35, habilitada: true },
    { id: 'LIC-1B', nivel: 'Liceo', etapa: '1er Año', letra: 'B', nombre: '1er Año B', cupo: 35, habilitada: true },
    { id: 'LIC-2A', nivel: 'Liceo', etapa: '2do Año', letra: 'A', nombre: '2do Año A', cupo: 35, habilitada: true },
    { id: 'LIC-3A', nivel: 'Liceo', etapa: '3er Año', letra: 'A', nombre: '3er Año A', cupo: 35, habilitada: true },
    { id: 'LIC-4A', nivel: 'Liceo', etapa: '4to Año', letra: 'A', nombre: '4to Año A', cupo: 35, habilitada: true },
    { id: 'LIC-5A', nivel: 'Liceo', etapa: '5to Año', letra: 'A', nombre: '5to Año A', cupo: 35, habilitada: true }
];

const materiasFijasLiceo = [
    'Lengua y Literatura',
    'Idiomas',
    'Matemática',
    'Educación Física',
    'Biología, Ambiente y Tecnología',
    'Física',
    'Química',
    'Orientación Vocacional',
    'G.H.S.',
    'Informática Técnica y Práctica'
];

const asignacionesMateriasDemo = [
    { id: 'ASG-01', curso: '1er Año A', materia: 'Matemática', docente: 'Ruiz, Carlos Alberto', dia: 'Lunes', bloque: '7:00 – 8:20' },
    { id: 'ASG-02', curso: '1er Año A', materia: 'Lengua y Literatura', docente: 'Rojas, María Alejandra', dia: 'Martes', bloque: '8:30 – 9:50' },
    { id: 'ASG-03', curso: '2do Año A', materia: 'Biología, Ambiente y Tecnología', docente: 'Mendoza, Elena Sofía', dia: 'Miércoles', bloque: '7:00 – 8:20' },
    { id: 'ASG-04', curso: '3er Año A', materia: 'Física', docente: 'Ruiz, Carlos Alberto', dia: 'Jueves', bloque: '10:00 – 11:20' },
    { id: 'ASG-05', curso: '5to Año A', materia: 'G.H.S.', docente: 'Rojas, María Alejandra', dia: 'Viernes', bloque: '8:30 – 9:50' }
];

function sincronizarSeccionesGlobales() {
    seccionesInstitucion = seccionesAdminDemo
        .filter(sec => sec.habilitada)
        .map(sec => sec.nombre);
    renderizarOpcionesSeccion();
    if (aplicarFiltroTablaCalificaciones) aplicarFiltroTablaCalificaciones();
}

// ================= 1. GESTIÓN DE NAVEGACIÓN LATERAL =================
function activarBoton(botonSeleccionado) {
    document.querySelectorAll('.nav-btn').forEach(btn => btn.classList.remove('active'));
    if (botonSeleccionado) {
        botonSeleccionado.classList.add('active');
    }
}

function mostrarCargaModulo(contenedor, renderizar) {
    window.clearTimeout(temporizadorCargaModulo);
    if (observadorTablaCalificaciones) {
        observadorTablaCalificaciones.disconnect();
        observadorTablaCalificaciones = null;
    }

    contenedor.style.opacity = '0.5';

    temporizadorCargaModulo = window.setTimeout(() => {
        renderizar();
        contenedor.style.opacity = '1';
        contenedor.style.transition = 'opacity 0.2s ease-in-out';
        temporizadorCargaModulo = null;
    }, 150);
}

// ================= 2. VISTA PRINCIPAL (INICIO) =================
function mostrarInicio(boton) {
    activarBoton(boton);
    const contenedor = document.getElementById('main-content');

    mostrarCargaModulo(contenedor, () => {
        contenedor.innerHTML = `
            <div class="welcome-banner course-module-banner home-module-banner">
                <div>
                    <h1>¡Bienvenido(a), <span data-session-user>${usuarioSesion}</span>!</h1>
                    <h2>Gestión Administrativa</h2>
                    <p class="course-module-description">Desde aquí puedes administrar estudiantes, docentes, secciones, horarios y reportes académicos.</p>
                </div>
                <span class="course-catalog-mark home-module-mark" aria-hidden="true">
                    <img src="../img/img_inicio.png" alt="">
                </span>
            </div>

            <div class="widgets-row">
                <section class="widget academic-period-card academic-period-card--centered" aria-labelledby="academic-period-title" data-period-status="${estadoPeriodoActual.estado_codigo || 'in-progress'}">
                    <div class="academic-period-main">
                        <span class="academic-period-icon" aria-hidden="true">
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                                <rect x="3" y="5" width="18" height="16" rx="2"></rect>
                                <path d="M16 3v4M8 3v4M3 11h18"></path>
                            </svg>
                        </span>
                        <div class="academic-period-content">
                            <h3 id="academic-period-title">Período académico actual</h3>
                            <p class="academic-period-year" data-academic-period-year>${estadoPeriodoActual.anio_escolar || '2026 - 2027'}</p>
                        </div>
                        <div data-period-status-container></div>
                    </div>

                    <div class="academic-period-meta">
                        <div class="academic-period-meta-item">
                            <span>Momento / Lapso en curso</span>
                            <strong data-academic-term>${estadoPeriodoActual.momento_actual || 'I Momento'}</strong>
                        </div>
                        <div class="academic-period-meta-item">
                            <span>Código DEA del plantel</span>
                            <strong>OD05361512</strong>
                        </div>
                    </div>
                </section>
                <div class="widget actions">
                    <h3>Accesos directos</h3>
                    <div class="action-buttons action-buttons--shortcuts admin-shortcuts-grid">
                        <button type="button" class="shortcut-button shortcut-button--enroll" data-module="Estudiantes" data-subview="inscribir">
                            <span class="shortcut-icon" aria-hidden="true">
                                <img src="../img/img_estudiante.png" alt="">
                            </span>
                            <span>Inscribir Estudiante</span>
                        </button>
                        <button type="button" class="shortcut-button shortcut-button--assign" data-module="Docentes" data-subview="asignar">
                            <span class="shortcut-icon" aria-hidden="true">
                                <img src="../img/img_profesor.png" alt="">
                            </span>
                            <span>Asignar Materias</span>
                        </button>
                        <button type="button" class="shortcut-button shortcut-button--curriculum" data-module="Materias" data-subview="malla">
                            <span class="shortcut-icon" aria-hidden="true">
                                <img src="../img/img_materias.png" alt="">
                            </span>
                            <span>Malla Curricular</span>
                        </button>
                        <button type="button" class="shortcut-button shortcut-button--search" data-module="Estudiantes" data-subview="consultar">
                            <span class="shortcut-icon" aria-hidden="true">
                                <img src="../img/img_reportes.png" alt="">
                            </span>
                            <span>Consultar Estudiantes</span>
                        </button>
                    </div>
                </div>
            </div>

            <div class="charts-row">
                <div class="chart-box">Distribución por nivel (Gráfico)</div>
                <div class="chart-box">Distribución por año (Gráfico)</div>
                <div class="chart-box">Distribución por grado (Gráfico)</div>
            </div>
        `;
        aplicarDatosEncabezadoAdmin(usuarioSesion, cargoSesion);
        aplicarEstadoPeriodoEnInterfaz(estadoPeriodoActual);
        renderizarBotonPanelLateralIntegral(sessionStorage.getItem('mandel.integral') === '1', sessionStorage.getItem('mandel.rol') || '');
    });
}

// ================= 3. SELECTORES DE SECCIÓN =================
function renderizarOpcionesSeccion() {
    const listaOpciones = document.getElementById('grade-section-options');
    if (!listaOpciones) return;

    const opcionActual = listaOpciones.querySelector('.section-option-input:checked');
    const seccionActual = opcionActual ? opcionActual.value : '';
    const secciones = [...new Set(seccionesInstitucion.map(s => String(s).trim()).filter(Boolean))];
    const mensajeVacio = document.getElementById('grade-section-empty');
    const etiquetaSeleccion = document.getElementById('grade-section-selected-label');

    listaOpciones.replaceChildren();
    mensajeVacio.hidden = secciones.length > 0;

    secciones.forEach((seccion, indice) => {
        const etiqueta = document.createElement('label');
        etiqueta.className = 'section-select-option';

        const casilla = document.createElement('input');
        casilla.className = 'section-option-input';
        casilla.type = 'radio';
        casilla.name = 'grade-section';
        casilla.value = seccion;
        casilla.checked = seccion === seccionActual;
        casilla.id = `grade-section-option-${indice}`;

        const texto = document.createElement('span');
        texto.textContent = seccion;
        etiqueta.append(casilla, texto);
        listaOpciones.appendChild(etiqueta);
    });

    const seccionSeleccionada = listaOpciones.querySelector('.section-option-input:checked');
    etiquetaSeleccion.textContent = seccionSeleccionada ? seccionSeleccionada.value : 'Selecciona una sección';
}

function actualizarSeccionesDesdePython(secciones) {
    if (!Array.isArray(secciones)) return;
    seccionesInstitucion = secciones;
    renderizarOpcionesSeccion();
    if (aplicarFiltroTablaCalificaciones) aplicarFiltroTablaCalificaciones();
}

// ================= UTILIDADES DE TEXTO Y FORMULARIO =================
function normalizarBusquedaAdmin(texto) {
    return String(texto || '')
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
        .trim();
}

function capitalizarPalabras(valor) {
    const raw = String(valor || '');
    const formateado = raw.replace(/(^|\s+)([a-zA-ZáéíóúÁÉÍÓÚñÑüÜ])/g, (_match, esp, letra) => {
        return `${esp}${letra.toLocaleUpperCase('es-VE')}`;
    });
    return { texto: formateado };
}

function formatearCedulaConPrefijo(cedulaStr, prefijoPorDefecto = 'V') {
    const limpio = String(cedulaStr || '').trim().toUpperCase();
    const prefijo = limpio.startsWith('E') ? 'E' : (limpio.startsWith('V') ? 'V' : prefijoPorDefecto);
    const digitos = limpio.replace(/\D/g, '').slice(0, 9);
    return digitos ? `${prefijo}-${digitos}` : '';
}

function primerNombreYApellidoJS(nombre, apellido, cedula = '') {
    const partesNombre = capitalizarPalabras(nombre).texto.trim().split(/\s+/).filter(Boolean);
    const partesApellido = capitalizarPalabras(apellido).texto.trim().split(/\s+/).filter(Boolean);
    const primerNombre = partesNombre[0] || '';
    const primerApellido = partesApellido[0] || '';
    const nombreCorto = [primerNombre, primerApellido].filter(Boolean).join(' ');
    const cedulaFormateada = formatearCedulaConPrefijo(cedula);

    if (nombreCorto && cedulaFormateada) {
        return `${nombreCorto}, ${cedulaFormateada}`;
    }
    return nombreCorto || cedulaFormateada;
}

function limpiarCamposDeBloque(bloqueEl) {
    if (!bloqueEl) return;
    bloqueEl.querySelectorAll('input, select, textarea').forEach(campo => {
        if (campo.disabled && campo.name === 'cargo') return;
        if (campo.tagName === 'SELECT') {
            if (campo.name === 'prefijo_cedula_estudiante' || campo.name === 'prefijo_cedula_representante' || campo.name === 'prefijo_cedula') {
                campo.value = 'V';
            } else if (campo.name === 'sexo') {
                campo.value = campo.querySelector('option[value="No especificado"]') ? 'No especificado' : 'Masculino';
            } else if (campo.name === 'estado_estudiante' || campo.name === 'estado_laboral') {
                campo.value = 'ACTIVO';
            } else if (campo.name === 'parentesco_representante') {
                campo.value = 'Madre / Padre';
            } else if (campo.name === 'grado_academico') {
                campo.value = 'Licenciado';
            } else if (campo.name === 'nivel') {
                campo.value = 'Liceo';
            } else if (campo.options.length > 0) {
                campo.selectedIndex = 0;
            }
        } else {
            campo.value = '';
        }
    });
}

function calcularEdadDesdeFecha(fechaStr) {
    if (!fechaStr) return null;
    const partes = String(fechaStr).split('-');
    if (partes.length !== 3) return null;
    const anio = Number(partes[0]);
    const mes = Number(partes[1]) - 1;
    const dia = Number(partes[2]);
    const nacimiento = new Date(anio, mes, dia);
    if (Number.isNaN(nacimiento.getTime())) return null;

    const hoy = new Date();
    let edad = hoy.getFullYear() - nacimiento.getFullYear();
    const diffMes = hoy.getMonth() - nacimiento.getMonth();
    if (diffMes < 0 || (diffMes === 0 && hoy.getDate() < nacimiento.getDate())) {
        edad--;
    }
    return edad >= 0 ? edad : null;
}

function limitarTelefonoVE(inputEl) {
    if (!inputEl) return;
    const soloDigitos = String(inputEl.value || '').replace(/\D/g, '').slice(0, 11);
    if (inputEl.value !== soloDigitos) {
        inputEl.value = soloDigitos;
    }
}

function deshabilitarAutocompletadoEnContenedor(contenedor) {
    if (!contenedor) return;
    contenedor.querySelectorAll('form').forEach(form => form.setAttribute('autocomplete', 'off'));
    contenedor.querySelectorAll('input').forEach(inp => {
        inp.setAttribute('autocomplete', 'off');
        inp.setAttribute('data-lpignore', 'true');
    });
}

// ================= MÓDULO ESTUDIANTES (ADMINISTRACIÓN) =================
function inicializarModuloEstudiantes(contenedor, subvista = '') {
    const botonesModo = Array.from(contenedor.querySelectorAll('.students-mode-btn'));
    const btnPestanaInscribir = contenedor.querySelector('[data-student-mode="inscribir"]');
    const vistaConsulta = contenedor.querySelector('#students-consult-view');
    const vistaInscripcion = contenedor.querySelector('#students-enroll-view');

    const inpBuscarNombreCedula = contenedor.querySelector('#search-student-query');
    const selGrado = contenedor.querySelector('#filter-student-grado');
    const selGrupo = contenedor.querySelector('#filter-student-grupo');
    const inpEdad = contenedor.querySelector('#filter-student-edad');
    const selEstado = contenedor.querySelector('#filter-student-estado');
    const btnLimpiarFiltros = contenedor.querySelector('#btn-clear-student-filters');

    const tbodyTabla = contenedor.querySelector('#students-admin-tbody');
    const contadorResultados = contenedor.querySelector('#students-admin-count');
    const tituloFormulario = contenedor.querySelector('#student-enrollment-title');
    const btnCancelarFormulario = contenedor.querySelector('#btn-cancel-student-form');
    const btnGuardarEstudiante = contenedor.querySelector('#btn-submit-student-form');
    const formInscripcion = contenedor.querySelector('#student-enrollment-form');
    const mensajeInscripcion = contenedor.querySelector('#student-enrollment-feedback');
    const cuadroReingreso = contenedor.querySelector('#student-reentry-box');

    const selPrefijoEst = formInscripcion ? formInscripcion.querySelector('[name="prefijo_cedula_estudiante"]') : null;
    const inpCedulaDigitosEst = formInscripcion ? formInscripcion.querySelector('[name="cedula_digitos_estudiante"]') : null;
    const inpNombreEst = formInscripcion ? formInscripcion.querySelector('[name="nombre"]') : null;
    const inpApellidoEst = formInscripcion ? formInscripcion.querySelector('[name="apellido"]') : null;
    const inpDireccionEst = formInscripcion ? formInscripcion.querySelector('[name="direccion"]') : null;
    const selEstadoEst = formInscripcion ? formInscripcion.querySelector('[name="estado_estudiante"]') : null;
    const inpTelEstudiante = formInscripcion ? formInscripcion.querySelector('[name="telefono_estudiante"]') : null;

    const inpCondicionSalud = formInscripcion ? formInscripcion.querySelector('[name="condicion_salud"]') : null;
    const inpApoyoPedagogico = formInscripcion ? formInscripcion.querySelector('[name="apoyo_pedagogico"]') : null;
    const inpObsBiopsicosocial = formInscripcion ? formInscripcion.querySelector('[name="observacion_biopsicosocial"]') : null;

    const selPrefijoRep = formInscripcion ? formInscripcion.querySelector('[name="prefijo_cedula_representante"]') : null;
    const inpCedulaDigitosRep = formInscripcion ? formInscripcion.querySelector('[name="cedula_digitos_representante"]') : null;
    const inpNombreRep = formInscripcion ? formInscripcion.querySelector('[name="nombre_representante"]') : null;
    const selParentescoRep = formInscripcion ? formInscripcion.querySelector('[name="parentesco_representante"]') : null;
    const inpTelRepresentante = formInscripcion ? formInscripcion.querySelector('[name="telefono_representante"]') : null;

    let cedulaOriginalBD = null;
    let modoEdicionActivo = false;
    let errorCargaBD = '';
    let temporizadorReingreso = null;

    function ocultarCuadroReingreso() {
        if (!cuadroReingreso) return;
        cuadroReingreso.hidden = true;
        cuadroReingreso.innerHTML = '';
    }

    async function verificarReinscripcionPorCedula() {
        window.clearTimeout(temporizadorReingreso);
        if (!cuadroReingreso) return;

        const prefijo = (selPrefijoEst?.value || 'V').toUpperCase() === 'E' ? 'E' : 'V';
        const digitos = String(inpCedulaDigitosEst?.value || '').replace(/\D/g, '').slice(0, 9);
        if (digitos.length < 7) {
            ocultarCuadroReingreso();
            return;
        }

        const cedulaCompleta = `${prefijo}-${digitos}`;
        if (!window.eel || typeof window.eel.evaluar_reinscripcion_estudiante !== 'function') {
            ocultarCuadroReingreso();
            return;
        }

        temporizadorReingreso = window.setTimeout(async () => {
            try {
                const res = await window.eel.evaluar_reinscripcion_estudiante(cedulaCompleta)();
                if (res && res.ok && res.mostrar_cuadro) {
                    cuadroReingreso.hidden = false;
                    cuadroReingreso.innerHTML = `
                        <strong>Reinscripción detectada (${res.periodo_anterior || 'Período anterior'})</strong>
                        <span>${res.mensaje}</span>
                    `;
                } else {
                    ocultarCuadroReingreso();
                }
            } catch (_err) {
                ocultarCuadroReingreso();
            }
        }, 250);
    }

    function configurarModoFormulario(modoEdicion, estudiante = null) {
        if (!formInscripcion) return;
        ocultarCuadroReingreso();
        if (modoEdicion && estudiante) {
            modoEdicionActivo = true;
            cedulaOriginalBD = String(estudiante.cedula || '').trim().toUpperCase();
            const cedulaMostrada = formatearCedulaConPrefijo(estudiante.cedula);
            const etiquetaPersona = primerNombreYApellidoJS(estudiante.nombre, estudiante.apellido, cedulaMostrada);
            if (btnPestanaInscribir) {
                btnPestanaInscribir.textContent = 'Actualizar Estudiante';
            }
            if (tituloFormulario) {
                tituloFormulario.textContent = `Actualizar datos del estudiante: ${etiquetaPersona}`;
            }
            if (btnGuardarEstudiante) {
                btnGuardarEstudiante.textContent = 'Actualizar estudiante';
            }

            const cedEst = separarCedulaNacionalidad(estudiante.cedula, '');
            if (selPrefijoEst) selPrefijoEst.value = cedEst.prefijo;
            if (inpCedulaDigitosEst) inpCedulaDigitosEst.value = cedEst.digitos;

            inpNombreEst.value = capitalizarPalabras(estudiante.nombre || '').texto;
            inpApellidoEst.value = capitalizarPalabras(estudiante.apellido || '').texto;
            formInscripcion.querySelector('[name="fecha_nacimiento"]').value = estudiante.fecha_nacimiento || '';
            formInscripcion.querySelector('[name="sexo"]').value = estudiante.sexo || 'Masculino';
            inpTelEstudiante.value = estudiante.telefono_estudiante || '';
            inpDireccionEst.value = capitalizarPalabras(estudiante.direccion || '').texto;

            if (selEstadoEst) selEstadoEst.value = estudiante.estado_estudiante || 'ACTIVO';
            formInscripcion.querySelector('[name="asignatura_pendiente"]').value = estudiante.asignatura_pendiente || '';

            if (inpCondicionSalud) inpCondicionSalud.value = estudiante.condicion_salud || '';
            if (inpApoyoPedagogico) inpApoyoPedagogico.value = estudiante.apoyo_pedagogico || '';
            if (inpObsBiopsicosocial) inpObsBiopsicosocial.value = estudiante.observacion_biopsicosocial || '';

            const cedRep = separarCedulaNacionalidad(estudiante.cedula_representante || '', '');
            if (selPrefijoRep) selPrefijoRep.value = cedRep.prefijo;
            if (inpCedulaDigitosRep) inpCedulaDigitosRep.value = cedRep.digitos;
            if (inpNombreRep) inpNombreRep.value = estudiante.nombre_representante || '';
            if (selParentescoRep) selParentescoRep.value = estudiante.parentesco_representante || 'Madre / Padre';
            inpTelRepresentante.value = estudiante.telefono_representante || '';
            verificarReinscripcionPorCedula();
        } else {
            modoEdicionActivo = false;
            cedulaOriginalBD = null;
            if (btnPestanaInscribir) {
                btnPestanaInscribir.textContent = 'Inscribir Estudiante';
            }
            if (tituloFormulario) {
                tituloFormulario.textContent = 'Registrar Nuevo Estudiante';
            }
            if (btnGuardarEstudiante) {
                btnGuardarEstudiante.textContent = 'Guardar estudiante';
            }
            formInscripcion.reset();
            if (selPrefijoEst) selPrefijoEst.value = 'V';
            if (selPrefijoRep) selPrefijoRep.value = 'V';
            if (selEstadoEst) selEstadoEst.value = 'ACTIVO';
        }
    }

    function cambiarModo(modo, estudianteParaEditar = null) {
        const esInscribir = modo === 'inscribir';
        botonesModo.forEach(btn => {
            const activa = btn.dataset.studentMode === modo;
            btn.classList.toggle('is-active', activa);
            btn.setAttribute('aria-selected', String(activa));
        });
        if (vistaConsulta) {
            vistaConsulta.hidden = esInscribir;
            vistaConsulta.style.display = esInscribir ? 'none' : 'block';
        }
        if (vistaInscripcion) {
            vistaInscripcion.hidden = !esInscribir;
            vistaInscripcion.style.display = esInscribir ? 'flex' : 'none';
        }
        if (!esInscribir) {
            configurarModoFormulario(false);
            if (mensajeInscripcion) mensajeInscripcion.hidden = true;
            cargarEstudiantesDesdeBD();
        } else if (estudianteParaEditar) {
            configurarModoFormulario(true, estudianteParaEditar);
        } else {
            configurarModoFormulario(false);
        }
    }

    function poblarFiltros() {
        const gradoPrev = selGrado.value;
        const grupoPrev = selGrupo.value;

        const grados = [...new Set(estudiantesBD.map(e => e.grado_cursando).filter(Boolean))];
        const grupos = [...new Set(estudiantesBD.map(e => e.codigo_grupo).filter(Boolean))];

        selGrado.replaceChildren(new Option('Todos los grados / años', ''));
        grados.forEach(g => selGrado.add(new Option(g, g)));

        selGrupo.replaceChildren(new Option('Todos los grupos / secciones', ''));
        grupos.forEach(gp => selGrupo.add(new Option(gp, gp)));

        if ([...selGrado.options].some(o => o.value === gradoPrev)) selGrado.value = gradoPrev;
        if ([...selGrupo.options].some(o => o.value === grupoPrev)) selGrupo.value = grupoPrev;
    }

    function filtrarEstudiantes() {
        const consultaLimpia = normalizarBusquedaAdmin(inpBuscarNombreCedula.value);
        const digitosCedula = String(inpBuscarNombreCedula.value || '').replace(/\D/g, '');
        const gradoFiltro = selGrado.value;
        const grupoFiltro = selGrupo.value;
        const edadFiltro = inpEdad.value.trim() !== '' ? Number(inpEdad.value) : null;
        const estadoFiltro = selEstado.value;

        const filtrados = estudiantesBD.filter(est => {
            const cedulaSoloDigitos = String(est.cedula || '').replace(/\D/g, '');
            const coincidePrefijoCedula = digitosCedula.length > 0 && cedulaSoloDigitos.startsWith(digitosCedula);
            const textoCompleto = normalizarBusquedaAdmin(
                `${est.cedula} ${est.nombre} ${est.apellido} ${est.grado_cursando} ${est.codigo_grupo} ${est.sexo} ${est.direccion} ${est.telefono_estudiante} ${est.telefono_representante} ${est.nombre_representante} ${est.condicion_salud}`
            );

            if (consultaLimpia && !textoCompleto.includes(consultaLimpia) && !coincidePrefijoCedula) {
                return false;
            }
            if (gradoFiltro && est.grado_cursando !== gradoFiltro) return false;
            if (grupoFiltro && est.codigo_grupo !== grupoFiltro) return false;

            const edadActual = calcularEdadDesdeFecha(est.fecha_nacimiento);
            if (edadFiltro !== null && edadActual !== edadFiltro) return false;

            if (estadoFiltro === 'activo' && !est.estado) return false;
            if (estadoFiltro === 'inactivo' && est.estado) return false;

            return true;
        });

        tbodyTabla.replaceChildren();

        if (!filtrados.length) {
            const tr = document.createElement('tr');
            let mensajeVacio = 'No hay estudiantes disponibles o registrados en la base de datos.';
            if (errorCargaBD) {
                mensajeVacio = errorCargaBD;
            } else if (estudiantesBD.length > 0) {
                mensajeVacio = 'No se encontraron estudiantes que coincidan con los filtros aplicados.';
            }
            tr.innerHTML = `<td colspan="9" style="text-align:center; padding: 18px; color: #777;">${mensajeVacio}</td>`;
            tbodyTabla.appendChild(tr);
        } else {
            filtrados.forEach(est => {
                const cedulaMostrada = formatearCedulaConPrefijo(est.cedula) || '—';
                const edad = calcularEdadDesdeFecha(est.fecha_nacimiento);
                const nombreFmt = capitalizarPalabras(est.nombre).texto.trim();
                const apellidoFmt = capitalizarPalabras(est.apellido).texto.trim();
                const nombreCompleto = [apellidoFmt, nombreFmt].filter(Boolean).join(', ');
                const telefonoMostrar = est.telefono_estudiante || est.telefono_representante || '—';
                const claseEstado = est.estado ? 'student-status-badge--activo' : 'student-status-badge--inactivo';
                const textoEstado = est.estado ? 'Activo' : 'Inactivo';
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><strong>${cedulaMostrada}</strong></td>
                    <td>${nombreCompleto || '—'}</td>
                    <td>${edad !== null ? `${edad} años` : '—'}</td>
                    <td>${est.sexo || '—'}</td>
                    <td><span class="students-level-pill">${est.grado_cursando || '—'}</span></td>
                    <td>${est.codigo_grupo || '—'}</td>
                    <td>${telefonoMostrar}</td>
                    <td><span class="student-status-badge ${claseEstado}">${textoEstado}</span></td>
                    <td>
                        <button type="button" class="docente-edit-btn" data-edit-student-cedula="${est.cedula}">Editar</button>
                    </td>
                `;
                tbodyTabla.appendChild(tr);
            });
        }

        if (!estudiantesBD.length) {
            contadorResultados.textContent = 'No hay estudiantes disponibles o registrados';
        } else {
            contadorResultados.textContent = `${filtrados.length} ${filtrados.length === 1 ? 'estudiante encontrado' : 'estudiantes encontrados'}`;
        }
    }

    async function cargarEstudiantesDesdeBD() {
        errorCargaBD = '';
        if (window.eel && typeof window.eel.listar_estudiantes === 'function') {
            try {
                const respuesta = await window.eel.listar_estudiantes()();
                if (respuesta && respuesta.ok) {
                    estudiantesBD = Array.isArray(respuesta.estudiantes) ? respuesta.estudiantes : [];
                } else {
                    estudiantesBD = [];
                    errorCargaBD = (respuesta && respuesta.mensaje) || 'No se pudieron cargar los estudiantes desde la base de datos.';
                }
            } catch (_error) {
                estudiantesBD = [];
                errorCargaBD = 'No hay conexión con la base de datos para consultar estudiantes.';
            }
        } else {
            estudiantesBD = [];
            errorCargaBD = 'Servicio de base de datos no disponible.';
        }

        poblarFiltros();
        filtrarEstudiantes();
    }

    botonesModo.forEach(btn => {
        btn.addEventListener('click', () => cambiarModo(btn.dataset.studentMode));
    });

    tbodyTabla.addEventListener('click', (e) => {
        const btnEditar = e.target.closest('[data-edit-student-cedula]');
        if (!btnEditar) return;
        const cedulaBuscada = btnEditar.dataset.editStudentCedula;
        const estudiante = estudiantesBD.find(item => item.cedula === cedulaBuscada);
        if (estudiante) {
            cambiarModo('inscribir', estudiante);
        }
    });

    [inpBuscarNombreCedula, selGrado, selGrupo, inpEdad, selEstado].forEach(el => {
        if (!el) return;
        el.addEventListener('input', filtrarEstudiantes);
        el.addEventListener('change', filtrarEstudiantes);
    });

    if (btnLimpiarFiltros) {
        btnLimpiarFiltros.addEventListener('click', () => {
            inpBuscarNombreCedula.value = '';
            selGrado.value = '';
            selGrupo.value = '';
            inpEdad.value = '';
            selEstado.value = '';
            filtrarEstudiantes();
        });
    }

    if (formInscripcion) {
        formInscripcion.addEventListener('click', (e) => {
            const btnLimpiarBloque = e.target.closest('[data-clear-block]');
            if (!btnLimpiarBloque) return;
            const bloque = btnLimpiarBloque.closest('.students-form-group');
            limpiarCamposDeBloque(bloque);
            if (bloque && bloque.contains(inpCedulaDigitosEst)) {
                ocultarCuadroReingreso();
            }
        });
    }

    if (btnCancelarFormulario) {
        btnCancelarFormulario.addEventListener('click', () => {
            cambiarModo('consultar');
        });
    }

    if (inpCedulaDigitosEst) {
        inpCedulaDigitosEst.addEventListener('input', () => {
            inpCedulaDigitosEst.value = String(inpCedulaDigitosEst.value || '').replace(/\D/g, '').slice(0, 9);
            verificarReinscripcionPorCedula();
        });
    }

    if (selPrefijoEst) {
        selPrefijoEst.addEventListener('change', verificarReinscripcionPorCedula);
    }

    if (inpCedulaDigitosRep) {
        inpCedulaDigitosRep.addEventListener('input', () => {
            inpCedulaDigitosRep.value = String(inpCedulaDigitosRep.value || '').replace(/\D/g, '').slice(0, 9);
        });
    }

    [
        inpNombreEst,
        inpApellidoEst,
        inpDireccionEst,
        inpCondicionSalud,
        inpApoyoPedagogico,
        inpObsBiopsicosocial,
        inpNombreRep
    ].forEach(inp => {
        if (!inp) return;
        inp.addEventListener('input', () => {
            const res = capitalizarPalabras(inp.value);
            if (res.texto !== inp.value) inp.value = res.texto;
        });
    });

    [inpTelEstudiante, inpTelRepresentante].forEach(inp => {
        if (!inp) return;
        inp.addEventListener('input', () => limitarTelefonoVE(inp));
    });

    if (formInscripcion) {
        formInscripcion.addEventListener('submit', async (e) => {
            e.preventDefault();
            const datosForm = Object.fromEntries(new FormData(formInscripcion).entries());

            const prefijoEst = (datosForm.prefijo_cedula_estudiante || 'V').toUpperCase() === 'E' ? 'E' : 'V';
            const digitosEst = String(datosForm.cedula_digitos_estudiante || '').replace(/\D/g, '').slice(0, 9);
            const cedula = digitosEst ? `${prefijoEst}-${digitosEst}` : '';

            const prefijoRep = (datosForm.prefijo_cedula_representante || 'V').toUpperCase() === 'E' ? 'E' : 'V';
            const digitosRep = String(datosForm.cedula_digitos_representante || '').replace(/\D/g, '').slice(0, 9);
            const cedulaRepresentante = digitosRep ? `${prefijoRep}-${digitosRep}` : '';

            const nombre = capitalizarPalabras(datosForm.nombre).texto.trim();
            const apellido = capitalizarPalabras(datosForm.apellido).texto.trim();
            const fechaNacimiento = String(datosForm.fecha_nacimiento || '').trim();

            if (!cedula || !nombre || !apellido || !fechaNacimiento) return;

            const payload = {
                cedula,
                nombre,
                apellido,
                fecha_nacimiento: fechaNacimiento,
                direccion: capitalizarPalabras(datosForm.direccion).texto.trim(),
                sexo: String(datosForm.sexo || '').trim(),
                telefono_estudiante: String(datosForm.telefono_estudiante || '').replace(/\D/g, '').slice(0, 11),
                asignatura_pendiente: capitalizarPalabras(datosForm.asignatura_pendiente).texto.trim(),
                estado_estudiante: String(datosForm.estado_estudiante || 'ACTIVO').trim().toUpperCase(),
                condicion_salud: capitalizarPalabras(datosForm.condicion_salud).texto.trim(),
                apoyo_pedagogico: capitalizarPalabras(datosForm.apoyo_pedagogico).texto.trim(),
                observacion_biopsicosocial: capitalizarPalabras(datosForm.observacion_biopsicosocial).texto.trim(),
                cedula_representante: cedulaRepresentante,
                nombre_representante: capitalizarPalabras(datosForm.nombre_representante).texto.trim(),
                parentesco_representante: String(datosForm.parentesco_representante || 'Madre / Padre').trim(),
                telefono_representante: String(datosForm.telefono_representante || '').replace(/\D/g, '').slice(0, 11)
            };

            try {
                let respuesta = null;
                if (modoEdicionActivo && cedulaOriginalBD && window.eel && typeof window.eel.actualizar_estudiante === 'function') {
                    respuesta = await window.eel.actualizar_estudiante(cedulaOriginalBD, payload)();
                } else if (window.eel && typeof window.eel.guardar_estudiante === 'function') {
                    respuesta = await window.eel.guardar_estudiante(payload)();
                } else {
                    mensajeInscripcion.hidden = false;
                    mensajeInscripcion.textContent = 'No se pudo conectar con Python para guardar en la base de datos.';
                    return;
                }

                mensajeInscripcion.hidden = false;
                if (respuesta && respuesta.ok) {
                    mensajeInscripcion.textContent = respuesta.mensaje || `Estudiante ${nombre} ${apellido} guardado en la base de datos.`;
                    configurarModoFormulario(false);
                    await cargarEstudiantesDesdeBD();
                } else {
                    mensajeInscripcion.textContent = (respuesta && respuesta.mensaje) || 'No se pudo guardar el estudiante.';
                }
            } catch (_error) {
                mensajeInscripcion.hidden = false;
                mensajeInscripcion.textContent = 'Ocurrió un error al comunicarse con la base de datos.';
            }
        });
    }

    deshabilitarAutocompletadoEnContenedor(contenedor);
    poblarFiltros();
    filtrarEstudiantes();
    cargarEstudiantesDesdeBD();
    cambiarModo(subvista === 'inscribir' ? 'inscribir' : 'consultar');
}

// ================= MÓDULO DOCENTES (ADMINISTRACIÓN) =================
function cargoDesdeNivelJS(nivel) {
    const limpio = String(nivel || '').trim().toLowerCase();
    if (limpio === 'primaria') return 'Docente - Primaria';
    if (limpio === 'ambos') return 'Docente - Integral';
    return 'Docente - Liceo';
}

function separarCedulaNacionalidad(cedulaStr, nacionalidadStr = '') {
    const limpio = String(cedulaStr || '').trim().toUpperCase();
    const nacLimpia = String(nacionalidadStr || '').trim().toLowerCase();
    let prefijo = 'V';
    if (nacLimpia.startsWith('ext') || limpio.startsWith('E')) {
        prefijo = 'E';
    }
    const digitos = limpio.replace(/\D/g, '').slice(0, 9);
    return { prefijo, digitos };
}

function inicializarModuloDocentes(contenedor) {
    const botonesModo = Array.from(contenedor.querySelectorAll('.students-mode-btn'));
    const btnPestanaRegistrar = contenedor.querySelector('[data-docente-mode="registrar"]');
    const vistaConsulta = contenedor.querySelector('#docentes-consult-view');
    const vistaRegistro = contenedor.querySelector('#docentes-register-view');

    const selNivel = contenedor.querySelector('#filter-docente-nivel');
    const selEstado = contenedor.querySelector('#filter-docente-estado');
    const inpBuscar = contenedor.querySelector('#search-docente');
    const btnLimpiarFiltros = contenedor.querySelector('#btn-clear-docente-filters');
    const contador = contenedor.querySelector('#docentes-admin-count');
    const tbody = contenedor.querySelector('#docentes-admin-tbody');
    const dialogoPerfil = contenedor.querySelector('#teacher-profile-dialog');
    const btnCerrarPerfil = contenedor.querySelector('#teacher-profile-dialog-close');

    const tituloForm = contenedor.querySelector('#docente-form-title');
    const btnGuardarDocente = contenedor.querySelector('#btn-submit-docente-form');
    const formDocente = contenedor.querySelector('#docente-form');
    const btnCancelarEdicion = contenedor.querySelector('#btn-cancel-docente-edit');
    const feedback = contenedor.querySelector('#docente-form-feedback');

    const selPrefijoCedula = formDocente.querySelector('[name="prefijo_cedula"]');
    const inpCedulaDigitos = formDocente.querySelector('[name="cedula_digitos"]');
    const inpNombre = formDocente.querySelector('[name="nombre"]');
    const inpApellido = formDocente.querySelector('[name="apellido"]');
    const inpFechaNacimiento = formDocente.querySelector('[name="fecha_nacimiento"]');
    const selSexo = formDocente.querySelector('[name="sexo"]');
    const inpTelefono = formDocente.querySelector('[name="telefono"]');
    const inpCorreo = formDocente.querySelector('[name="correo"]');
    const inpDireccion = formDocente.querySelector('[name="direccion"]');
    const selGradoAcademico = formDocente.querySelector('[name="grado_academico"]');
    const selFormNivel = formDocente.querySelector('[name="nivel"]');
    const inpCargo = formDocente.querySelector('[name="cargo"]');
    const selFormEstado = formDocente.querySelector('[name="estado_laboral"]');

    let cedulaEditando = null;
    let errorCargaDocentes = '';

    function mostrarPerfilDocente(docente) {
        if (!dialogoPerfil || !docente) return;

        const nombre = capitalizarPalabras(docente.nombre || '').texto.trim();
        const apellido = capitalizarPalabras(docente.apellido || '').texto.trim();
        const nombreCompleto = [nombre, apellido].filter(Boolean).join(' ') || 'Docente';
        const iniciales = [nombre, apellido]
            .filter(Boolean)
            .map(parte => parte.charAt(0))
            .join('')
            .toLocaleUpperCase('es')
            .slice(0, 2);
        const valores = {
            'teacher-profile-title': nombreCompleto,
            'teacher-profile-id': formatearCedulaConPrefijo(docente.cedula) || 'No registrada',
            'teacher-profile-birth': docente.fecha_nacimiento || 'No registrada',
            'teacher-profile-sex': docente.sexo || 'No especificado',
            'teacher-profile-phone': docente.telefono || 'No registrado',
            'teacher-profile-email': docente.correo || 'No registrado',
            'teacher-profile-address': docente.direccion || 'No registrada',
            'teacher-profile-level-detail': docente.nivel || 'Liceo',
            'teacher-profile-academic-degree': docente.grado_academico || 'No registrado',
            'teacher-profile-role': docente.cargo || cargoDesdeNivelJS(docente.nivel),
            'teacher-profile-subject': docente.asignatura_impartida || 'No registrada',
            'teacher-profile-status': docente.estado ? 'Activo' : 'Inactivo',
            'teacher-profile-user': docente.tiene_usuario ? 'Asignado' : 'Sin usuario'
        };

        Object.entries(valores).forEach(([id, valor]) => {
            const elemento = dialogoPerfil.querySelector(`#${id}`);
            if (elemento) elemento.textContent = valor;
        });

        const avatar = dialogoPerfil.querySelector('#teacher-profile-avatar');
        if (avatar) avatar.textContent = iniciales || 'D';

        if (!dialogoPerfil.open) dialogoPerfil.showModal();
    }

    function sincronizarCargoInformativo() {
        if (inpCargo) {
            inpCargo.value = cargoDesdeNivelJS(selFormNivel.value);
        }
    }

    function configurarFormularioDocente(modoEdicion, docente = null) {
        if (modoEdicion && docente) {
            cedulaEditando = docente.cedula;
            const etiquetaDocente = primerNombreYApellidoJS(docente.nombre, docente.apellido, docente.cedula);
            if (btnPestanaRegistrar) {
                btnPestanaRegistrar.textContent = 'Actualizar Docente';
            }
            tituloForm.textContent = `Actualizar datos del docente: ${etiquetaDocente}`;
            if (btnGuardarDocente) btnGuardarDocente.textContent = 'Actualizar docente';
            const separada = separarCedulaNacionalidad(docente.cedula, docente.nacionalidad);
            selPrefijoCedula.value = separada.prefijo;
            inpCedulaDigitos.value = separada.digitos;
            inpNombre.value = capitalizarPalabras(docente.nombre || '').texto;
            inpApellido.value = capitalizarPalabras(docente.apellido || '').texto;
            inpFechaNacimiento.value = docente.fecha_nacimiento || '';
            selSexo.value = docente.sexo || 'No especificado';
            inpTelefono.value = docente.telefono || '';
            inpCorreo.value = docente.correo || '';
            inpDireccion.value = capitalizarPalabras(docente.direccion || '').texto;
            selGradoAcademico.value = docente.grado_academico || 'Licenciado';
            selFormNivel.value = docente.nivel || 'Liceo';
            selFormEstado.value = docente.estado ? 'ACTIVO' : 'INACTIVO';
        } else {
            cedulaEditando = null;
            if (btnPestanaRegistrar) {
                btnPestanaRegistrar.textContent = 'Registrar Docente';
            }
            tituloForm.textContent = 'Registrar Nuevo Docente';
            if (btnGuardarDocente) btnGuardarDocente.textContent = 'Guardar docente y crear usuario';
            formDocente.reset();
            selPrefijoCedula.value = 'V';
            selSexo.value = 'No especificado';
            selGradoAcademico.value = 'Licenciado';
            selFormNivel.value = 'Liceo';
            selFormEstado.value = 'ACTIVO';
        }
        if (btnCancelarEdicion) {
            btnCancelarEdicion.hidden = false;
        }
        sincronizarCargoInformativo();
    }

    function cambiarModoDocentes(modo, docenteParaEditar = null) {
        const esRegistrar = modo === 'registrar';
        botonesModo.forEach(btn => {
            const activa = btn.dataset.docenteMode === modo;
            btn.classList.toggle('is-active', activa);
            btn.setAttribute('aria-selected', String(activa));
        });
        if (vistaConsulta) {
            vistaConsulta.hidden = esRegistrar;
            vistaConsulta.style.display = esRegistrar ? 'none' : 'flex';
        }
        if (vistaRegistro) {
            vistaRegistro.hidden = !esRegistrar;
            vistaRegistro.style.display = esRegistrar ? 'flex' : 'none';
        }
        if (!esRegistrar) {
            configurarFormularioDocente(false);
            if (feedback) feedback.hidden = true;
            cargarDocentesDesdeBD();
        } else if (docenteParaEditar) {
            configurarFormularioDocente(true, docenteParaEditar);
        } else {
            configurarFormularioDocente(false);
        }
    }

    function renderizarTablaDocentes() {
        const q = normalizarBusquedaAdmin(inpBuscar.value);
        const digitosQuery = String(inpBuscar.value || '').replace(/\D/g, '');
        const nivelFiltro = selNivel.value;
        const estadoFiltro = selEstado.value;

        const filtrados = docentesBD.filter(doc => {
            const cedulaDigitos = String(doc.cedula || '').replace(/\D/g, '');
            const coincidePrefijoCedula = digitosQuery.length > 0 && cedulaDigitos.startsWith(digitosQuery);
            if (nivelFiltro && doc.nivel !== nivelFiltro) return false;
            if (estadoFiltro === 'activo' && !doc.estado) return false;
            if (estadoFiltro === 'inactivo' && doc.estado) return false;
            const texto = normalizarBusquedaAdmin(
                `${doc.cedula} ${doc.nombre} ${doc.apellido} ${doc.cargo} ${doc.nivel} ${doc.correo} ${doc.telefono}`
            );
            if (q && !texto.includes(q) && !coincidePrefijoCedula) {
                return false;
            }
            return true;
        });

        tbody.replaceChildren();

        if (!filtrados.length) {
            const tr = document.createElement('tr');
            let msg = 'No hay docentes registrados en la base de datos.';
            if (errorCargaDocentes) {
                msg = errorCargaDocentes;
            } else if (docentesBD.length > 0) {
                msg = 'No se encontraron docentes con los filtros actuales.';
            }
            tr.innerHTML = `<td colspan="7" style="text-align:center; padding: 18px; color: #777;">${msg}</td>`;
            tbody.appendChild(tr);
        } else {
            filtrados.forEach(doc => {
                const cedulaMostrada = formatearCedulaConPrefijo(doc.cedula) || '—';
                const nombreFmt = capitalizarPalabras(doc.nombre).texto.trim();
                const apellidoFmt = capitalizarPalabras(doc.apellido).texto.trim();
                const nombreCompleto = [apellidoFmt, nombreFmt].filter(Boolean).join(', ');
                const nivelLower = String(doc.nivel || 'liceo').toLowerCase();
                const claseNivel = ['primaria', 'liceo', 'ambos'].includes(nivelLower) ? nivelLower : 'liceo';
                const claseEstado = doc.estado ? 'student-status-badge--activo' : 'student-status-badge--inactivo';
                const textoEstado = doc.estado ? 'Activo' : 'Inactivo';
                const avisoSinUsuario = doc.tiene_usuario === false
                    ? ' <span class="student-status-badge student-status-badge--inactivo">Sin usuario</span>'
                    : '';
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><strong>${cedulaMostrada}</strong></td>
                    <td>${nombreCompleto || '—'}${avisoSinUsuario}</td>
                    <td><span class="docente-level-pill docente-level-pill--${claseNivel}">${doc.nivel || 'Liceo'}</span></td>
                    <td>${doc.cargo || cargoDesdeNivelJS(doc.nivel)}</td>
                    <td>${doc.telefono || '—'}</td>
                    <td><span class="student-status-badge ${claseEstado}">${textoEstado}</span></td>
                    <td>
                        <div class="teacher-actions-cell">
                            <button type="button" class="teacher-profile-button" data-view-docente-cedula="${doc.cedula}">Ver perfil</button>
                            <button type="button" class="docente-edit-btn" data-edit-docente-cedula="${doc.cedula}">Editar</button>
                        </div>
                    </td>
                `;
                tbody.appendChild(tr);
            });
        }

        if (!docentesBD.length) {
            contador.textContent = 'No hay docentes registrados';
        } else {
            contador.textContent = `${filtrados.length} ${filtrados.length === 1 ? 'docente encontrado' : 'docentes encontrados'}`;
        }
    }

    async function cargarDocentesDesdeBD() {
        errorCargaDocentes = '';
        if (window.eel && typeof window.eel.listar_docentes === 'function') {
            try {
                const respuesta = await window.eel.listar_docentes()();
                if (respuesta && respuesta.ok) {
                    docentesBD = Array.isArray(respuesta.docentes) ? respuesta.docentes : [];
                } else {
                    docentesBD = [];
                    errorCargaDocentes = (respuesta && respuesta.mensaje) || 'No se pudieron cargar los docentes desde la base de datos.';
                }
            } catch (_error) {
                docentesBD = [];
                errorCargaDocentes = 'No hay conexión con la base de datos para consultar docentes.';
            }
        } else {
            docentesBD = [];
            errorCargaDocentes = 'Servicio de base de datos no disponible.';
        }
        renderizarTablaDocentes();
    }

    botonesModo.forEach(btn => {
        btn.addEventListener('click', () => cambiarModoDocentes(btn.dataset.docenteMode));
    });

    selFormNivel.addEventListener('change', sincronizarCargoInformativo);

    inpCedulaDigitos.addEventListener('input', () => {
        inpCedulaDigitos.value = String(inpCedulaDigitos.value || '').replace(/\D/g, '').slice(0, 9);
    });

    inpTelefono.addEventListener('input', () => limitarTelefonoVE(inpTelefono));

    [inpNombre, inpApellido, inpDireccion].forEach(inp => {
        if (!inp) return;
        inp.addEventListener('input', () => {
            const res = capitalizarPalabras(inp.value);
            if (res.texto !== inp.value) inp.value = res.texto;
        });
    });

    [selNivel, selEstado, inpBuscar].forEach(el => {
        el.addEventListener('change', renderizarTablaDocentes);
        el.addEventListener('input', renderizarTablaDocentes);
    });

    if (btnLimpiarFiltros) {
        btnLimpiarFiltros.addEventListener('click', () => {
            selNivel.value = '';
            selEstado.value = '';
            inpBuscar.value = '';
            renderizarTablaDocentes();
        });
    }

    if (formDocente) {
        formDocente.addEventListener('click', (e) => {
            const btnLimpiarBloque = e.target.closest('[data-clear-block]');
            if (!btnLimpiarBloque) return;
            const bloque = btnLimpiarBloque.closest('.docentes-form-group');
            limpiarCamposDeBloque(bloque);
            sincronizarCargoInformativo();
        });
    }

    btnCancelarEdicion.addEventListener('click', () => cambiarModoDocentes('consultar'));

    if (btnCerrarPerfil) {
        btnCerrarPerfil.addEventListener('click', () => dialogoPerfil.close());
    }

    if (dialogoPerfil) {
        dialogoPerfil.addEventListener('click', event => {
            if (event.target === dialogoPerfil) dialogoPerfil.close();
        });
    }

    tbody.addEventListener('click', (e) => {
        const btnVerPerfil = e.target.closest('[data-view-docente-cedula]');
        if (btnVerPerfil) {
            const docente = docentesBD.find(item => item.cedula === btnVerPerfil.dataset.viewDocenteCedula);
            mostrarPerfilDocente(docente);
            return;
        }

        const btnEditar = e.target.closest('[data-edit-docente-cedula]');
        if (!btnEditar) return;
        const doc = docentesBD.find(item => item.cedula === btnEditar.dataset.editDocenteCedula);
        if (doc) cambiarModoDocentes('registrar', doc);
    });

    formDocente.addEventListener('submit', async (e) => {
        e.preventDefault();
        const prefijo = (selPrefijoCedula.value || 'V').toUpperCase() === 'E' ? 'E' : 'V';
        const digitos = String(inpCedulaDigitos.value || '').replace(/\D/g, '').slice(0, 9);
        const cedulaCompleta = digitos ? `${prefijo}-${digitos}` : '';
        const nacionalidad = prefijo === 'E' ? 'Extranjero' : 'Venezolano';
        const nombre = capitalizarPalabras(inpNombre.value).texto.trim();
        const apellido = capitalizarPalabras(inpApellido.value).texto.trim();
        const nivel = selFormNivel.value;
        const cargo = cargoDesdeNivelJS(nivel);
        const estadoLaboral = selFormEstado.value;

        if (!cedulaCompleta || !nombre || !apellido) return;

        const payload = {
            cedula: cedulaCompleta,
            nacionalidad,
            nombre,
            apellido,
            fecha_nacimiento: inpFechaNacimiento.value.trim(),
            sexo: selSexo.value,
            telefono: String(inpTelefono.value || '').replace(/\D/g, '').slice(0, 11),
            correo: inpCorreo.value.trim(),
            direccion: capitalizarPalabras(inpDireccion.value).texto.trim(),
            grado_academico: selGradoAcademico.value,
            nivel,
            cargo,
            asignatura_impartida: nivel,
            estado_laboral: estadoLaboral
        };

        try {
            let respuesta = null;
            if (cedulaEditando && window.eel && typeof window.eel.actualizar_docente === 'function') {
                respuesta = await window.eel.actualizar_docente(cedulaEditando, payload)();
            } else if (window.eel && typeof window.eel.guardar_docente === 'function') {
                respuesta = await window.eel.guardar_docente(payload)();
            } else {
                feedback.hidden = false;
                feedback.textContent = 'No se pudo conectar con Python para guardar el docente.';
                return;
            }

            feedback.hidden = false;
            if (respuesta && respuesta.ok) {
                feedback.textContent = respuesta.mensaje || `Docente guardado. Usuario y clave: ${digitos}.`;
                configurarFormularioDocente(false);
                await cargarDocentesDesdeBD();
            } else {
                feedback.textContent = (respuesta && respuesta.mensaje) || 'No se pudo guardar el docente.';
            }
        } catch (_error) {
            feedback.hidden = false;
            feedback.textContent = 'Ocurrió un error al comunicarse con la base de datos.';
        }
    });

    deshabilitarAutocompletadoEnContenedor(contenedor);
    renderizarTablaDocentes();
    cargarDocentesDesdeBD();
    cambiarModoDocentes('consultar');
}

// ================= MÓDULO SECCIONES (ADMINISTRACIÓN) =================
function inicializarModuloSecciones(contenedor) {
    const botonesModo = Array.from(contenedor.querySelectorAll('[data-seccion-mode]'));
    const vistaConsulta = contenedor.querySelector('#secciones-consult-view');
    const vistaModificar = contenedor.querySelector('#secciones-modify-view');

    const selNivel = contenedor.querySelector('#filter-seccion-nivel');
    const inpBuscar = contenedor.querySelector('#search-seccion');
    const contador = contenedor.querySelector('#secciones-admin-count');
    const gridCajas = contenedor.querySelector('#primaria-sections-grid');

    const formNueva = contenedor.querySelector('#seccion-create-form');
    const selNivelNueva = formNueva.querySelector('[name="nivel"]');
    const selEtapaNueva = formNueva.querySelector('[name="etapa"]');
    const selLetraNueva = formNueva.querySelector('[name="letra"]');
    const inpCupoNueva = formNueva.querySelector('[name="cupo"]');
    const btnCancelarSeccion = contenedor.querySelector('#btn-cancel-seccion-edit');
    const feedback = contenedor.querySelector('#seccion-feedback');
    const avisoError = contenedor.querySelector('#seccion-warning-box');

    const btnModifyAddStudents = contenedor.querySelector('#btn-modify-add-students');
    const btnModifyToggleTeacher = contenedor.querySelector('#btn-modify-toggle-teacher');
    const modifyTeacherPanel = contenedor.querySelector('#modify-teacher-panel');
    const selModifyTeacher = contenedor.querySelector('#modify-teacher-select');
    const btnModifyConfirmTeacher = contenedor.querySelector('#btn-modify-confirm-teacher');
    const btnModifyCancelTeacher = contenedor.querySelector('#btn-modify-cancel-teacher');
    const modifyAvailableCount = contenedor.querySelector('#modify-available-students-count');
    const modifyAvailableList = contenedor.querySelector('#modify-available-students-list');

    const modalBackdrop = contenedor.querySelector('#seccion-detail-backdrop');
    const modalDialog = contenedor.querySelector('#seccion-detail-modal');
    const btnCerrarModal = contenedor.querySelector('#btn-close-seccion-modal');
    const btnVolverCajasModal = contenedor.querySelector('#btn-modal-back-cards');
    const modalBadge = contenedor.querySelector('#seccion-modal-badge');
    const modalTitulo = contenedor.querySelector('#seccion-modal-title');
    const modalMeta = contenedor.querySelector('#seccion-modal-meta');
    const btnAddStudents = contenedor.querySelector('#btn-modal-add-students');
    const btnToggleTeacher = contenedor.querySelector('#btn-modal-toggle-teacher');
    const teacherPanel = contenedor.querySelector('#seccion-modal-teacher-panel');
    const selTeacherModal = contenedor.querySelector('#seccion-modal-teacher-select');
    const btnConfirmTeacher = contenedor.querySelector('#btn-modal-confirm-teacher');
    const btnCancelTeacher = contenedor.querySelector('#btn-modal-cancel-teacher');
    const modalAlert = contenedor.querySelector('#seccion-modal-alert');
    const modalFeedback = contenedor.querySelector('#seccion-modal-feedback');
    const modalStudentsList = contenedor.querySelector('#seccion-modal-students-list');

    let seccionesPrimariaJSON = [];
    let seccionActivaModalId = null;

    function mostrarFeedback(texto) {
        if (avisoError) { avisoError.hidden = true; avisoError.textContent = ''; }
        if (feedback) { feedback.hidden = false; feedback.textContent = texto; }
    }

    function mostrarAvisoError(texto) {
        if (feedback) { feedback.hidden = true; feedback.textContent = ''; }
        if (avisoError) { avisoError.hidden = false; avisoError.textContent = texto; }
    }

    function limpiarMensajes() {
        if (feedback) { feedback.hidden = true; feedback.textContent = ''; }
        if (avisoError) { avisoError.hidden = true; avisoError.textContent = ''; }
    }

    function limpiarMensajesModal() {
        if (modalAlert) { modalAlert.hidden = true; modalAlert.textContent = ''; }
        if (modalFeedback) { modalFeedback.hidden = true; modalFeedback.textContent = ''; }
    }

    function obtenerEstudiantesDisponiblesParaGrado(etapa) {
        const etapaNorm = normalizarBusquedaAdmin(etapa);
        const sinGrupo = estudiantesBD.filter(est => {
            const grupo = String(est.codigo_grupo || '').trim();
            const estadoActivo = String(est.estado_estudiante || 'ACTIVO').trim().toUpperCase() !== 'INACTIVO';
            return !grupo && estadoActivo;
        });

        const conGradoPrevioSinGrupo = sinGrupo.filter(est => {
            const gradoEst = normalizarBusquedaAdmin(est.grado_cursando);
            return gradoEst && gradoEst === etapaNorm;
        });

        if (conGradoPrevioSinGrupo.length) {
            return conGradoPrevioSinGrupo.map(est => ({
                ...est,
                criterioDisponible: `Grado previo: ${est.grado_cursando}`
            }));
        }

        const rangoEdad = RANGO_EDAD_GRADO_PRIMARIA[etapa];
        const sinGradoNiGrupo = sinGrupo.filter(est => !String(est.grado_cursando || '').trim());

        if (rangoEdad) {
            const [minEdad, maxEdad] = rangoEdad;
            const porEdad = sinGradoNiGrupo.filter(est => {
                const edad = calcularEdadDesdeFecha(est.fecha_nacimiento);
                return edad !== null && edad >= minEdad && edad <= maxEdad;
            });
            if (porEdad.length) {
                return porEdad.map(est => {
                    const edad = calcularEdadDesdeFecha(est.fecha_nacimiento);
                    return {
                        ...est,
                        criterioDisponible: edad !== null ? `${edad} años` : 'Sin grado'
                    };
                });
            }
        }

        return sinGradoNiGrupo.map(est => {
            const edad = calcularEdadDesdeFecha(est.fecha_nacimiento);
            return {
                ...est,
                criterioDisponible: edad !== null ? `${edad} años` : 'Sin grado previo'
            };
        });
    }

    function renderizarEstudiantesDisponiblesEnModificar() {
        if (!modifyAvailableList || !modifyAvailableCount) return;
        const nivel = selNivelNueva.value;
        const etapa = selEtapaNueva.value;

        modifyAvailableList.replaceChildren();
        if (nivel !== 'Primaria') {
            modifyAvailableCount.textContent = 'Disponible para Primaria';
            modifyAvailableList.innerHTML = '<p class="course-module-description">La asignación automática por grado/edad aplica para Educación Básica (Primaria).</p>';
            return;
        }

        const disponibles = obtenerEstudiantesDisponiblesParaGrado(etapa);
        modifyAvailableCount.textContent = `${disponibles.length} ${disponibles.length === 1 ? 'disponible' : 'disponibles'} para ${etapa}`;

        if (!disponibles.length) {
            modifyAvailableList.innerHTML = '<p class="course-module-description">No hay estudiantes sin sección disponibles para este criterio en este momento.</p>';
            return;
        }

        disponibles.forEach((est, idx) => {
            const nombreCompleto = [est.apellido, est.nombre].filter(Boolean).join(', ') || '—';
            const item = document.createElement('div');
            item.className = 'seccion-student-item-card';
            item.innerHTML = `
                <span class="seccion-student-order">#${idx + 1}</span>
                <div>
                    <strong>${nombreCompleto}</strong>
                    <span>${est.cedula || '—'} • ${est.criterioDisponible}</span>
                </div>
            `;
            modifyAvailableList.appendChild(item);
        });
    }

    function configurarControlesPorNivel(nivel, etapaActual = '', letraActual = '') {
        const esPrimaria = nivel === 'Primaria';
        selEtapaNueva.replaceChildren();
        selLetraNueva.replaceChildren();

        if (esPrimaria) {
            GRADOS_PRIMARIA_FIJOS_JS.forEach(g => selEtapaNueva.add(new Option(g, g)));
            LETRAS_PRIMARIA_FIJAS_JS.forEach(l => selLetraNueva.add(new Option(l, l)));
            inpCupoNueva.max = String(CUPO_MAXIMO_PRIMARIA_JS);
            inpCupoNueva.value = String(CUPO_MAXIMO_PRIMARIA_JS);
        } else {
            ['1er Año', '2do Año', '3er Año', '4to Año', '5to Año'].forEach(a => selEtapaNueva.add(new Option(a, a)));
            ['A', 'B', 'C', 'D', 'E'].forEach(l => selLetraNueva.add(new Option(l, l)));
            inpCupoNueva.max = '60';
            inpCupoNueva.value = '35';
        }

        if (etapaActual && [...selEtapaNueva.options].some(o => o.value === etapaActual)) {
            selEtapaNueva.value = etapaActual;
        }
        if (letraActual && [...selLetraNueva.options].some(o => o.value === letraActual)) {
            selLetraNueva.value = letraActual;
        }

        renderizarEstudiantesDisponiblesEnModificar();
    }

    function poblarSelectDocentes(selectEl) {
        if (!selectEl) return;
        selectEl.replaceChildren();
        docentesBD.forEach(doc => {
            const nombreFmt = [doc.apellido, doc.nombre].filter(Boolean).join(', ') || doc.cedula;
            const nivelDoc = doc.nivel || 'Liceo';
            selectEl.add(new Option(`${nombreFmt} (${doc.cedula}) — ${nivelDoc}`, doc.cedula));
        });
    }

    async function cargarSeccionesPrimariaDesdeJSON() {
        if (!window.eel || typeof window.eel.listar_secciones_primaria !== 'function') {
            seccionesPrimariaJSON = [];
            return;
        }
        try {
            const res = await window.eel.listar_secciones_primaria()();
            seccionesPrimariaJSON = (res && res.ok && Array.isArray(res.secciones)) ? res.secciones : [];
        } catch (_err) {
            seccionesPrimariaJSON = [];
        }
    }

    async function refrescarEstudiantesBD() {
        if (!window.eel || typeof window.eel.listar_estudiantes !== 'function') return;
        try {
            const resEst = await window.eel.listar_estudiantes()();
            if (resEst && resEst.ok && Array.isArray(resEst.estudiantes)) {
                estudiantesBD = resEst.estudiantes;
            }
        } catch (_e) {}
    }

    async function asegurarSeccionPrimariaActual() {
        const etapa = selEtapaNueva.value.trim();
        const letra = selLetraNueva.value.trim().toUpperCase();
        const cupo = Math.max(1, Math.min(Number(inpCupoNueva.value) || CUPO_MAXIMO_PRIMARIA_JS, CUPO_MAXIMO_PRIMARIA_JS));

        let existente = seccionesPrimariaJSON.find(
            item => normalizarBusquedaAdmin(item.etapa) === normalizarBusquedaAdmin(etapa)
                && String(item.letra || '').toUpperCase() === letra
        );

        if (!existente && window.eel && typeof window.eel.guardar_seccion_primaria === 'function') {
            const resCrear = await window.eel.guardar_seccion_primaria({ etapa, letra, cupo })();
            if (resCrear && resCrear.ok) {
                await cargarSeccionesPrimariaDesdeJSON();
                existente = seccionesPrimariaJSON.find(
                    item => normalizarBusquedaAdmin(item.etapa) === normalizarBusquedaAdmin(etapa)
                        && String(item.letra || '').toUpperCase() === letra
                );
            }
        }

        return existente || null;
    }

    function obtenerTodasLasSecciones() {
        const liceoItems = seccionesAdminDemo
            .filter(s => s.nivel === 'Liceo')
            .map(s => {
                const alumnosSec = estudiantesBD.filter(
                    est => normalizarBusquedaAdmin(est.codigo_grupo) === normalizarBusquedaAdmin(s.letra || s.nombre)
                );
                return {
                    ...s,
                    docente: s.docente || '',
                    inscritos: alumnosSec.length,
                    alumnos: alumnosSec
                };
            });

        return [...seccionesPrimariaJSON, ...liceoItems];
    }

    function abrirModalSeccion(seccionId) {
        const todas = obtenerTodasLasSecciones();
        const sec = todas.find(item => String(item.id) === String(seccionId));
        if (!sec || !modalBackdrop || !modalDialog) return;

        seccionActivaModalId = sec.id;
        limpiarMensajesModal();
        if (teacherPanel) teacherPanel.hidden = true;
        poblarSelectDocentes(selTeacherModal);

        const periodoTexto = estadoPeriodoActual.anio_escolar || 'Sin asignar';
        const docenteTexto = sec.docente
            ? `${sec.docente}${sec.docente_cedula ? ` (${sec.docente_cedula})` : ''}`
            : 'Sin docente asignado';

        if (modalBadge) modalBadge.textContent = sec.nivel.toUpperCase();
        if (modalTitulo) modalTitulo.textContent = `${sec.etapa} • Sección ${sec.letra}`;
        if (modalMeta) {
            modalMeta.innerHTML = `
                <span><strong>Docente asignado:</strong> ${docenteTexto}</span>
                <span><strong>Grado / Año:</strong> ${sec.etapa}</span>
                <span><strong>Sección:</strong> ${sec.letra}</span>
                <span><strong>Cupos:</strong> ${sec.inscritos || 0} / ${sec.cupo || CUPO_MAXIMO_PRIMARIA_JS}</span>
                <span><strong>Período actual:</strong> ${periodoTexto}</span>
            `;
        }

        const alumnos = Array.isArray(sec.alumnos) ? sec.alumnos : [];
        modalStudentsList.replaceChildren();
        if (!alumnos.length) {
            modalStudentsList.innerHTML = '<p class="course-module-description">Aún no hay estudiantes asignados a esta sección.</p>';
        } else {
            alumnos.forEach((est, idx) => {
                const nombreCompleto = [est.apellido, est.nombre].filter(Boolean).join(', ') || '—';
                const chip = document.createElement('div');
                chip.className = 'seccion-student-item-card';
                chip.innerHTML = `
                    <span class="seccion-student-order">#${idx + 1}</span>
                    <div>
                        <strong>${nombreCompleto}</strong>
                        <span>${est.cedula || '—'} • ${est.estado_estudiante || 'ACTIVO'}</span>
                    </div>
                `;
                modalStudentsList.appendChild(chip);
            });
        }

        if (btnAddStudents) btnAddStudents.hidden = sec.nivel !== 'Primaria';
        if (btnToggleTeacher) btnToggleTeacher.hidden = sec.nivel !== 'Primaria';

        modalBackdrop.hidden = false;
        modalDialog.hidden = false;
    }

    function cerrarModalSeccion() {
        seccionActivaModalId = null;
        if (teacherPanel) teacherPanel.hidden = true;
        limpiarMensajesModal();
        if (modalBackdrop) modalBackdrop.hidden = true;
        if (modalDialog) modalDialog.hidden = true;
    }

    function renderizarCajas() {
        const nivelFiltro = selNivel.value;
        const q = normalizarBusquedaAdmin(inpBuscar.value);
        const todas = obtenerTodasLasSecciones();

        const filtradas = todas.filter(sec => {
            if (nivelFiltro && sec.nivel !== nivelFiltro) return false;
            if (q && !normalizarBusquedaAdmin(`${sec.nombre} ${sec.etapa} ${sec.nivel} ${sec.docente || ''}`).includes(q)) {
                return false;
            }
            return true;
        });

        gridCajas.replaceChildren();
        if (!filtradas.length) {
            gridCajas.innerHTML = '<p class="course-module-description">No hay secciones para mostrar con este filtro. Ve a "Modificar Secciones" para crear o configurar una sección.</p>';
        } else {
            filtradas.forEach(sec => {
                const card = document.createElement('article');
                card.className = 'primaria-section-card';
                card.dataset.sectionCardId = sec.id;

                const docenteLabel = sec.docente
                    ? `${sec.docente}${sec.docente_cedula ? ` (${sec.docente_cedula})` : ''}`
                    : 'Sin docente asignado';

                card.innerHTML = `
                    <div class="primaria-section-card-top">
                        <h4 class="primaria-section-title">${sec.etapa} • Sección ${sec.letra}</h4>
                        <span class="primaria-section-cupo">${sec.inscritos || 0} / ${sec.cupo || CUPO_MAXIMO_PRIMARIA_JS}</span>
                    </div>
                    <div class="primaria-section-teacher">
                        <span>Nivel: <strong>${sec.nivel}</strong></span><br>
                        <span>Docente: <strong>${docenteLabel}</strong></span>
                    </div>
                    <span class="seccion-card-open-hint">Desplegar sección →</span>
                `;
                gridCajas.appendChild(card);
            });
        }

        contador.textContent = `${filtradas.length} ${filtradas.length === 1 ? 'sección' : 'secciones'}`;
        renderizarEstudiantesDisponiblesEnModificar();
        sincronizarSeccionesGlobales();
    }

    function cambiarModoSecciones(modo) {
        const esModificar = modo === 'modificar';
        botonesModo.forEach(btn => {
            const activa = btn.dataset.seccionMode === modo;
            btn.classList.toggle('is-active', activa);
            btn.setAttribute('aria-selected', String(activa));
        });

        vistaConsulta.hidden = esModificar;
        vistaConsulta.style.display = esModificar ? 'none' : 'flex';
        vistaModificar.hidden = !esModificar;
        vistaModificar.style.display = esModificar ? 'flex' : 'none';
        limpiarMensajes();
        if (esModificar) {
            renderizarEstudiantesDisponiblesEnModificar();
        }
    }

    botonesModo.forEach(btn => {
        btn.addEventListener('click', () => cambiarModoSecciones(btn.dataset.seccionMode));
    });

    selNivelNueva.addEventListener('change', () => {
        if (modifyTeacherPanel) modifyTeacherPanel.hidden = true;
        configurarControlesPorNivel(selNivelNueva.value);
    });

    selEtapaNueva.addEventListener('change', () => {
        renderizarEstudiantesDisponiblesEnModificar();
    });

    btnCancelarSeccion.addEventListener('click', () => {
        if (modifyTeacherPanel) modifyTeacherPanel.hidden = true;
        configurarControlesPorNivel(selNivelNueva.value || 'Primaria');
        limpiarMensajes();
    });

    [selNivel, inpBuscar].forEach(el => {
        el.addEventListener('change', renderizarCajas);
        el.addEventListener('input', renderizarCajas);
    });

    formNueva.addEventListener('submit', async (e) => {
        e.preventDefault();
        const nivel = selNivelNueva.value;
        const etapa = selEtapaNueva.value.trim();
        const letra = selLetraNueva.value.trim().toUpperCase();
        const cupo = Math.max(1, Math.min(Number(inpCupoNueva.value) || CUPO_MAXIMO_PRIMARIA_JS, CUPO_MAXIMO_PRIMARIA_JS));

        if (!etapa || !letra) return;

        if (nivel === 'Primaria') {
            if (!window.eel || typeof window.eel.guardar_seccion_primaria !== 'function') {
                mostrarAvisoError('No se pudo conectar con Python para guardar en el JSON.');
                return;
            }
            const res = await window.eel.guardar_seccion_primaria({ etapa, letra, cupo })();
            if (res && res.ok) {
                await cargarSeccionesPrimariaDesdeJSON();
                renderizarCajas();
                mostrarFeedback(res.mensaje || `Sección ${etapa} ${letra} guardada.`);
            } else {
                mostrarAvisoError((res && res.mensaje) || 'No se pudo guardar la sección de Primaria.');
            }
        } else {
            const nombre = `${etapa} ${letra}`;
            const existente = seccionesAdminDemo.find(s => s.nivel === 'Liceo' && normalizarBusquedaAdmin(s.nombre) === normalizarBusquedaAdmin(nombre));
            if (existente) {
                existente.cupo = cupo;
                existente.habilitada = true;
            } else {
                seccionesAdminDemo.push({
                    id: `LIC-${Date.now().toString().slice(-4)}`,
                    nivel: 'Liceo',
                    etapa,
                    letra,
                    nombre,
                    cupo,
                    habilitada: true
                });
            }
            renderizarCajas();
            mostrarFeedback(`Sección ${nombre} configurada en Liceo.`);
        }
    });

    if (btnModifyAddStudents) {
        btnModifyAddStudents.addEventListener('click', async () => {
            if (selNivelNueva.value !== 'Primaria') {
                mostrarAvisoError('La asignación automática por grado/edad aplica para Educación Básica (Primaria).');
                return;
            }
            if (!window.eel || typeof window.eel.asignar_estudiantes_seccion_primaria !== 'function') return;

            const sec = await asegurarSeccionPrimariaActual();
            if (!sec) {
                mostrarAvisoError('No se pudo preparar la sección para asignar estudiantes.');
                return;
            }

            const res = await window.eel.asignar_estudiantes_seccion_primaria(sec.id)();
            if (res && res.ok) {
                await refrescarEstudiantesBD();
                await cargarSeccionesPrimariaDesdeJSON();
                renderizarCajas();
                mostrarFeedback(res.mensaje);
            } else {
                mostrarAvisoError((res && res.mensaje) || 'No se pudieron asignar estudiantes.');
            }
        });
    }

    if (btnModifyToggleTeacher) {
        btnModifyToggleTeacher.addEventListener('click', () => {
            if (selNivelNueva.value !== 'Primaria') {
                mostrarAvisoError('La asignación directa de docente de sección aplica para Educación Básica (Primaria).');
                return;
            }
            limpiarMensajes();
            poblarSelectDocentes(selModifyTeacher);
            if (modifyTeacherPanel) modifyTeacherPanel.hidden = !modifyTeacherPanel.hidden;
        });
    }

    if (btnModifyCancelTeacher) {
        btnModifyCancelTeacher.addEventListener('click', () => {
            if (modifyTeacherPanel) modifyTeacherPanel.hidden = true;
        });
    }

    if (btnModifyConfirmTeacher) {
        btnModifyConfirmTeacher.addEventListener('click', async () => {
            if (!selModifyTeacher) return;
            if (!window.eel || typeof window.eel.asignar_docente_seccion_primaria !== 'function') return;

            const sec = await asegurarSeccionPrimariaActual();
            if (!sec) {
                mostrarAvisoError('No se pudo preparar la sección para asignar docente.');
                return;
            }

            const res = await window.eel.asignar_docente_seccion_primaria(sec.id, selModifyTeacher.value)();
            if (res && res.ok) {
                if (modifyTeacherPanel) modifyTeacherPanel.hidden = true;
                await cargarSeccionesPrimariaDesdeJSON();
                renderizarCajas();
                mostrarFeedback(res.mensaje);
            } else {
                mostrarAvisoError((res && res.mensaje) || 'No se puede asignar este docente a Primaria.');
            }
        });
    }

    gridCajas.addEventListener('click', (e) => {
        const card = e.target.closest('[data-section-card-id]');
        if (!card) return;
        abrirModalSeccion(card.dataset.sectionCardId);
    });

    if (btnAddStudents) {
        btnAddStudents.addEventListener('click', async () => {
            if (!seccionActivaModalId) return;
            if (!window.eel || typeof window.eel.asignar_estudiantes_seccion_primaria !== 'function') return;

            const res = await window.eel.asignar_estudiantes_seccion_primaria(seccionActivaModalId)();
            if (res && res.ok) {
                await refrescarEstudiantesBD();
                await cargarSeccionesPrimariaDesdeJSON();
                renderizarCajas();
                const idActual = seccionActivaModalId;
                abrirModalSeccion(idActual);
                if (modalFeedback) {
                    modalFeedback.hidden = false;
                    modalFeedback.textContent = res.mensaje;
                }
            } else if (modalAlert) {
                modalAlert.hidden = false;
                modalAlert.textContent = (res && res.mensaje) || 'No se pudieron asignar estudiantes.';
            }
        });
    }

    if (btnToggleTeacher) {
        btnToggleTeacher.addEventListener('click', () => {
            limpiarMensajesModal();
            poblarSelectDocentes(selTeacherModal);
            if (teacherPanel) teacherPanel.hidden = !teacherPanel.hidden;
        });
    }

    if (btnCancelTeacher) {
        btnCancelTeacher.addEventListener('click', () => {
            if (teacherPanel) teacherPanel.hidden = true;
        });
    }

    if (btnConfirmTeacher) {
        btnConfirmTeacher.addEventListener('click', async () => {
            if (!seccionActivaModalId || !selTeacherModal) return;
            const cedulaDoc = selTeacherModal.value;
            if (!window.eel || typeof window.eel.asignar_docente_seccion_primaria !== 'function') return;

            const res = await window.eel.asignar_docente_seccion_primaria(seccionActivaModalId, cedulaDoc)();
            if (res && res.ok) {
                if (teacherPanel) teacherPanel.hidden = true;
                await cargarSeccionesPrimariaDesdeJSON();
                renderizarCajas();
                const idActual = seccionActivaModalId;
                abrirModalSeccion(idActual);
                if (modalFeedback) {
                    modalFeedback.hidden = false;
                    modalFeedback.textContent = res.mensaje;
                }
            } else if (modalAlert) {
                modalAlert.hidden = false;
                modalAlert.textContent = (res && res.mensaje) || 'No se puede asignar este docente a Primaria.';
            }
        });
    }

    if (btnCerrarModal) btnCerrarModal.addEventListener('click', cerrarModalSeccion);
    if (btnVolverCajasModal) btnVolverCajasModal.addEventListener('click', cerrarModalSeccion);
    if (modalBackdrop) modalBackdrop.addEventListener('click', cerrarModalSeccion);

    deshabilitarAutocompletadoEnContenedor(contenedor);
    configurarControlesPorNivel(selNivelNueva.value || 'Primaria');
    cambiarModoSecciones('consultar');

    (async () => {
        if (window.eel && typeof window.eel.listar_docentes === 'function' && !docentesBD.length) {
            try {
                const resDoc = await window.eel.listar_docentes()();
                if (resDoc && resDoc.ok && Array.isArray(resDoc.docentes)) {
                    docentesBD = resDoc.docentes;
                }
            } catch (_e) {}
        }
        await refrescarEstudiantesBD();
        await cargarSeccionesPrimariaDesdeJSON();
        renderizarCajas();
    })();
}

// ================= MÓDULO MATERIAS (ADMINISTRACIÓN) =================
function inicializarModuloMaterias(contenedor) {
    const selCurso = contenedor.querySelector('#materia-curso-select');
    const selMateria = contenedor.querySelector('#materia-fija-select');
    const selDocente = contenedor.querySelector('#materia-docente-select');
    const selDia = contenedor.querySelector('#materia-dia-select');
    const selBloque = contenedor.querySelector('#materia-bloque-select');
    const formAsignar = contenedor.querySelector('#materia-assign-form');
    const feedback = contenedor.querySelector('#materia-feedback');

    const filtroDocente = contenedor.querySelector('#filter-materia-docente');
    const filtroCurso = contenedor.querySelector('#filter-materia-curso');
    const inpBuscar = contenedor.querySelector('#search-materia');
    const contador = contenedor.querySelector('#materias-admin-count');
    const tbody = contenedor.querySelector('#materias-admin-tbody');

    function poblarSelectsMaterias() {
        const cursosLiceo = seccionesAdminDemo.filter(s => s.habilitada && s.nivel === 'Liceo');
        const docentesActivos = docentesBD.filter(d => d.estado && d.nivel !== 'Primaria');

        selCurso.replaceChildren();
        cursosLiceo.forEach(c => selCurso.add(new Option(c.nombre, c.nombre)));

        selMateria.replaceChildren();
        materiasFijasLiceo.forEach(m => selMateria.add(new Option(m, m)));

        selDocente.replaceChildren();
        docentesActivos.forEach(d => {
            const nombreFmt = [d.apellido, d.nombre].filter(Boolean).join(', ');
            selDocente.add(new Option(`${nombreFmt} (${d.cargo})`, nombreFmt));
        });

        const docentePrev = filtroDocente.value;
        const cursoPrev = filtroCurso.value;

        filtroDocente.replaceChildren(new Option('Todos los docentes', ''));
        [...new Set(asignacionesMateriasDemo.map(a => a.docente))].forEach(d => {
            filtroDocente.add(new Option(d, d));
        });

        filtroCurso.replaceChildren(new Option('Todos los cursos', ''));
        cursosLiceo.forEach(c => filtroCurso.add(new Option(c.nombre, c.nombre)));

        if ([...filtroDocente.options].some(o => o.value === docentePrev)) filtroDocente.value = docentePrev;
        if ([...filtroCurso.options].some(o => o.value === cursoPrev)) filtroCurso.value = cursoPrev;
    }

    function renderizarTablaAsignaciones() {
        const docFiltro = filtroDocente.value;
        const cursoFiltro = filtroCurso.value;
        const q = normalizarBusquedaAdmin(inpBuscar.value);

        const filtradas = asignacionesMateriasDemo.filter(item => {
            if (docFiltro && item.docente !== docFiltro) return false;
            if (cursoFiltro && item.curso !== cursoFiltro) return false;
            if (q && !normalizarBusquedaAdmin(`${item.materia} ${item.curso} ${item.docente} ${item.dia} ${item.bloque}`).includes(q)) {
                return false;
            }
            return true;
        });

        tbody.replaceChildren();

        if (!filtradas.length) {
            const tr = document.createElement('tr');
            tr.innerHTML = '<td colspan="6" style="text-align:center; padding: 18px; color: #777;">No hay asignaciones de materias que coincidan con el filtro.</td>';
            tbody.appendChild(tr);
        } else {
            filtradas.forEach(item => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><strong>${item.materia}</strong></td>
                    <td>${item.curso}</td>
                    <td>${item.docente}</td>
                    <td>${item.dia}</td>
                    <td><span class="materia-bloque-tag">${item.bloque}</span></td>
                    <td>
                        <button type="button" class="materia-remove-btn" data-remove-id="${item.id}">Quitar</button>
                    </td>
                `;
                tbody.appendChild(tr);
            });
        }

        contador.textContent = `${filtradas.length} ${filtradas.length === 1 ? 'asignación activa' : 'asignaciones activas'} · ${materiasFijasLiceo.length} materias fijas`;
    }

    formAsignar.addEventListener('submit', (e) => {
        e.preventDefault();
        const curso = selCurso.value;
        const materia = selMateria.value;
        const docente = selDocente.value;
        const dia = selDia.value;
        const bloque = selBloque.value;

        if (!curso || !materia || !docente) return;

        const existente = asignacionesMateriasDemo.find(
            a => a.curso === curso && normalizarBusquedaAdmin(a.materia) === normalizarBusquedaAdmin(materia)
        );

        if (existente) {
            existente.docente = docente;
            existente.dia = dia;
            existente.bloque = bloque;
            feedback.textContent = `Actualizada la asignación de "${materia}" en ${curso} (${docente} · ${dia} ${bloque}).`;
        } else {
            asignacionesMateriasDemo.unshift({
                id: `ASG-${Date.now().toString().slice(-4)}`,
                curso,
                materia,
                docente,
                dia,
                bloque
            });
            feedback.textContent = `Asignada "${materia}" a ${curso} con ${docente} (${dia} ${bloque}).`;
        }

        feedback.hidden = false;
        poblarSelectsMaterias();
        renderizarTablaAsignaciones();
    });

    tbody.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-remove-id]');
        if (!btn) return;
        const idx = asignacionesMateriasDemo.findIndex(a => a.id === btn.dataset.removeId);
        if (idx !== -1) {
            asignacionesMateriasDemo.splice(idx, 1);
            poblarSelectsMaterias();
            renderizarTablaAsignaciones();
        }
    });

    [filtroDocente, filtroCurso, inpBuscar].forEach(el => {
        el.addEventListener('change', renderizarTablaAsignaciones);
        el.addEventListener('input', renderizarTablaAsignaciones);
    });

    deshabilitarAutocompletadoEnContenedor(contenedor);
    poblarSelectsMaterias();
    renderizarTablaAsignaciones();
}

// ================= 4. CARGA DINÁMICA DE MÓDULOS =================
function seleccionarModulo(modulo, boton, subvista = '') {
    activarBoton(boton);
    const contenedor = document.getElementById('main-content');

    mostrarCargaModulo(contenedor, () => {
        let contenidoInterno = `
            <div class="widget">
                <p>Espacio de trabajo para <strong>${modulo}</strong>${subvista ? ` (${subvista})` : ''}. Aquí se cargarán los formularios y registros desde PostgreSQL vía Eel.</p>
            </div>
        `;

        if (modulo === 'Notas') {
            contenidoInterno = `
                <div class="widget" style="margin-bottom: 20px;">
                    <div class="admin-filters-grid">
                        <div class="section-select" id="grade-section-select">
                            <span class="admin-label">Filtrar tabla por sección</span>
                            <div class="section-select-control">
                                <button type="button" class="section-select-toggle" id="grade-section-toggle" aria-haspopup="true" aria-expanded="false">
                                    <span id="grade-section-selected-label">Selecciona una sección</span>
                                    <span>▼</span>
                                </button>
                                <div class="section-select-menu" id="grade-section-menu" hidden>
                                    <p class="section-select-empty" id="grade-section-empty">No hay secciones registradas.</p>
                                    <div class="section-select-options" id="grade-section-options"></div>
                                </div>
                            </div>
                        </div>

                        <div>
                            <label class="admin-label" for="grade-student-search">Buscar estudiante en la sección</label>
                            <input id="grade-student-search" class="admin-input" type="search" placeholder="Nombre o cédula del estudiante...">
                        </div>
                    </div>
                </div>

                <div class="widget" id="grades-table-panel" hidden>
                    <table class="admin-table">
                        <thead>
                            <tr>
                                <th>Cédula</th>
                                <th>Alumno</th>
                                <th>Momento 1</th>
                                <th>Momento 2</th>
                                <th>Momento 3</th>
                                <th>Definitiva</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr data-section="1er año a">
                                <td>V-32.145.890</td>
                                <td>Pérez, María</td>
                                <td><input type="number" min="1" max="20" class="grade-lapso-input" placeholder="00"></td>
                                <td><input type="number" min="1" max="20" class="grade-lapso-input" placeholder="00"></td>
                                <td><input type="number" min="1" max="20" class="grade-lapso-input" placeholder="00"></td>
                                <td class="grade-final"><strong>—</strong></td>
                            </tr>
                            <tr data-section="1er año a">
                                <td>V-31.987.654</td>
                                <td>Gómez, Carlos</td>
                                <td><input type="number" min="1" max="20" class="grade-lapso-input" placeholder="00"></td>
                                <td><input type="number" min="1" max="20" class="grade-lapso-input" placeholder="00"></td>
                                <td><input type="number" min="1" max="20" class="grade-lapso-input" placeholder="00"></td>
                                <td class="grade-final"><strong>—</strong></td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            `;
        }

        if (modulo === 'Materias') {
            contenidoInterno = `
                <section class="materias-admin-module">
                    <div class="widget">
                        <h3>Asignar Materia Fija, Docente y Horario por Curso</h3>
                        <form id="materia-assign-form" class="materias-assign-grid">
                            <div class="students-filter-field">
                                <label class="admin-label" for="materia-curso-select">Curso / Sección</label>
                                <select id="materia-curso-select" class="students-select"></select>
                            </div>
                            <div class="students-filter-field">
                                <label class="admin-label" for="materia-fija-select">Materia (Malla fija)</label>
                                <select id="materia-fija-select" class="students-select"></select>
                            </div>
                            <div class="students-filter-field">
                                <label class="admin-label" for="materia-docente-select">Docente asignado</label>
                                <select id="materia-docente-select" class="students-select"></select>
                            </div>
                            <div class="students-filter-field">
                                <label class="admin-label" for="materia-dia-select">Día</label>
                                <select id="materia-dia-select" class="students-select">
                                    <option value="Lunes">Lunes</option>
                                    <option value="Martes">Martes</option>
                                    <option value="Miércoles">Miércoles</option>
                                    <option value="Jueves">Jueves</option>
                                    <option value="Viernes">Viernes</option>
                                </select>
                            </div>
                            <div class="students-filter-field">
                                <label class="admin-label" for="materia-bloque-select">Bloque horario</label>
                                <select id="materia-bloque-select" class="students-select">
                                    <option value="7:00 – 8:20">7:00 – 8:20</option>
                                    <option value="8:30 – 9:50">8:30 – 9:50</option>
                                    <option value="10:00 – 11:20">10:00 – 11:20</option>
                                </select>
                            </div>
                            <div class="students-filter-field">
                                <button type="submit" class="btn-amarillo secciones-submit-btn">Guardar asignación</button>
                            </div>
                        </form>
                        <p id="materia-feedback" class="students-enrollment-feedback" hidden></p>
                    </div>

                    <div class="widget">
                        <div class="materias-filter-bar">
                            <div class="students-filter-field">
                                <label class="admin-label" for="filter-materia-docente">Vista por docente</label>
                                <select id="filter-materia-docente" class="students-select"></select>
                            </div>
                            <div class="students-filter-field">
                                <label class="admin-label" for="filter-materia-curso">Curso / Sección</label>
                                <select id="filter-materia-curso" class="students-select"></select>
                            </div>
                            <div class="students-filter-field">
                                <label class="admin-label" for="search-materia">Buscar materia, docente o bloque</label>
                                <input id="search-materia" class="admin-input" type="search" placeholder="Ej. Matemática, Ruiz o 7:00...">
                            </div>
                        </div>

                        <div class="students-admin-actions-bar" style="margin-bottom: 12px; border-top: none; padding-top: 0;">
                            <span id="materias-admin-count" class="students-admin-count" role="status" aria-live="polite"></span>
                        </div>

                        <div class="grade-table-scroll">
                            <table class="admin-table">
                                <thead>
                                    <tr>
                                        <th>Materia</th>
                                        <th>Curso / Sección</th>
                                        <th>Docente</th>
                                        <th>Día</th>
                                        <th>Horario / Bloque</th>
                                        <th>Acción</th>
                                    </tr>
                                </thead>
                                <tbody id="materias-admin-tbody"></tbody>
                            </table>
                        </div>
                    </div>
                </section>
            `;
        }

        if (modulo === 'Secciones') {
            contenidoInterno = `
                <section class="secciones-admin-module">
                    <div class="widget docentes-unified-card">
                        <div class="students-mode-switch" role="tablist" aria-label="Acción del módulo Secciones">
                            <button type="button" class="students-mode-btn is-active" role="tab" aria-selected="true" data-seccion-mode="consultar">Consultar Secciones</button>
                            <button type="button" class="students-mode-btn" role="tab" aria-selected="false" data-seccion-mode="modificar">Modificar Secciones</button>
                        </div>

                        <p id="seccion-feedback" class="students-enrollment-feedback" hidden></p>
                        <p id="seccion-warning-box" class="seccion-warning-box" role="alert" hidden></p>

                        <div id="secciones-consult-view" class="students-view-panel" style="display:flex; flex-direction:column; gap:16px;">
                            <div class="students-filter-shell">
                                <div class="secciones-filter-bar">
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="filter-seccion-nivel">Nivel</label>
                                        <select id="filter-seccion-nivel" class="students-select">
                                            <option value="Primaria">Educación Básica (Primaria)</option>
                                            <option value="Liceo">Media General (Liceo)</option>
                                            <option value="">Todos los niveles</option>
                                        </select>
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="search-seccion">Buscar sección o docente</label>
                                        <input id="search-seccion" class="admin-input" type="search" placeholder="Ej. 1er Grado A, 2do Grado o docente...">
                                    </div>
                                    <span id="secciones-admin-count" class="students-admin-count" role="status" aria-live="polite"></span>
                                </div>
                            </div>

                            <div id="primaria-sections-grid" class="primaria-sections-grid"></div>
                        </div>

                        <div id="secciones-modify-view" class="students-view-panel" hidden style="display:flex; flex-direction:column; gap:18px;">
                            <div class="students-form-group">
                                <div class="students-block-header">
                                    <p class="students-section-subtitle">Crear o configurar sección</p>
                                    <button type="button" class="students-block-clear-btn" id="btn-cancel-seccion-edit">Limpiar</button>
                                </div>

                                <form id="seccion-create-form" class="secciones-create-grid">
                                    <div class="students-filter-field">
                                        <label class="admin-label">Nivel *</label>
                                        <select name="nivel" class="students-select">
                                            <option value="Primaria">Educación Básica (Primaria)</option>
                                            <option value="Liceo">Media General (Liceo)</option>
                                        </select>
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label">Grado o Año *</label>
                                        <select name="etapa" class="students-select" required></select>
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label">Sección *</label>
                                        <select name="letra" class="students-select" required></select>
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label">Cupo / Matrícula</label>
                                        <input type="number" name="cupo" class="admin-input" min="1" max="36" value="36" required>
                                    </div>
                                    <div class="students-filter-field">
                                        <button type="submit" id="btn-submit-seccion-form" class="btn-amarillo secciones-submit-btn">+ Guardar Sección</button>
                                    </div>
                                </form>

                                <div class="seccion-modify-actions-row">
                                    <button type="button" class="primaria-assign-students-btn" id="btn-modify-add-students">+ Añadir Estudiantes</button>
                                    <button type="button" class="docente-edit-btn" id="btn-modify-toggle-teacher">+ Añadir Docente</button>
                                </div>

                                <div id="modify-teacher-panel" class="primaria-teacher-picker-box" style="margin-top: 12px;" hidden>
                                    <label class="admin-label" for="modify-teacher-select">Seleccionar docente para esta sección</label>
                                    <div class="primaria-teacher-picker-row">
                                        <select id="modify-teacher-select" class="students-select"></select>
                                        <button type="button" class="btn-amarillo secciones-submit-btn" id="btn-modify-confirm-teacher">Confirmar Docente</button>
                                        <button type="button" class="docente-cancel-btn" id="btn-modify-cancel-teacher">Ocultar</button>
                                    </div>
                                </div>

                                <div class="seccion-available-students-box">
                                    <div class="seccion-available-header">
                                        <p class="students-section-subtitle">Estudiantes disponibles para la sección seleccionada</p>
                                        <span id="modify-available-students-count" class="students-admin-count">0 disponibles</span>
                                    </div>
                                    <div id="modify-available-students-list" class="seccion-students-chips-list"></div>
                                </div>
                            </div>
                        </div>
                    </div>

                    <!-- VENTANA SUPERPUESTA AL DESPLEGAR UNA CAJA DE SECCIÓN -->
                    <div class="period-modal-backdrop" id="seccion-detail-backdrop" hidden></div>
                    <div class="period-modal-dialog seccion-detail-modal" id="seccion-detail-modal" role="dialog" aria-modal="true" aria-labelledby="seccion-modal-title" hidden>
                        <div class="period-modal-header">
                            <div>
                                <span class="period-modal-badge" id="seccion-modal-badge">DETALLE DE SECCIÓN</span>
                                <h3 id="seccion-modal-title"></h3>
                            </div>
                            <button type="button" class="period-modal-close" id="btn-close-seccion-modal" aria-label="Cerrar ventana">✕</button>
                        </div>

                        <div class="period-modal-body">
                            <div id="seccion-modal-meta" class="primaria-detail-meta"></div>

                            <div class="seccion-modal-actions-bar">
                                <button type="button" class="primaria-assign-students-btn" id="btn-modal-add-students">+ Añadir Estudiantes</button>
                                <button type="button" class="docente-edit-btn" id="btn-modal-toggle-teacher">+ Añadir Docente</button>
                                <button type="button" class="docente-cancel-btn" id="btn-modal-back-cards">Volver a cajas</button>
                            </div>

                            <div id="seccion-modal-teacher-panel" class="primaria-teacher-picker-box" hidden>
                                <label class="admin-label" for="seccion-modal-teacher-select">Seleccionar docente para esta sección</label>
                                <div class="primaria-teacher-picker-row">
                                    <select id="seccion-modal-teacher-select" class="students-select"></select>
                                    <button type="button" class="btn-amarillo secciones-submit-btn" id="btn-modal-confirm-teacher">Confirmar Docente</button>
                                    <button type="button" class="docente-cancel-btn" id="btn-modal-cancel-teacher">Ocultar</button>
                                </div>
                            </div>

                            <p id="seccion-modal-alert" class="seccion-warning-box" role="alert" hidden></p>
                            <p id="seccion-modal-feedback" class="students-enrollment-feedback" hidden></p>

                            <div class="seccion-modal-students-box">
                                <p class="students-section-subtitle">Estudiantes asignados en esta sección</p>
                                <div id="seccion-modal-students-list" class="seccion-students-chips-list"></div>
                            </div>
                        </div>
                    </div>
                </section>
            `;
        }

        if (modulo === 'Docentes') {
            contenidoInterno = `
                <section class="docentes-admin-module">
                    <div class="widget docentes-unified-card">
                        <div class="students-mode-switch" role="tablist" aria-label="Acción del módulo Docentes">
                            <button type="button" class="students-mode-btn is-active" role="tab" aria-selected="true" data-docente-mode="consultar">Consultar Docentes</button>
                            <button type="button" class="students-mode-btn" role="tab" aria-selected="false" data-docente-mode="registrar">Registrar Docente</button>
                        </div>

                        <div id="docentes-consult-view" class="students-view-panel" style="display:flex; flex-direction:column; gap:14px;">
                            <div class="students-filter-shell">
                                <div class="docentes-filters-grid">
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="filter-docente-nivel">Nivel</label>
                                        <select id="filter-docente-nivel" class="students-select">
                                            <option value="">Todos los niveles</option>
                                            <option value="Primaria">Primaria</option>
                                            <option value="Liceo">Liceo</option>
                                        </select>
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="filter-docente-estado">Estado</label>
                                        <select id="filter-docente-estado" class="students-select">
                                            <option value="">Todos</option>
                                            <option value="activo">Activo</option>
                                            <option value="inactivo">Inactivo</option>
                                        </select>
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="search-docente">Buscar docente</label>
                                        <div class="students-search-box">
                                            <span class="students-search-icon" aria-hidden="true">🔍</span>
                                            <input id="search-docente" class="admin-input students-search-input" type="search" placeholder="Nombre, apellido o cédula...">
                                        </div>
                                    </div>
                                </div>

                                <div class="docentes-consult-footer">
                                    <span id="docentes-admin-count" class="students-admin-count" role="status" aria-live="polite">No hay docentes registrados</span>
                                    <button type="button" class="docente-cancel-btn students-clear-btn" id="btn-clear-docente-filters">Limpiar filtros</button>
                                </div>
                            </div>

                            <div class="students-table-card">
                                <table class="admin-table">
                                    <thead>
                                        <tr>
                                            <th>Cédula</th>
                                            <th>Apellidos y Nombres</th>
                                            <th>Nivel</th>
                                            <th>Cargo</th>
                                            <th>Teléfono</th>
                                            <th>Estado</th>
                                            <th>Acción</th>
                                        </tr>
                                    </thead>
                                    <tbody id="docentes-admin-tbody"></tbody>
                                </table>
                            </div>
                        </div>

                        <dialog class="teacher-profile-dialog" id="teacher-profile-dialog" aria-labelledby="teacher-profile-title">
                            <div class="teacher-profile-dialog-content">
                                <header class="teacher-profile-header">
                                    <div class="teacher-profile-avatar" id="teacher-profile-avatar" aria-hidden="true">D</div>
                                    <div class="teacher-profile-header-info">
                                        <div class="teacher-profile-heading">
                                            <h2 id="teacher-profile-title"></h2>
                                        </div>
                                        <div class="teacher-profile-identity">
                                            <div>
                                                <span>Cédula de Identidad</span>
                                                <strong id="teacher-profile-id"></strong>
                                            </div>
                                            <div>
                                                <span>Fecha de Nacimiento</span>
                                                <strong id="teacher-profile-birth"></strong>
                                            </div>
                                            <div>
                                                <span>Sexo</span>
                                                <strong id="teacher-profile-sex"></strong>
                                            </div>
                                        </div>
                                    </div>
                                    <button type="button" class="teacher-profile-close" id="teacher-profile-dialog-close" aria-label="Cerrar">×</button>
                                </header>
                                <div class="teacher-profile-info-grid">
                                    <section aria-labelledby="teacher-profile-contact-title">
                                        <h3 id="teacher-profile-contact-title">Información de Contacto</h3>
                                        <div class="teacher-profile-detail-card">
                                            <div>
                                                <span>Teléfono</span>
                                                <strong id="teacher-profile-phone"></strong>
                                            </div>
                                            <div>
                                                <span>Correo Electrónico</span>
                                                <strong id="teacher-profile-email"></strong>
                                            </div>
                                            <div>
                                                <span>Dirección</span>
                                                <strong id="teacher-profile-address"></strong>
                                            </div>
                                        </div>
                                    </section>
                                    <section aria-labelledby="teacher-profile-work-title">
                                        <h3 id="teacher-profile-work-title">Información Profesional</h3>
                                        <div class="teacher-profile-detail-card">
                                            <div>
                                                <span>Nivel</span>
                                                <strong id="teacher-profile-level-detail"></strong>
                                            </div>
                                            <div>
                                                <span>Cargo</span>
                                                <strong id="teacher-profile-role"></strong>
                                            </div>
                                            <div>
                                                <span>Grado Académico</span>
                                                <strong id="teacher-profile-academic-degree"></strong>
                                            </div>
                                            <div>
                                                <span>Área / Asignatura</span>
                                                <strong id="teacher-profile-subject"></strong>
                                            </div>
                                            <div>
                                                <span>Estado Laboral</span>
                                                <strong id="teacher-profile-status"></strong>
                                            </div>
                                            <div>
                                                <span>Usuario del Sistema</span>
                                                <strong id="teacher-profile-user"></strong>
                                            </div>
                                        </div>
                                    </section>
                                </div>
                            </div>
                        </dialog>

                        <div id="docentes-register-view" class="students-view-panel docentes-form-card" hidden>
                            <div class="students-enrollment-header">
                                <h3 id="docente-form-title">Registrar Nuevo Docente</h3>
                            </div>

                            <form id="docente-form" class="students-form-stack">
                                <div class="docentes-form-group docentes-form-group--personal">
                                    <div class="students-block-header">
                                        <p class="students-section-subtitle">1. Datos personales y de contacto</p>
                                        <button type="button" class="students-block-clear-btn" data-clear-block>Limpiar campos</button>
                                    </div>
                                    <div class="docentes-form-grid">
                                        <div class="students-filter-field">
                                            <label class="admin-label">Cédula (V- / E-) *</label>
                                            <div class="docentes-cedula-split">
                                                <select name="prefijo_cedula" class="students-select" aria-label="Prefijo de cédula">
                                                    <option value="V">V-</option>
                                                    <option value="E">E-</option>
                                                </select>
                                                <input type="text" name="cedula_digitos" class="admin-input" inputmode="numeric" maxlength="9" placeholder="Ej. 19450123" required>
                                            </div>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Nombres *</label>
                                            <input type="text" name="nombre" class="admin-input" placeholder="Ej. Angher" required>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Apellidos *</label>
                                            <input type="text" name="apellido" class="admin-input" placeholder="Ej. González" required>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Fecha de nacimiento</label>
                                            <input type="date" name="fecha_nacimiento" class="admin-input">
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Sexo</label>
                                            <select name="sexo" class="students-select">
                                                <option value="No especificado">Seleccionar...</option>
                                                <option value="Masculino">Masculino</option>
                                                <option value="Femenino">Femenino</option>
                                            </select>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Teléfono (máx. 11 dígitos)</label>
                                            <input type="tel" name="telefono" class="admin-input" maxlength="11" inputmode="numeric" placeholder="Ej. 04120000000">
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Dirección de habitación</label>
                                            <input type="text" name="direccion" class="admin-input" placeholder="Ej. Charallave, Miranda">
                                        </div>
                                    </div>
                                </div>

                                <div class="docentes-form-group docentes-form-group--academic">
                                    <div class="students-block-header">
                                        <p class="students-section-subtitle">2. Perfil académico, cargo y acceso</p>
                                        <button type="button" class="students-block-clear-btn" data-clear-block>Limpiar campos</button>
                                    </div>
                                    <div class="docentes-form-grid">
                                        <div class="students-filter-field">
                                            <label class="admin-label">Grado académico</label>
                                            <select name="grado_academico" class="students-select">
                                                <option value="T.S.U">T.S.U</option>
                                                <option value="Licenciado">Licenciado</option>
                                                <option value="Profesor">Profesor</option>
                                                <option value="Ingeniero">Ingeniero</option>
                                            </select>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Nivel</label>
                                            <select name="nivel" class="students-select">
                                                <option value="Liceo">Liceo</option>
                                                <option value="Primaria">Primaria</option>
                                                <option value="Ambos">Ambos</option>
                                            </select>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Cargo (automático según nivel)</label>
                                            <input type="text" name="cargo" class="admin-input" value="Docente - Liceo" readonly disabled>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Estado laboral</label>
                                            <select name="estado_laboral" class="students-select">
                                                <option value="ACTIVO">ACTIVO</option>
                                                <option value="INACTIVO">INACTIVO</option>
                                            </select>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Correo electrónico</label>
                                            <input type="email" name="correo" class="admin-input" placeholder="Ej. docente@mandelia.edu.ve">
                                        </div>
                                    </div>
                                </div>

                                <div class="students-form-actions">
                                    <button type="button" class="docente-cancel-btn" id="btn-cancel-docente-edit">Cancelar</button>
                                    <div class="students-enrollment-submit">
                                        <button type="submit" id="btn-submit-docente-form" class="btn-amarillo">Guardar docente y crear usuario</button>
                                    </div>
                                </div>
                            </form>

                            <p id="docente-form-feedback" class="students-enrollment-feedback" hidden></p>
                        </div>
                    </div>
                </section>
            `;
        }

        if (modulo === 'Estudiantes') {
            contenidoInterno = `
                <section class="students-admin-module">
                    <div class="widget students-admin-toolbar-card">
                        <div class="students-mode-switch" role="tablist" aria-label="Acción del módulo Estudiantes">
                            <button type="button" class="students-mode-btn is-active" role="tab" aria-selected="true" data-student-mode="consultar">Consultar Estudiantes</button>
                            <button type="button" class="students-mode-btn" role="tab" aria-selected="false" data-student-mode="inscribir">Inscribir Estudiante</button>
                        </div>

                        <div id="students-consult-view" class="students-view-panel">
                            <div class="students-filter-shell">
                                <div class="students-filters-grid">
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="search-student-query">Buscar estudiante</label>
                                        <div class="students-search-box">
                                            <span class="students-search-icon" aria-hidden="true">🔍</span>
                                            <input id="search-student-query" class="admin-input students-search-input" type="search" placeholder="Nombre, apellido o cédula...">
                                        </div>
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="filter-student-grado">Grado / Año</label>
                                        <select id="filter-student-grado" class="students-select"></select>
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="filter-student-grupo">Grupo / Sección</label>
                                        <select id="filter-student-grupo" class="students-select"></select>
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="filter-student-edad">Edad</label>
                                        <input id="filter-student-edad" class="admin-input" type="number" min="4" max="25" placeholder="Ej. 14">
                                    </div>
                                    <div class="students-filter-field">
                                        <label class="admin-label" for="filter-student-estado">Estado</label>
                                        <select id="filter-student-estado" class="students-select">
                                            <option value="">Todos</option>
                                            <option value="activo">Activo</option>
                                            <option value="inactivo">Inactivo</option>
                                        </select>
                                    </div>
                                    <div class="students-filter-field students-filter-field--action">
                                        <button type="button" class="docente-cancel-btn students-clear-btn" id="btn-clear-student-filters">Limpiar filtros</button>
                                    </div>
                                </div>

                                <div class="students-admin-actions-bar">
                                    <span id="students-admin-count" class="students-admin-count" role="status" aria-live="polite">No hay estudiantes disponibles o registrados</span>
                                </div>
                            </div>

                            <div class="students-table-card">
                                <table class="admin-table students-admin-table">
                                    <thead>
                                        <tr>
                                            <th>Cédula</th>
                                            <th>Nombres y Apellidos</th>
                                            <th>Edad</th>
                                            <th>Sexo</th>
                                            <th>Grado / Año</th>
                                            <th>Grupo</th>
                                            <th>Teléfono</th>
                                            <th>Estado</th>
                                            <th>Acción</th>
                                        </tr>
                                    </thead>
                                    <tbody id="students-admin-tbody"></tbody>
                                </table>
                            </div>
                        </div>

                        <div id="students-enroll-view" class="students-view-panel students-enrollment-card" hidden>
                            <div class="students-enrollment-header">
                                <h3 id="student-enrollment-title">Registrar Nuevo Estudiante</h3>
                            </div>

                            <form id="student-enrollment-form" class="students-form-stack">
                                <div class="students-form-group students-form-group--student">
                                    <div class="students-block-header">
                                        <p class="students-section-subtitle">1. Datos del estudiante</p>
                                        <button type="button" class="students-block-clear-btn" data-clear-block>Limpiar campos</button>
                                    </div>
                                    <div class="students-enrollment-grid">
                                        <div class="students-filter-field">
                                            <label class="admin-label">Cédula (V- / E-) *</label>
                                            <div class="docentes-cedula-split">
                                                <select name="prefijo_cedula_estudiante" class="students-select" aria-label="Prefijo de cédula del estudiante">
                                                    <option value="V">V-</option>
                                                    <option value="E">E-</option>
                                                </select>
                                                <input type="text" name="cedula_digitos_estudiante" class="admin-input" inputmode="numeric" maxlength="9" placeholder="Ej. 31886704" required>
                                            </div>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Nombres *</label>
                                            <input type="text" name="nombre" class="admin-input" placeholder="Ej. Angher" required>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Apellidos *</label>
                                            <input type="text" name="apellido" class="admin-input" placeholder="Ej. González" required>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Fecha de nacimiento *</label>
                                            <input type="date" name="fecha_nacimiento" class="admin-input" required>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Sexo</label>
                                            <select name="sexo" class="students-select">
                                                <option value="Masculino">Masculino</option>
                                                <option value="Femenino">Femenino</option>
                                            </select>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Teléfono del estudiante</label>
                                            <input type="tel" name="telefono_estudiante" class="admin-input" maxlength="11" inputmode="numeric" placeholder="Ej. 04120000000">
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Dirección de habitación</label>
                                            <input type="text" name="direccion" class="admin-input" placeholder="Ej. Charallave, Miranda">
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Estado del estudiante</label>
                                            <select name="estado_estudiante" class="students-select" aria-label="Estado del estudiante">
                                                <option value="ACTIVO">ACTIVO</option>
                                                <option value="INACTIVO">INACTIVO</option>
                                            </select>
                                        </div>
                                        <div id="student-reentry-box" class="student-reentry-box" hidden></div>
                                    </div>
                                </div>

                                <div class="students-form-group students-form-group--biopsychosocial">
                                    <div class="students-block-header">
                                        <p class="students-section-subtitle">2. Datos biopsicosociales</p>
                                        <button type="button" class="students-block-clear-btn" data-clear-block>Limpiar campos</button>
                                    </div>
                                    <div class="students-enrollment-grid">
                                        <div class="students-filter-field">
                                            <label class="admin-label">Condición médica / alergias</label>
                                            <input type="text" name="condicion_salud" class="admin-input" placeholder="Ej. Ninguna o Asma leve">
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Apoyo pedagógico / necesidad</label>
                                            <input type="text" name="apoyo_pedagogico" class="admin-input" placeholder="Ej. Ninguno o Acompañamiento">
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Asignatura pendiente</label>
                                            <input type="text" name="asignatura_pendiente" class="admin-input" placeholder="Ej. Ninguna o Física">
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Observación biopsicosocial</label>
                                            <input type="text" name="observacion_biopsicosocial" class="admin-input" placeholder="Ej. Entorno familiar y adaptación">
                                        </div>
                                    </div>
                                </div>

                                <div class="students-form-group students-form-group--representative">
                                    <div class="students-block-header">
                                        <p class="students-section-subtitle">3. Datos del representante</p>
                                        <button type="button" class="students-block-clear-btn" data-clear-block>Limpiar campos</button>
                                    </div>
                                    <div class="students-enrollment-grid">
                                        <div class="students-filter-field">
                                            <label class="admin-label">Cédula del representante (V- / E-)</label>
                                            <div class="docentes-cedula-split">
                                                <select name="prefijo_cedula_representante" class="students-select" aria-label="Prefijo de cédula del representante">
                                                    <option value="V">V-</option>
                                                    <option value="E">E-</option>
                                                </select>
                                                <input type="text" name="cedula_digitos_representante" class="admin-input" inputmode="numeric" maxlength="9" placeholder="Ej. 15489210">
                                            </div>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Nombre y apellido del representante</label>
                                            <input type="text" name="nombre_representante" class="admin-input" placeholder="Ej. María González">
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Parentesco</label>
                                            <select name="parentesco_representante" class="students-select">
                                                <option value="Madre / Padre">Madre / Padre</option>
                                                <option value="Representante legal">Representante legal</option>
                                                <option value="Abuelo(a) / Familiar">Abuelo(a) / Familiar</option>
                                            </select>
                                        </div>
                                        <div class="students-filter-field">
                                            <label class="admin-label">Teléfono del representante</label>
                                            <input type="tel" name="telefono_representante" class="admin-input" maxlength="11" inputmode="numeric" placeholder="Ej. 04140000000">
                                        </div>
                                    </div>
                                </div>

                                <div class="students-form-actions">
                                    <button type="button" class="docente-cancel-btn" id="btn-cancel-student-form">Cancelar</button>
                                    <div class="students-enrollment-submit">
                                        <button type="submit" id="btn-submit-student-form" class="btn-amarillo">Guardar estudiante</button>
                                    </div>
                                </div>
                            </form>

                            <p id="student-enrollment-feedback" class="students-enrollment-feedback" hidden></p>
                        </div>
                    </div>
                </section>
            `;
        }

        const configuracionEncabezadoAdmin = {
            Estudiantes: {
                subtitulo: 'Registro, inscripción y consulta estudiantil',
                descripcion: 'Consulta estudiantes desde la base de datos por nombre, cédula, grado/año, grupo o edad, y registra o edita inscripciones.',
                icono: '../img/img_estudiante.png',
                marcaClase: 'home-module-mark'
            },
            Docentes: {
                subtitulo: 'Nómina, cargos y estado del personal docente',
                descripcion: 'Consulta docentes desde la base de datos, registra o edita sus datos (V- / E-) y crea su usuario con la cédula sin prefijo y clave igual a la cédula.',
                icono: '../img/img_profesor.png',
                marcaClase: 'grade-module-mark'
            },
            Secciones: {
                subtitulo: 'Organización de grados, años y grupos',
                descripcion: 'Configura secciones de Primaria y Liceo, asigna estudiantes hasta completar cupos y vincula docentes.',
                icono: '../img/img_secciones.png',
                marcaClase: 'home-module-mark'
            },
            Materias: {
                subtitulo: 'Asignación por docente, curso y bloque horario',
                descripcion: 'Las materias de la malla son fijas; aquí defines qué docente imparte cada asignatura y en qué horario lo ve.',
                icono: '../img/img_materias.png',
                marcaClase: 'schedule-module-mark'
            },
            Notas: {
                subtitulo: 'Supervisión y carga de calificaciones',
                descripcion: 'Filtra por sección o busca estudiantes para revisar y registrar calificaciones por momento.',
                icono: '../img/img_notas.png',
                marcaClase: 'grade-module-mark'
            }
        }[modulo];

        const encabezadoModulo = configuracionEncabezadoAdmin
            ? `
                <div class="welcome-banner course-module-banner">
                    <div>
                        <span class="course-eyebrow">PERÍODO ACADÉMICO ${estadoPeriodoActual.anio_escolar || '2026 - 2027'}</span>
                        <h1>Módulo: ${modulo}</h1>
                        <h2>${configuracionEncabezadoAdmin.subtitulo}</h2>
                        <p class="course-module-description">${configuracionEncabezadoAdmin.descripcion}</p>
                    </div>
                    <span class="course-catalog-mark ${configuracionEncabezadoAdmin.marcaClase || ''}" aria-hidden="true">
                        <img src="${configuracionEncabezadoAdmin.icono}" alt="">
                    </span>
                </div>
            `
            : `
                <div class="welcome-banner course-module-banner">
                    <div>
                        <span class="course-eyebrow">PERÍODO ACADÉMICO ${estadoPeriodoActual.anio_escolar || '2026 - 2027'}</span>
                        <h1>Módulo: ${modulo}</h1>
                        <h2>Administración • C.E.E. Nelson Mandela</h2>
                        <p class="course-module-description">Espacio de gestión administrativa del plantel.</p>
                    </div>
                    <span class="course-catalog-mark home-module-mark" aria-hidden="true">
                        <img src="../img/img_inicio.png" alt="">
                    </span>
                </div>
            `;

        contenedor.innerHTML = `
            ${encabezadoModulo}
            ${contenidoInterno}
        `;

        if (modulo === 'Materias') {
            inicializarModuloMaterias(contenedor);
        }

        if (modulo === 'Secciones') {
            inicializarModuloSecciones(contenedor);
        }

        if (modulo === 'Docentes') {
            inicializarModuloDocentes(contenedor);
        }

        if (modulo === 'Estudiantes') {
            inicializarModuloEstudiantes(contenedor, subvista);
        }

        if (modulo === 'Notas') {
            const tabla = contenedor.querySelector('.admin-table');
            const cuerpoTabla = tabla.querySelector('tbody');
            const panelTabla = contenedor.querySelector('#grades-table-panel');
            const btnSecciones = contenedor.querySelector('#grade-section-toggle');
            const menuSecciones = contenedor.querySelector('#grade-section-menu');
            const opcionesSeccion = contenedor.querySelector('#grade-section-options');
            const filtroEstudiante = contenedor.querySelector('#grade-student-search');

            renderizarOpcionesSeccion();

            function normalizar(texto) {
                return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
            }

            function filtrarFilas() {
                const filas = Array.from(cuerpoTabla.querySelectorAll('tr')).filter(f => !f.classList.contains('no-results'));
                const consulta = normalizar(filtroEstudiante.value);
                const seleccionada = opcionesSeccion.querySelector('.section-option-input:checked');
                const seccionVal = seleccionada ? normalizar(seleccionada.value) : '';
                let visibles = 0;

                panelTabla.hidden = !seccionVal;

                filas.forEach(fila => {
                    const textoFila = normalizar(fila.textContent);
                    const seccionFila = normalizar(fila.dataset.section || '');
                    const mostrar = textoFila.includes(consulta) && seccionFila === seccionVal;
                    fila.hidden = !mostrar;
                    if (mostrar) visibles++;
                });

                let msgVacio = cuerpoTabla.querySelector('.no-results');
                if (seccionVal && visibles === 0) {
                    if (!msgVacio) {
                        msgVacio = document.createElement('tr');
                        msgVacio.className = 'no-results';
                        msgVacio.innerHTML = '<td colspan="6" style="text-align:center; padding: 15px; color: #777;">No hay estudiantes cargados en esta sección aún.</td>';
                        cuerpoTabla.appendChild(msgVacio);
                    }
                } else if (msgVacio) {
                    msgVacio.remove();
                }
            }

            aplicarFiltroTablaCalificaciones = filtrarFilas;

            btnSecciones.addEventListener('click', () => {
                const abierto = btnSecciones.getAttribute('aria-expanded') === 'true';
                menuSecciones.hidden = abierto;
                btnSecciones.setAttribute('aria-expanded', String(!abierto));
            });

            opcionesSeccion.addEventListener('change', (e) => {
                if (!e.target.matches('.section-option-input')) return;
                contenedor.querySelector('#grade-section-selected-label').textContent = e.target.value;
                menuSecciones.hidden = true;
                btnSecciones.setAttribute('aria-expanded', 'false');
                filtrarFilas();
            });

            filtroEstudiante.addEventListener('input', filtrarFilas);

            tabla.addEventListener('input', (e) => {
                if (!e.target.matches('.grade-lapso-input')) return;
                const fila = e.target.closest('tr');
                const inputs = Array.from(fila.querySelectorAll('.grade-lapso-input'));
                const notas = inputs.map(i => i.value.trim() === '' ? null : Number(i.value));
                const celdaDef = fila.querySelector('.grade-final strong');

                if (notas.some(n => n === null || isNaN(n))) {
                    celdaDef.textContent = '—';
                    return;
                }
                const promedio = notas.reduce((acc, val) => acc + val, 0) / 3;
                celdaDef.textContent = promedio.toFixed(2);
            });
        }
    });
}

// ================= 5. CAJÓN DESPLEGABLE DE MANDEL.IA =================
function toggleChatIA() {
    const drawer = document.getElementById('ai-chat-drawer');
    const backdrop = document.getElementById('chat-backdrop');
    const isOpen = drawer.classList.contains('open');

    if (isOpen) {
        drawer.classList.remove('open');
        backdrop.classList.remove('open');
    } else {
        drawer.classList.add('open');
        backdrop.classList.add('open');
        setTimeout(() => document.getElementById('chat-input').focus(), 200);
    }
}

function agregarBurbuja(htmlTexto, remitente) {
    const contenedor = document.getElementById('chat-messages');
    const div = document.createElement('div');
    div.className = `msg-bubble ${remitente === 'user' ? 'msg-user' : 'msg-ai'}`;

    if (remitente === 'ai') {
        div.innerHTML = `<strong>MandellA</strong>${htmlTexto}`;
    } else {
        div.textContent = htmlTexto;
    }

    contenedor.appendChild(div);
    contenedor.scrollTop = contenedor.scrollHeight;
}

function enviarConsultaIA(texto) {
    if (!texto.trim()) return;

    agregarBurbuja(texto, 'user');
    document.getElementById('chat-input').value = '';

    setTimeout(() => {
        agregarBurbuja(`Consultando base de datos local sobre: "<em>${texto}</em>"...`, 'ai');
    }, 400);
}

// ================= 6. EVENTOS GLOBALES =================
document.getElementById('actions-nav').addEventListener('click', (event) => {
    const boton = event.target.closest('.nav-btn');
    if (!boton || boton.id === 'btn-nav-switch-panel') return;

    if (boton.dataset.action === 'home') {
        mostrarInicio(boton);
    } else if (boton.dataset.module) {
        seleccionarModulo(boton.dataset.module, boton);
    }
});

document.getElementById('main-content').addEventListener('click', (event) => {
    const botonAsignarPeriodo = event.target.closest('[data-open-period-modal]');
    if (botonAsignarPeriodo) {
        event.preventDefault();
        abrirModalPeriodoAcademico(estadoPeriodoActual);
        return;
    }

    const botonRapido = event.target.closest('[data-module]');
    if (!botonRapido) return;

    const nombreModulo = botonRapido.dataset.module;
    const subvista = botonRapido.dataset.subview || '';
    const botonLateral = document.querySelector(`.nav-btn[data-module="${nombreModulo}"]`);
    seleccionarModulo(nombreModulo, botonLateral, subvista);
});

document.querySelectorAll('[data-chat-toggle]').forEach(el => {
    el.addEventListener('click', toggleChatIA);
});

document.getElementById('chat-form').addEventListener('submit', (e) => {
    e.preventDefault();
    enviarConsultaIA(document.getElementById('chat-input').value);
});

document.querySelectorAll('.suggestion-chip').forEach(chip => {
    chip.addEventListener('click', () => enviarConsultaIA(chip.dataset.suggestion));
});

document.addEventListener('click', (event) => {
    const selectorSecciones = document.getElementById('grade-section-select');
    if (selectorSecciones && !selectorSecciones.contains(event.target)) {
        const btn = document.getElementById('grade-section-toggle');
        const menu = document.getElementById('grade-section-menu');
        if (menu) menu.hidden = true;
        if (btn) btn.setAttribute('aria-expanded', 'false');
    }

    const selectorCedula = document.getElementById('student-id-type-picker');
    if (selectorCedula && !selectorCedula.contains(event.target)) {
        const btn = document.getElementById('student-id-type');
        const menu = document.getElementById('student-id-type-menu');
        if (menu) menu.hidden = true;
        if (btn) btn.setAttribute('aria-expanded', 'false');
    }
});

document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
        const modalSeccion = document.getElementById('seccion-detail-modal');
        if (modalSeccion && !modalSeccion.hidden) {
            const btnClose = document.getElementById('btn-close-seccion-modal');
            if (btnClose) btnClose.click();
            return;
        }
        const modalPeriodo = document.getElementById('academic-period-modal');
        if (modalPeriodo && !modalPeriodo.hidden) {
            cerrarModalPeriodoAcademico(true);
            return;
        }
        const drawer = document.getElementById('ai-chat-drawer');
        if (drawer && drawer.classList.contains('open')) {
            toggleChatIA();
        }
        const menuSec = document.getElementById('grade-section-menu');
        const btnSec = document.getElementById('grade-section-toggle');
        if (menuSec && !menuSec.hidden) {
            menuSec.hidden = true;
            btnSec.setAttribute('aria-expanded', 'false');
        }
        const menuCed = document.getElementById('student-id-type-menu');
        const btnCed = document.getElementById('student-id-type');
        if (menuCed && !menuCed.hidden) {
            menuCed.hidden = true;
            btnCed.setAttribute('aria-expanded', 'false');
        }
    }
});

window.addEventListener('DOMContentLoaded', () => {
    inicializarEventosModalPeriodo();
    sincronizarSesionAdminDesdeBD();
});