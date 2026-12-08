(function () {
    const TIEMPO_INACTIVIDAD_MS = 5 * 60 * 1000;
    const TIEMPO_GRACIA_MS = 30 * 1000;

    let temporizadorInactividad = null;
    let temporizadorCierre = null;
    let intervaloCuentaRegresiva = null;
    let ultimaActividad = Date.now();
    let vencimientoAviso = 0;
    let redireccionando = false;

    const dialogo = document.createElement('dialog');
    dialogo.className = 'idle-session-dialog';
    dialogo.setAttribute('aria-labelledby', 'idle-session-title');
    dialogo.setAttribute('aria-describedby', 'idle-session-message');
    dialogo.innerHTML = `
        <div class="idle-session-content">
            <span class="idle-session-icon" aria-hidden="true">!</span>
            <h2 id="idle-session-title">¿Sigues ahí?</h2>
            <p id="idle-session-message">
                No se ha detectado actividad durante 5 minutos. Tu sesión se cerrará en
                <strong id="idle-session-countdown">30</strong> segundos.
            </p>
            <div class="idle-session-actions">
                <button type="button" class="idle-session-stay" id="idle-session-stay">
                    Sí, sigo aquí
                </button>
                <button type="button" class="idle-session-logout" id="idle-session-logout">
                    Cerrar sesión
                </button>
            </div>
        </div>
    `;
    document.body.appendChild(dialogo);

    const contador = dialogo.querySelector('#idle-session-countdown');
    const detenerCuentaRegresiva = () => {
        window.clearTimeout(temporizadorCierre);
        window.clearInterval(intervaloCuentaRegresiva);
        temporizadorCierre = null;
        intervaloCuentaRegresiva = null;
    };

    const cerrarSesion = () => {
        if (redireccionando) return;
        redireccionando = true;
        detenerCuentaRegresiva();
        window.clearTimeout(temporizadorInactividad);
        window.location.replace('../login/logout.html');
    };

    const actualizarCuentaRegresiva = () => {
        const segundosRestantes = Math.max(0, Math.ceil((vencimientoAviso - Date.now()) / 1000));
        contador.textContent = String(segundosRestantes);
        if (segundosRestantes === 0) cerrarSesion();
    };

    const mostrarAviso = () => {
        if (redireccionando || dialogo.open) return;
        vencimientoAviso = Date.now() + TIEMPO_GRACIA_MS;
        actualizarCuentaRegresiva();
        dialogo.showModal();
        intervaloCuentaRegresiva = window.setInterval(actualizarCuentaRegresiva, 1000);
        temporizadorCierre = window.setTimeout(cerrarSesion, TIEMPO_GRACIA_MS);
    };

    const reiniciarTemporizador = () => {
        if (redireccionando) return;
        ultimaActividad = Date.now();
        detenerCuentaRegresiva();
        if (dialogo.open) dialogo.close();
        window.clearTimeout(temporizadorInactividad);
        temporizadorInactividad = window.setTimeout(mostrarAviso, TIEMPO_INACTIVIDAD_MS);
    };

    const reconciliarActividad = () => {
        if (redireccionando || document.hidden) return;
        const tiempoTranscurrido = Date.now() - ultimaActividad;
        if (dialogo.open) {
            if (Date.now() >= vencimientoAviso) cerrarSesion();
        } else if (tiempoTranscurrido >= TIEMPO_INACTIVIDAD_MS) {
            mostrarAviso();
        } else {
            window.clearTimeout(temporizadorInactividad);
            temporizadorInactividad = window.setTimeout(
                mostrarAviso,
                TIEMPO_INACTIVIDAD_MS - tiempoTranscurrido
            );
        }
    };

    [
        'mousemove',
        'mousedown',
        'pointerdown',
        'keydown',
        'scroll',
        'wheel',
        'touchstart',
        'input',
        'click'
    ].forEach(evento => {
        document.addEventListener(evento, reiniciarTemporizador, { passive: true });
    });

    document.addEventListener('visibilitychange', reconciliarActividad);
    window.addEventListener('pageshow', reconciliarActividad);

    dialogo.querySelector('#idle-session-stay').addEventListener('click', reiniciarTemporizador);
    dialogo.querySelector('#idle-session-logout').addEventListener('click', cerrarSesion);

    reiniciarTemporizador();
})();
