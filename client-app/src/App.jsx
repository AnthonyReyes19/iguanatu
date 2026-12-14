import { useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import './App.css'
import { MiConsumo, MiCumple } from './ConsumoYBeneficios'

const API_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const API = axios.create({ baseURL: API_URL, timeout: 12000 })
const CLAVE_AYUDA = 'De 8 a 64 caracteres; puedes usar letras, números y símbolos. Evita tu cédula y claves comunes como 12345678.'
const CLAVE_MAX = 64
const DINERO = new Intl.NumberFormat('es-EC', { style: 'currency', currency: 'USD' })

function fechaLegible(fecha) {
  if (!fecha) return 'Fecha no disponible'
  // El backend usa fechas datetime sin zona horaria: mostrar su valor almacenado.
  const texto = String(fecha).replace('T', ' ')
  const [dia, hora] = texto.split(' ')
  const partes = dia?.split('-')
  if (!partes || partes.length !== 3) return texto
  return `${partes[2]}/${partes[1]}/${partes[0]}${hora ? ` · ${hora.slice(0, 5)}` : ''}`
}

function obtenerMensaje(error, mensajePredeterminado) {
  const codigo = error?.response?.status
  if (codigo === 401) return 'Tu sesión ha expirado. Inicia sesión nuevamente.'
  if (codigo === 403) return 'Esta cuenta no tiene acceso a la app de clientes.'
  if (error?.code === 'ERR_NETWORK') return 'No se pudo conectar con FastAPI. Comprueba que el backend esté encendido.'
  return mensajePredeterminado
}


function mensajeValidacion(error, mensajePredeterminado) {
  const detalle = error?.response?.data?.detail

  // Cuando FastAPI devuelve un mensaje normal
  if (typeof detalle === 'string') {
    return detalle
  }

  // Cuando Pydantic devuelve varios errores de validación (422)
  if (Array.isArray(detalle)) {
    const mensajes = detalle
      .map(item => {
        if (typeof item?.msg === 'string') {
          return item.msg.replace(/^Value error,\s*/i, '')
        }
        return ''
      })
      .filter(Boolean)

    if (mensajes.length > 0) {
      return mensajes.join(' | ')
    }
  }

  return mensajePredeterminado
}

function EstadoVacio({ texto }) {
  return <div className="vacio"><span aria-hidden="true">🦎</span><p>{texto}</p></div>
}


function obtenerTokenDesdeUrl(prefijo) {
  const fragmento = window.location.hash

  if (!fragmento.startsWith(prefijo)) {
    return ''
  }

  try {
    return decodeURIComponent(
      fragmento.slice(prefijo.length)
    )
  } catch {
    return ''
  }
}


function App() {
  const [cedula, setCedula] = useState('')
  const [password, setPassword] = useState('')
  const [tokenActivacion, setTokenActivacion] = useState(() => obtenerTokenDesdeUrl('#activar='))
  const [claveActivacion, setClaveActivacion] = useState('')
  const [claveActivacionConfirmada, setClaveActivacionConfirmada] = useState('')
  const [nombreUsuarioActivacion, setNombreUsuarioActivacion] = useState('')
  const [mensajeActivacion, setMensajeActivacion] = useState('')
  const [tokenCorreo, setTokenCorreo] = useState(() => obtenerTokenDesdeUrl('#verificar-correo='))
  const [tokenRecuperacion, setTokenRecuperacion] = useState(() => obtenerTokenDesdeUrl('#recuperar='))
  const [cedulaRecuperacion, setCedulaRecuperacion] = useState('')
  const [vistaRecuperacion, setVistaRecuperacion] = useState(false)
  const [claveRecuperacion, setClaveRecuperacion] = useState('')
  const [claveRecuperacionConfirmada, setClaveRecuperacionConfirmada] = useState('')
  const [mensajeRecuperacion, setMensajeRecuperacion] = useState('')
  const [token, setToken] = useState(null) // Solo memoria; se pierde al recargar o cerrar.
  const [perfil, setPerfil] = useState(null)
  const [compras, setCompras] = useState({ registros: [], pagina: 1, total_paginas: 1, total: 0 })
  const [movimientos, setMovimientos] = useState({ registros: [], pagina: 1, total_paginas: 1, total: 0 })
  const [promociones, setPromociones] = useState([])
  const [cupones, setCupones] = useState([])
  const [seccion, setSeccion] = useState('inicio')
  const [actualizacionFidelizacion, setActualizacionFidelizacion] = useState(0)
  const [cargando, setCargando] = useState(false)
  const [ingresando, setIngresando] = useState(false)
  const [error, setError] = useState('')
  const [actualizado, setActualizado] = useState('')
  const [claveActual, setClaveActual] = useState('')
  const [claveNueva, setClaveNueva] = useState('')
  const [claveConfirmacion, setClaveConfirmacion] = useState('')
  const [mensajeClave, setMensajeClave] = useState('')
  const [correoNuevo, setCorreoNuevo] = useState('')
  const [claveCorreo, setClaveCorreo] = useState('')
  const [mensajeCorreo, setMensajeCorreo] = useState('')
  const [guardandoCorreo, setGuardandoCorreo] = useState(false)
  const [cambiandoClave, setCambiandoClave] = useState(false)

  const cerrarSesion = useCallback(() => {
    setToken(null)
    setPerfil(null)
    setCedula('')
    setPassword('')
    setCompras({ registros: [], pagina: 1, total_paginas: 1, total: 0 })
    setMovimientos({ registros: [], pagina: 1, total_paginas: 1, total: 0 })
    setPromociones([])
    setCupones([])
    setSeccion('inicio')
    setClaveActual(''); setClaveNueva(''); setClaveConfirmacion(''); setClaveCorreo(''); setCorreoNuevo('')
  }, [])

  const pedirDatos = useCallback(async (accessToken, paginaCompras = 1, paginaMovimientos = 1) => {
    const config = { headers: { Authorization: `Bearer ${accessToken}` } }
    const [perfilRespuesta, comprasRespuesta, movimientosRespuesta, promocionesRespuesta, cuponesRespuesta] = await Promise.all([
      API.get('/clientes/me', config),
      API.get('/clientes/me/compras', { ...config, params: { pagina: paginaCompras, limite: 8 } }),
      API.get('/clientes/me/movimientos', { ...config, params: { pagina: paginaMovimientos, limite: 8 } }),
      API.get('/clientes/me/promociones', config),
      API.get('/clientes/me/cupones', config),
    ])
    return {
      perfil: perfilRespuesta.data,
      compras: comprasRespuesta.data,
      movimientos: movimientosRespuesta.data,
      promociones: promocionesRespuesta.data,
      cupones: cuponesRespuesta.data,
    }
  }, [])

  const aplicarDatos = (data) => {
    setPerfil(data.perfil)
    setCompras(data.compras)
    setMovimientos(data.movimientos)
    setPromociones(data.promociones)
    setCupones(data.cupones)
    setActualizado(new Date().toLocaleTimeString('es-EC', { hour: '2-digit', minute: '2-digit' }))
  }

  const iniciarSesion = async (e) => {
    e.preventDefault()
    setIngresando(true)
    setError('')
    try {
      const respuesta = await API.post('/auth/login', { username: cedula.trim(), password })
      const accessToken = respuesta.data.access_token
      // Validamos perfil y consultamos TODO antes de abrir la sesión visual.
      const datos = await pedirDatos(accessToken)
      aplicarDatos(datos)
      setToken(accessToken)
      setPassword('')
    } catch (err) {
      setError(err?.response?.status === 401
        ? 'Cédula/correo o contraseña incorrecta, o sesión expirada.'
        : obtenerMensaje(err, 'No fue posible iniciar sesión. Comprueba que tu cuenta de cliente esté habilitada.'))
    } finally {
      setIngresando(false)
    }
  }

  const actualizar = async (paginaCompras = compras.pagina, paginaMovimientos = movimientos.pagina) => {
    if (!token) return
    setCargando(true)
    setError('')
    try {
      aplicarDatos(await pedirDatos(token, paginaCompras, paginaMovimientos))
    } catch (err) {
      if (err?.response?.status === 401 || err?.response?.status === 403) cerrarSesion()
      setError(obtenerMensaje(err, 'No se pudieron actualizar tus datos.'))
    } finally {
      setCargando(false)
    }
  }

  const cambiarClave = async (e) => {
    e.preventDefault()
    setMensajeClave('')
    if (claveNueva !== claveConfirmacion) return setMensajeClave('Las claves nuevas no coinciden.')
    setCambiandoClave(true)
    try {
      await API.put('/auth/cambiar-password', { password_actual: claveActual, password_nueva: claveNueva },
        { headers: { Authorization: `Bearer ${token}` } })
      cerrarSesion()
      setError('Contraseña modificada. Inicia sesión con la nueva contraseña.')
    } catch (err) {
      setMensajeClave(mensajeValidacion(err, 'No se pudo cambiar la contraseña.'))
    } finally { setCambiandoClave(false) }
  }

  const solicitarCambioCorreo = async (e) => {
    e.preventDefault()
    setMensajeCorreo('')
    setGuardandoCorreo(true)
    try {
      const r = await API.put('/clientes/me/correo',
        { correo: correoNuevo.trim(), password_actual: claveCorreo },
        { headers: { Authorization: `Bearer ${token}` } })
      setClaveCorreo(''); setCorreoNuevo('')
      setMensajeCorreo(`${r.data.mensaje}. Revisa la dirección nueva para confirmar; la anterior sigue activa hasta entonces.`)
    } catch (err) {
      setMensajeCorreo(mensajeValidacion(err, 'No se pudo solicitar el cambio de correo.'))
    } finally { setGuardandoCorreo(false) }
  }

  // El token no se guarda en localStorage y no se recupera tras recargar.
  // Se pide actualizar manualmente para ver el saldo posterior a un canje en POS.
  useEffect(() => {
  document.title = 'IguanaTu · Mi cuenta'

  const fragmento = window.location.hash

  const esEnlaceEspecial =
    fragmento.startsWith('#activar=') ||
    fragmento.startsWith('#verificar-correo=') ||
    fragmento.startsWith('#recuperar=')

  if (esEnlaceEspecial) {
    window.history.replaceState(
      null,
      '',
      window.location.pathname + window.location.search
    )
  }
}, [])

const confirmarActivacion = async (e) => {
  e.preventDefault()
  setMensajeActivacion('')

  const nombreUsuario = nombreUsuarioActivacion.trim()

  if (!/^[a-zA-Z0-9_.-]{3,30}$/.test(nombreUsuario)) {
    setMensajeActivacion('El nombre de usuario debe tener entre 3 y 30 caracteres y solo puede contener letras, números, puntos, guiones o guiones bajos.')
    return
  }

  if (claveActivacion !== claveActivacionConfirmada) {
    setMensajeActivacion('Las contraseñas no coinciden.')
    return
  }

  try {
    await API.post('/auth/activar', {
      token: tokenActivacion,
      password: claveActivacion,
      nombre_usuario: nombreUsuario
    })

    setTokenActivacion('')
    setNombreUsuarioActivacion('')
    setClaveActivacion('')
    setClaveActivacionConfirmada('')
    setError('Cuenta activada. Ya puedes ingresar con tu cédula, correo o nombre de usuario.')
  } catch (err) {
    setMensajeActivacion(mensajeValidacion(err, 'No se pudo activar la cuenta. Solicita un nuevo enlace.'))
  }
}

  // Flujo público: las solicitudes no revelan si la cédula existe.
  const solicitarRecuperacion = async (e) => {
    e.preventDefault()
    setMensajeRecuperacion('')
    try {
      await API.post('/auth/solicitar-recuperacion', { identificador: cedulaRecuperacion.trim() })
      setMensajeRecuperacion('Si existe una cuenta activa con correo verificado, recibirás un enlace. Tu contraseña actual NO se modifica por solicitarlo.')
    } catch {
      setMensajeRecuperacion('No fue posible completar la solicitud.')
    }
  }

  const confirmarRecuperacion = async (e) => {
    e.preventDefault()
    setMensajeRecuperacion('')
    if (claveRecuperacion !== claveRecuperacionConfirmada) {
      setMensajeRecuperacion('Las contraseñas no coinciden.')
      return
    }
    try {
      await API.post('/auth/confirmar-recuperacion', { token: tokenRecuperacion, password: claveRecuperacion })
      setTokenRecuperacion('')
      setClaveRecuperacion('')
      setClaveRecuperacionConfirmada('')
      setError('Contraseña actualizada. Inicia sesión con tu nueva clave.')
    } catch (err) {
      setMensajeRecuperacion(
        mensajeValidacion(err, 'No se pudo restablecer la contraseña. Comprueba el enlace y los datos.')
      )
    }
  }

  const confirmarCorreo = async () => {
    setMensajeRecuperacion('')
    try {
      await API.post('/auth/verificar-correo', { token: tokenCorreo })
      setTokenCorreo('')
      setMensajeRecuperacion('¡Correo confirmado! Ya puedes iniciar sesión. Si tu cuenta estaba pendiente, revisa la invitación recibida.')
    } catch (err) {
      setMensajeRecuperacion(
        mensajeValidacion(err, 'El enlace de verificación no es válido o ha vencido.')
      )
    }
  }

  if (!token && tokenCorreo) return (
    <main className="pantalla-acceso"><section className="tarjeta-acceso">
      <h1>Confirmar nuevo correo</h1><p>Confirma que esta dirección te pertenece.</p>
      <button className="boton-primario" type="button" onClick={confirmarCorreo}>Confirmar correo</button>
      {mensajeRecuperacion && <p role="status">{mensajeRecuperacion}</p>}
    </section></main>
  )

  if (!token && tokenRecuperacion) return (
    <main className="pantalla-acceso"><section className="tarjeta-acceso">
      <h1>Crear nueva contraseña</h1>
      <p className="ayuda-clave">{CLAVE_AYUDA}</p>
      <form onSubmit={confirmarRecuperacion}>
        <label>Nueva contraseña<input type="password" minLength={8} maxLength={CLAVE_MAX} autoComplete="new-password" required value={claveRecuperacion} onChange={e => setClaveRecuperacion(e.target.value)} /></label>
        <label>Confirmar contraseña<input type="password" minLength={8} maxLength={CLAVE_MAX} required value={claveRecuperacionConfirmada} onChange={e => setClaveRecuperacionConfirmada(e.target.value)} /></label>
        <button className="boton-primario" type="submit">Guardar contraseña nueva</button>
        {mensajeRecuperacion && <p role="alert">{mensajeRecuperacion}</p>}
      </form>
    </section></main>
  )

  if (!token && vistaRecuperacion) return (
    <main className="pantalla-acceso"><section className="tarjeta-acceso">
      <h1>¿Olvidaste tu contraseña?</h1>
      <p>Ingresa tu cédula o correo verificado. Si existe una cuenta activa, enviaremos un enlace. Pedirlo no cambia tu contraseña.</p>
      <form onSubmit={solicitarRecuperacion}>
        <label>Cédula o correo<input type="text" autoComplete="username" maxLength={254} required value={cedulaRecuperacion} onChange={e => setCedulaRecuperacion(e.target.value)}/></label>
        <button className="boton-primario" type="submit">Solicitar enlace</button>
      </form>
      {mensajeRecuperacion && <p role="status">{mensajeRecuperacion}</p>}
      <button type="button" className="boton-volver" onClick={() => { setVistaRecuperacion(false); setMensajeRecuperacion('') }}><span aria-hidden="true">←</span> Volver al inicio de sesión</button>
    </section></main>
  )

  if (!token && tokenActivacion) return (
    <main className="pantalla-acceso"><section className="tarjeta-acceso">
      <h1>Activa tu cuenta IguanaTu</h1>
      <p className="texto-secundario">{CLAVE_AYUDA}</p>
      <form onSubmit={confirmarActivacion}>
        <label htmlFor="nombre-usuario-activar">Nombre de usuario</label><input id="nombre-usuario-activar" type="text" minLength={3} maxLength={30} autoComplete="username" placeholder="Ejemplo: anthony123" required value={nombreUsuarioActivacion} onChange={e => setNombreUsuarioActivacion(e.target.value)} />
        <label htmlFor="clave-activar">Contraseña nueva</label>
        <input id="clave-activar" type="password" minLength={8} maxLength={CLAVE_MAX} autoComplete="new-password" required value={claveActivacion} onChange={e => setClaveActivacion(e.target.value)} />
        <label htmlFor="clave-confirmar">Confirmar contraseña</label>
        <input id="clave-confirmar" type="password" minLength={8} maxLength={CLAVE_MAX} autoComplete="new-password" required value={claveActivacionConfirmada} onChange={e => setClaveActivacionConfirmada(e.target.value)} />
        {mensajeActivacion && <p role="alert" className="mensaje-error">{mensajeActivacion}</p>}
        <button className="boton-primario" type="submit">Activar mi cuenta</button>
      </form>
    </section></main>
  )

  if (!token) return (
    <main className="pantalla-acceso">
      <div className="acceso-decoracion" aria-hidden="true">🦎</div>
      <section className="tarjeta-acceso">
        <div className="marca-acceso"><img className="logo-restaurante" src="/logoiguanatu.png" alt="IguanaTu" /></div>
        <p className="submarca">BENEFICIOS PARA CLIENTES</p>
        <h1>¡Qué gusto verte!</h1>
        <p className="texto-secundario">Ingresa para consultar tus puntos, tus compras y tus recompensas.</p>
        <form onSubmit={iniciarSesion}>
          <label htmlFor="cedula">Cédula,nombre de usuario o correo verificado</label>
          <input id="cedula" type="text" autoComplete="username" maxLength={254} placeholder="10 dígitos o tu correo" value={cedula} onChange={e => setCedula(e.target.value)} required />
          <label htmlFor="contrasena">Contraseña</label>
          <input id="contrasena" type="password" autoComplete="current-password" placeholder="Tu contraseña" value={password} onChange={e => setPassword(e.target.value)} required />
          {error && <p className="mensaje-error" role="alert">{error}</p>}
          <button className="boton-primario" disabled={ingresando} type="submit">{ingresando ? 'Ingresando...' : 'Ingresar a mi cuenta'}</button>
        </form>
        <button type="button" className="enlace" onClick={() => { setVistaRecuperacion(true); setMensajeRecuperacion('') }}>¿Olvidaste tu contraseña?</button>
        {mensajeRecuperacion && <p role="status">{mensajeRecuperacion}</p>}
        <p className="nota-acceso">¿No has creado tu contraseña? Revisa el enlace de activación enviado a tu correo o solicita otro al restaurante.</p>
      </section>
    </main>
  )

  const saludo = perfil?.nombres?.trim()?.split(' ')[0] || 'Cliente'
  const disponibles = cupones.filter(c => c.estado === 'disponible').length

  const navegacion = [
    ['inicio', '🏠', 'Inicio'],
    ['consumo', '🗓️', 'Consumo'],
    ['compras', '🧾', 'Historial'],
    ['promociones', '🎁', 'Promociones'],
    ['cupones', '🎟️', 'Cupones'],
    ['cuenta', '🔒', 'Mi cuenta'],
  ]

  return (
    <div className="app-cliente">
      <header className="barra-superior">
        <div className="marca"><span aria-hidden="true">🦎</span> Iguana<span className="acento">Tu</span></div>
        <button className="boton-salir" onClick={cerrarSesion}>Cerrar sesión</button>
      </header>
      <main className="contenido">
        <div className="bienvenida">
          <div><p className="saludo-pequeno">¡Hola, {saludo}!</p><h1>Tu rincón de beneficios</h1></div>
          <button className="boton-refrescar" onClick={() => { actualizar(); setActualizacionFidelizacion((n) => n + 1) }} disabled={cargando} aria-label="Actualizar información">{cargando ? 'Actualizando...' : '↻ Actualizar'}</button>
        </div>
        {error && <p className="mensaje-error" role="alert">{error}</p>}
        <section className="tarjeta-saldo" aria-label="Saldo de puntos">
          <div><p className="saldo-etiqueta">PUNTOS DISPONIBLES</p><div className="saldo-valor">{perfil?.puntos_acumulados ?? '—'} <span>pts</span></div><p className="saldo-subtitulo">Nivel: {perfil?.nivel_fidelizacion === 'Basico' ? 'Básico' : (perfil?.nivel_fidelizacion || 'Básico')} · {perfil?.puntos_historicos ?? 0} puntos ganados históricamente</p></div>
          <div className="saldo-ilustracion" aria-hidden="true">★</div>
        </section>
        <nav className="pestanas" aria-label="Secciones de mi cuenta">
          {navegacion.map(([id, emoji, etiqueta]) => (
            <button key={id} type="button" className={seccion === id ? 'pestana activa' : 'pestana'} onClick={() => setSeccion(id)} aria-current={seccion === id ? 'page' : undefined}><span aria-hidden="true">{emoji}</span> {etiqueta}</button>
          ))}
        </nav>

        {seccion === 'consumo' && <MiConsumo api={API} token={token} actualizacion={actualizacionFidelizacion} />}
        {seccion === 'cuenta' && <section className="tarjeta">
          <div className="cabecera-seccion"><h2>Cambiar mi contraseña</h2><span className="chip">Seguridad</span></div>
          <p className="ayuda">{CLAVE_AYUDA} Al guardarla se cerrará la sesión.</p>
          <form onSubmit={cambiarClave} className="formulario-clave">
            <label>Contraseña actual<input type="password" autoComplete="current-password" value={claveActual} onChange={e => setClaveActual(e.target.value)} required /></label>
            <label>Contraseña nueva<input type="password" autoComplete="new-password" minLength={8} maxLength={CLAVE_MAX} value={claveNueva} onChange={e => setClaveNueva(e.target.value)} required /></label>
            <label>Confirmar contraseña<input type="password" autoComplete="new-password" minLength={8} maxLength={CLAVE_MAX} value={claveConfirmacion} onChange={e => setClaveConfirmacion(e.target.value)} required /></label>
            {mensajeClave && <p className="mensaje-error" role="alert">{mensajeClave}</p>}
            <button className="boton-primario" type="submit" disabled={cambiandoClave}>{cambiandoClave ? 'Actualizando...' : 'Guardar nueva contraseña'}</button>
          </form>
          <div className="separador-cuenta" />
          <div className="cabecera-seccion"><h2>Mi correo electrónico</h2><span className="chip">Verificación</span></div>
          <p className="ayuda">Correo actual: <strong>{perfil?.correo || 'No registrado'}</strong> · {perfil?.correo_verificado ? 'Verificado' : 'Sin verificar'}.</p>
          <p className="ayuda">¿Quieres cambiarlo? Escribe uno nuevo y tu contraseña actual. Enviaremos un enlace al nuevo correo; el anterior seguirá registrado hasta que lo confirmes.</p>
          <form onSubmit={solicitarCambioCorreo} className="formulario-clave">
            <label>Correo nuevo<input type="email" autoComplete="email" maxLength={254} value={correoNuevo} onChange={e => setCorreoNuevo(e.target.value)} required /></label>
            <label>Confirma tu contraseña<input type="password" autoComplete="current-password" value={claveCorreo} onChange={e => setClaveCorreo(e.target.value)} required /></label>
            {mensajeCorreo && <p role="status" className="mensaje-cuenta">{mensajeCorreo}</p>}
            <button className="boton-primario" type="submit" disabled={guardandoCorreo}>{guardandoCorreo ? 'Enviando...' : 'Verificar nuevo correo'}</button>
          </form>
          <p className="ayuda" style={{ marginTop: 14 }}>Si perdiste acceso a tu correo y también olvidaste tu contraseña, solicita asistencia presencial al administrador del restaurante. Nunca basta con conocer la cédula.</p>
        </section>}
        {seccion === 'inicio' && <div className="secciones">
          <section className="tarjeta panel-perfil">
            <div className="cabecera-seccion"><h2>Mi perfil</h2><span className="chip">Cuenta cliente</span></div>
            <div className="datos-perfil"><div><span>Nombre</span><strong>{perfil?.nombres} {perfil?.apellidos}</strong></div><div><span>Cédula</span><strong>{perfil?.cedula}</strong></div></div>
          </section>
          <section className="tarjeta">
            <div className="cabecera-seccion"><h2>Mi actividad</h2><span className="texto-suave">{actualizado ? `Actualizado ${actualizado}` : ''}</span></div>
            <div className="resumen-grid"><div><strong>{compras.total}</strong><span>Compras registradas</span></div><div><strong>{movimientos.total}</strong><span>Movimientos de puntos</span></div><div><strong>{disponibles}</strong><span>Cupones disponibles</span></div></div>
          </section>
          <section className="tarjeta"><div className="cabecera-seccion"><h2>Mis últimos movimientos</h2><button className="enlace" onClick={() => setSeccion('compras')}>Ver historial</button></div>
            {movimientos.registros.length ? <div className="lista">
              {movimientos.registros.slice(0, 3).map(m => <div className="fila" key={m.id}><div><strong>{m.tipo === 'canje' ? 'Canje de puntos' : 'Puntos por compra'}</strong><span>{fechaLegible(m.fecha)}</span></div><b className={m.variacion < 0 ? 'negativo' : 'positivo'}>{m.variacion > 0 ? '+' : ''}{m.variacion} pts</b></div>)}
            </div> : <EstadoVacio texto="Todavía no tienes movimientos de puntos." />}</section>
        </div>}

        {seccion === 'compras' && <div className="secciones">
          <section className="tarjeta"><div className="cabecera-seccion"><h2>Mis compras</h2><span className="chip">{compras.total} registradas</span></div>
            {compras.registros.length ? <div className="lista">
              {compras.registros.map(c => <div className="fila" key={c.id}><div><strong>{c.detalle}</strong><span>{fechaLegible(c.fecha)} · Compra #{c.id}</span><small>{c.puntos_ganados === null ? 'Puntos por compra sin vínculo confirmado' : `+${c.puntos_ganados} puntos registrados`}</small>{Array.isArray(c.items) && c.items.length > 0 && <small style={{ display: 'block', marginTop: 5 }}>Productos: {c.items.map(p => `${p.cantidad} × ${p.nombre} (${DINERO.format(Number(p.subtotal))})`).join(' · ')}</small>}</div><b>{DINERO.format(c.monto_total)}</b></div>)}
            </div> : <EstadoVacio texto="Todavía no se han registrado compras en tu cuenta." />}
            <div className="paginacion"><button disabled={cargando || compras.pagina <= 1} onClick={() => actualizar(compras.pagina - 1, movimientos.pagina)}>Anterior</button><span>Página {compras.pagina} de {compras.total_paginas}</span><button disabled={cargando || compras.pagina >= compras.total_paginas} onClick={() => actualizar(compras.pagina + 1, movimientos.pagina)}>Siguiente</button></div>
          </section>
          <section className="tarjeta"><div className="cabecera-seccion"><h2>Historial de puntos</h2><span className="chip">{movimientos.total} movimientos</span></div>
            {movimientos.registros.length ? <div className="lista">
              {movimientos.registros.map(m => <div className="fila" key={m.id}><div><strong>{m.tipo === 'canje' ? 'Canje de promoción' : m.tipo === 'acumulacion_periodo' ? 'Acumulación por consumo del período' : 'Acumulación por compra'}</strong><span>{fechaLegible(m.fecha)}</span><small>{m.compra_id ? `Compra #${m.compra_id}` : (m.tipo === 'canje' ? `Canje #${m.id} (no es compra)` : (m.tipo === 'acumulacion_periodo' ? `Movimiento del período #${m.id}` : `Movimiento histórico #${m.id} · vínculo pendiente`))}</small></div><b className={m.variacion < 0 ? 'negativo' : 'positivo'}>{m.variacion > 0 ? '+' : ''}{m.variacion} pts</b></div>)}
            </div> : <EstadoVacio texto="Sin movimientos por ahora." />}
            <div className="paginacion"><button disabled={cargando || movimientos.pagina <= 1} onClick={() => actualizar(compras.pagina, movimientos.pagina - 1)}>Anterior</button><span>Página {movimientos.pagina} de {movimientos.total_paginas}</span><button disabled={cargando || movimientos.pagina >= movimientos.total_paginas} onClick={() => actualizar(compras.pagina, movimientos.pagina + 1)}>Siguiente</button></div>
          </section>
        </div>}

        {seccion === 'promociones' && <section className="tarjeta"><div className="cabecera-seccion"><h2>Promociones disponibles</h2><span className="chip">{promociones.length} activas</span></div><p className="ayuda">Consulta las recompensas y solicita el canje al personal del restaurante.</p>
          {promociones.length ? <div className="promo-grid">{promociones.map(p => <article className="promo" key={p.id}><div className="promo-icono" aria-hidden="true">🎁</div><h3>{p.nombre}</h3><p>{p.descripcion}</p><div className="promo-pie"><strong>{p.costo_puntos} pts · Nivel {p.nivel_minimo === 'Basico' ? 'Básico' : p.nivel_minimo}</strong><span className={p.puede_canjear ? 'etiqueta-positiva' : 'etiqueta-neutra'}>{p.puede_canjear ? 'Disponible para canjear' : (!p.cumple_nivel ? `Requiere nivel ${p.nivel_minimo}` : `Te faltan ${p.faltan_puntos} puntos`)}</span></div></article>)}</div> : <EstadoVacio texto="No hay promociones activas en este momento." />}
        </section>}

        {seccion === 'cupones' && <MiCumple api={API} token={token} actualizacion={actualizacionFidelizacion} />}
        {seccion === 'cupones' && <section className="tarjeta"><div className="cabecera-seccion"><h2>Mis cupones</h2><span className="chip">{disponibles} disponibles</span></div><p className="ayuda">Los cupones los emite y valida el administrador. Esta pantalla es informativa.</p>
          {cupones.length ? <div className="lista">{cupones.map(c => <div className="fila" key={c.id}><div><strong>{c.promocion}</strong><span>{c.descripcion}</span><small>Emitido: {fechaLegible(c.fecha_emision)} · Cupón #{c.id}</small></div><span className={c.estado === 'disponible' ? 'etiqueta-positiva' : 'etiqueta-neutra'}>{c.estado}</span></div>)}</div> : <EstadoVacio texto="Todavía no tienes cupones. Consulta las promociones activas." />}
        </section>}
        <p className="pie-app">IguanaTu · Programa de fidelización</p>
      </main>
    </div>
  )
}

export default App
