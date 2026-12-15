import { useEffect, useState } from 'react'
import axios from 'axios'
import './CampanaCupones.css'

const errorApi = (error) => typeof error.response?.data?.detail === 'string'
  ? error.response.data.detail
  : 'No se pudo completar la solicitud.'
const cabecera = (token) => ({ headers: { Authorization: `Bearer ${token}` } })

export function FrecuenciasPromociones({ token, apiUrl, promociones, revision }) {
  const [reglas, setReglas] = useState(null)
  const [mensaje, setMensaje] = useState('')
  const [ocupada, setOcupada] = useState(null)

  useEffect(() => {
    const controlador = new AbortController()
    axios.get(`${apiUrl}/admin/promociones/reglas`, {
      ...cabecera(token), signal: controlador.signal,
    }).then(({ data }) => setReglas(data)).catch((e) => {
      if (e.code !== 'ERR_CANCELED') setMensaje(errorApi(e))
    })
    return () => controlador.abort()
  }, [apiUrl, token, revision])

  async function guardar(id, frecuencia) {
    setOcupada(id)
    setMensaje('')
    try {
      await axios.put(`${apiUrl}/admin/promociones/${id}/frecuencia`, { frecuencia }, cabecera(token))
      setReglas((previas) => ({ ...previas, [id]: { ...previas[id], frecuencia } }))
      setMensaje('Frecuencia guardada.')
    } catch (e) {
      setMensaje(errorApi(e))
    } finally {
      setOcupada(null)
    }
  }

  const normales = promociones.filter((p) => reglas?.[p.id] && !reglas[p.id].cumpleanios)
  if (!mensaje && normales.length === 0) return null
  return (
    <section className="panel-cupones">
      <h3>Frecuencia por cliente</h3>
      {normales.map((p) => <label key={p.id}>{p.nombre}
        <select value={reglas[p.id].frecuencia} disabled={ocupada !== null}
          onChange={(e) => guardar(p.id, e.target.value)}>
          <option value="semanal">Una vez por semana</option>
          <option value="mensual">Una vez por mes</option>
        </select>
      </label>)}
      {mensaje && <p role="status">{mensaje}</p>}
    </section>
  )
}

export function CampanaCumpleanios({ token, apiUrl, alGuardar }) {
  const [campana, setCampana] = useState(null)
  const [premios, setPremios] = useState([])
  const [mensaje, setMensaje] = useState('')
  const [ocupado, setOcupado] = useState(false)

  useEffect(() => {
    const controlador = new AbortController()
    const opciones = {
      ...cabecera(token), signal: controlador.signal,
    }
    Promise.all([
      axios.get(`${apiUrl}/admin/cumpleanios/configuracion`, opciones),
      axios.get(`${apiUrl}/admin/cumpleanios/premios`, opciones),
    ]).then(([configuracion, registrados]) => {
      setCampana(String(configuracion.data.promocion_id ?? ''))
      setPremios(registrados.data)
    }).catch((e) => {
      if (e.code !== 'ERR_CANCELED') setMensaje(errorApi(e))
    })
    return () => controlador.abort()
  }, [apiUrl, token])

  async function crearPremio(evento) {
    evento.preventDefault()
    const formulario = evento.currentTarget
    const datos = new FormData(formulario)
    setOcupado(true)
    setMensaje('')
    try {
      const { data } = await axios.post(`${apiUrl}/admin/cumpleanios/premios`, {
        nombre: datos.get('nombre').trim(),
        descripcion: datos.get('descripcion').trim(),
      }, cabecera(token))
      setPremios((previos) => [...previos, data])
      setCampana(String(data.id))
      formulario.reset()
      setMensaje('Premio creado. Pulsa Guardar campaña para activarlo.')
      alGuardar()
    } catch (e) {
      setMensaje(errorApi(e))
    } finally {
      setOcupado(false)
    }
  }

  async function guardar(evento) {
    evento.preventDefault()
    setOcupado(true)
    setMensaje('')
    try {
      await axios.put(`${apiUrl}/admin/cumpleanios/configuracion`, {
        promocion_id: campana ? Number(campana) : null,
      }, cabecera(token))
      setMensaje('Campaña guardada.')
      alGuardar()
    } catch (e) {
      setMensaje(errorApi(e))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section className="panel-cupones">
      <h3>Campaña de cumpleaños</h3>
      <form onSubmit={crearPremio}>
        <h4>Crear premio de cumpleaños</h4>
        <label>Nombre del premio<input name="nombre" minLength={3} maxLength={100} required disabled={ocupado} /></label>
        <label>Descripción<input name="descripcion" minLength={3} maxLength={255} required disabled={ocupado} /></label>
        <p>0 puntos · Una vez por año · Válido durante el cumpleaños</p>
        <button type="submit" disabled={ocupado || campana === null}>Crear premio</button>
      </form>
      <hr />
      <form onSubmit={guardar}>
        <label>Promoción de cumpleaños
          <select value={campana ?? ''} disabled={ocupado || campana === null}
            onChange={(e) => setCampana(e.target.value)}>
            <option value="">Campaña desactivada</option>
            {premios.filter((p) => p.activa || String(p.id) === campana).map((p) =>
              <option key={p.id} value={p.id}>{p.nombre} · 0 puntos{!p.activa ? ' (inactiva)' : ''}</option>)}
          </select>
        </label>
        <button type="submit" disabled={ocupado || campana === null}>Guardar campaña</button>
      </form>
      {mensaje && <p role="status">{mensaje}</p>}
    </section>
  )
}

export function ValidarCupones({ token, apiUrl, alConfirmar }) {
  const [codigo, setCodigo] = useState('')
  const [consulta, setConsulta] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  const [mensaje, setMensaje] = useState('')

  async function solicitar(accion) {
    setOcupado(true)
    setMensaje('')
    if (accion === 'consultar') setConsulta(null)
    try {
      const { data } = await axios.post(`${apiUrl}/admin/cupones/${accion}`, {
        codigo: codigo.trim().toUpperCase(),
      }, cabecera(token))
      setConsulta(data)
      if (accion === 'validar') {
        setMensaje('Entrega confirmada.')
        alConfirmar()
      }
    } catch (e) {
      setConsulta(null)
      setMensaje(errorApi(e))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section className="panel-cupones">
      <h3>Validar cupones</h3>
      <form onSubmit={(e) => { e.preventDefault(); solicitar('consultar') }}>
        <label>Código del cupón
          <input value={codigo} required maxLength={17} autoComplete="off" disabled={ocupado}
            pattern="[Pp]?[0-9A-Fa-f]{16}" spellCheck={false}
            onChange={(e) => { setCodigo(e.target.value.trim()); setConsulta(null); setMensaje('') }} />
        </label>
        <button type="submit" disabled={ocupado}>Consultar código</button>
      </form>
      {consulta && <div className="cupon-consultado">
        <strong>{consulta.promocion}</strong>
        <p>{consulta.cliente} · Cédula ••••{consulta.cedula_terminacion}</p>
        <p>{consulta.tipo === 'cumpleanios' ? 'Cumpleaños' : 'Promoción'} · {consulta.estado}</p>
        {consulta.estado === 'disponible' &&
          <button type="button" disabled={ocupado} onClick={() => solicitar('validar')}>Confirmar entrega</button>}
      </div>}
      {mensaje && <p role="status">{mensaje}</p>}
    </section>
  )
}
