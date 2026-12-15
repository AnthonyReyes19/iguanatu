import { useEffect, useState } from 'react'
import axios from 'axios'
import './CumpleaniosCliente.css'

const autorizacion = (token) => ({ headers: { Authorization: `Bearer ${token}` } })
const direccion = (apiUrl, cedula) => `${apiUrl}/admin/clientes/${cedula}/cumpleanios`
const detalleError = (e) => typeof e.response?.data?.detail === 'string'
  ? e.response.data.detail
  : 'No se pudo consultar o guardar el cumpleaños.'

export function CorregirCumpleanios({ token, apiUrl }) {
  const [cedula, setCedula] = useState('')
  const [cliente, setCliente] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  const [mensaje, setMensaje] = useState('')

  async function consultar(e) {
    e.preventDefault()
    setOcupado(true)
    setCliente(null)
    setMensaje('')
    try {
      const { data } = await axios.get(direccion(apiUrl, cedula), autorizacion(token))
      setCliente(data)
    } catch (error) {
      setMensaje(detalleError(error))
    } finally {
      setOcupado(false)
    }
  }

  async function guardar(e) {
    e.preventDefault()
    const formulario = e.currentTarget
    const campos = new FormData(formulario)
    setOcupado(true)
    setMensaje('')
    try {
      const { data } = await axios.put(direccion(apiUrl, cedula), {
        dia: Number(campos.get('dia')), mes: Number(campos.get('mes')),
        dia_anterior: cliente.dia, mes_anterior: cliente.mes,
        motivo: campos.get('motivo').trim(),
      }, autorizacion(token))
      formulario.reset()
      setCliente(data)
      setMensaje(data.cambio ? 'Fecha corregida. El cambio quedó registrado.' : 'La fecha ya estaba registrada así.')
    } catch (error) {
      setMensaje(detalleError(error))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section className="cumple-cliente">
      <h3>Corregir cumpleaños</h3>
      <form className="cumple-cliente-form" onSubmit={consultar}>
        <label>Cédula del cliente
          <input inputMode="numeric" pattern="[0-9]{10}" maxLength={10} required value={cedula}
            disabled={ocupado} onChange={(e) => {
              setCedula(e.target.value.replace(/\D/g, ''))
              setCliente(null)
              setMensaje('')
            }} />
        </label>
        <button type="submit" disabled={ocupado}>Consultar cliente</button>
      </form>
      {cliente && <>
        <p>
          <strong>{cliente.cliente}</strong> · {cliente.dia
            ? `Cumpleaños registrado: ${cliente.dia}/${cliente.mes}`
            : 'Cumpleaños sin registrar'}
        </p>
        <form key={`${cedula}-${cliente.dia}-${cliente.mes}`} className="cumple-cliente-form" onSubmit={guardar}>
          <div className="cumple-fecha">
            <label>Día<input name="dia" type="number" min={1} max={31} required defaultValue={cliente.dia ?? ''} /></label>
            <label>Mes<input name="mes" type="number" min={1} max={12} required defaultValue={cliente.mes ?? ''} /></label>
          </div>
          <label>Motivo de la corrección
            <textarea name="motivo" required minLength={5} maxLength={255} rows={2} />
          </label>
          <button type="submit" disabled={ocupado}>Guardar fecha</button>
        </form>
      </>}
      {mensaje && <p role="status">{mensaje}</p>}
    </section>
  )
}

function estadoCumple(datos) {
  if (!datos) return 'Consultando cumpleaños…'
  if (datos.cupon?.estado === 'canjeado') return 'El cliente ya canjeó su premio de cumpleaños este año.'
  if (datos.cupon?.estado === 'vencido') return 'El cupón de cumpleaños de este año venció.'
  if (datos.cupon?.estado === 'disponible') return 'El cupón ya está emitido y pendiente de entrega.'
  if (!datos.dia) return 'El cliente todavía debe registrar el día y mes de su cumpleaños.'
  if (!datos.promocion) return 'La campaña de cumpleaños no está activa.'
  return datos.puede_reclamar ? 'Disponible hoy · 0 puntos' : `Disponible el ${datos.dia}/${datos.mes} · 0 puntos`
}

export function CumpleEnMostrador({ token, apiUrl, cedula }) {
  const [datos, setDatos] = useState(null)
  const [mensaje, setMensaje] = useState('')
  const [ocupado, setOcupado] = useState(false)

  useEffect(() => {
    const ctrl = new AbortController()
    axios.get(direccion(apiUrl, cedula), {
      ...autorizacion(token), signal: ctrl.signal,
    }).then(({ data }) => setDatos(data)).catch((e) => {
      if (e.code !== 'ERR_CANCELED') setMensaje(detalleError(e))
    })
    return () => ctrl.abort()
  }, [apiUrl, cedula, token])

  async function obtener() {
    setOcupado(true)
    setMensaje('')
    try {
      const { data } = await axios.post(`${direccion(apiUrl, cedula)}/cupon`, {}, autorizacion(token))
      setDatos((actual) => ({ ...actual, cupon: data, puede_reclamar: false }))
    } catch (e) {
      setMensaje(detalleError(e))
    } finally {
      setOcupado(false)
    }
  }

  const pendiente = datos?.cupon?.estado === 'disponible'
  const disponible = datos?.puede_reclamar || pendiente
  return (
    <section className={`cumple-cliente cumple-mostrador${disponible ? ' cumple-disponible' : ''}`}>
      <h4>Premio de cumpleaños</h4>
      {(datos?.cupon?.nombre || datos?.promocion) && <p><strong>{datos.cupon?.nombre || datos.promocion}</strong></p>}
      <p>{mensaje || estadoCumple(datos)}</p>
      {datos?.cupon?.codigo && <p>Código <strong>{datos.cupon.codigo}</strong>. Úsalo en Validar cupones.</p>}
      {disponible && !datos?.cupon?.codigo && <button type="button" onClick={obtener} disabled={ocupado}>
        {pendiente ? 'Ver código de cumpleaños' : 'Emitir cupón de cumpleaños'}
      </button>}
    </section>
  )
}
