import { useEffect, useState } from 'react'
import axios from 'axios'

export default function GestionFidelizacion({ token, apiUrl }) {
  const [promociones, setPromociones] = useState([])
  const [campana, setCampana] = useState('')
  const [tarifa, setTarifa] = useState('')
  const [listo, setListo] = useState(false)
  const [mensaje, setMensaje] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const config = { headers: { Authorization: `Bearer ${token}` } }

  useEffect(() => {
    const headers = { Authorization: `Bearer ${token}` }
    const controller = new AbortController()
    const opciones = { headers, signal: controller.signal }
    Promise.all([
      axios.get(`${apiUrl}/promociones`, opciones),
      axios.get(`${apiUrl}/admin/cumpleanios/configuracion`, opciones),
      axios.get(`${apiUrl}/admin/consumo-periodo/tarifa`, opciones),
    ]).then(([p, c, t]) => {
      setPromociones(p.data)
      setCampana(String(c.data.promocion_id ?? ''))
      setTarifa(String(t.data.puntos_por_dolar ?? ''))
      setListo(true)
    }).catch((e) => {
      if (e.code !== 'ERR_CANCELED') setMensaje('No se pudo consultar la campaña de cumpleaños.')
    })
    return () => controller.abort()
  }, [apiUrl, token])

  async function ejecutar(event, ruta, metodo, datos, texto) {
    event.preventDefault()
    const formulario = event.currentTarget
    setOcupado(true)
    setMensaje('')
    try {
      const resultado = await axios[metodo](`${apiUrl}/admin${ruta}`, datos, config)
      setMensaje(texto(resultado.data))
      if (metodo === 'post') formulario.reset()
    } catch (error) {
      const detalle = error.response?.data?.detail
      setMensaje(typeof detalle === 'string' ? detalle : 'Revisa los datos del formulario.')
    } finally {
      setOcupado(false)
    }
  }

  function ruc(event) {
    const campos = new FormData(event.currentTarget)
    return ejecutar(event, '/consumo-periodo/documentos/ruc', 'post', {
      cedula: campos.get('cedula').trim(),
      ruc: campos.get('ruc').trim(),
      identidad_verificada: campos.has('verificada'),
    }, (datos) => datos.mensaje)
  }

  function guardar(event) {
    return ejecutar(event, '/cumpleanios/configuracion', 'put', {
      promocion_id: campana ? Number(campana) : null,
    }, () => 'Campaña guardada.')
  }

  function guardarTarifa(event) {
    return ejecutar(event, '/consumo-periodo/tarifa', 'put', {
      puntos_por_dolar: Number(tarifa),
    }, () => 'Tarifa guardada para nuevos períodos. También se usa en el POS.')
  }

  function canjear(event) {
    const campos = new FormData(event.currentTarget)
    return ejecutar(event, '/cumpleanios/canjear', 'post', { codigo: campos.get('codigo').trim() },
      (datos) => `Cupón canjeado por ${datos.nombre}.`)
  }

  return (
    <div className="consumo-tarjeta consumo-beneficios">
      <details>
        <summary>Tarifa de puntos</summary>
        <form onSubmit={guardarTarifa}>
          <fieldset disabled={ocupado || !listo}>
            <label>Puntos por dólar<input type="number" min="1" max="2147483647" value={tarifa} onChange={(e) => setTarifa(e.target.value)} required /></label>
            <button type="submit">Guardar tarifa</button>
          </fieldset>
          <p>Se usa en nuevos períodos y en compras del POS. Cada mes conserva la tarifa de su primer corte confirmado.</p>
        </form>
      </details>
      <details>
        <summary>Vincular un RUC a un cliente</summary>
        <form onSubmit={ruc}>
          <fieldset disabled={ocupado}>
            <label>Cédula del cliente<input name="cedula" inputMode="numeric" pattern="[0-9]{10}" required /></label>
            <label>RUC del titular<input name="ruc" inputMode="numeric" pattern="[0-9]{13}" required /></label>
            <label><span><input name="verificada" type="checkbox" required /> Verifiqué quién es el titular del documento</span></label>
            <button type="submit">Vincular RUC</button>
          </fieldset>
        </form>
      </details>
      <details>
        <summary>Campaña y cupones de cumpleaños</summary>
        <form onSubmit={guardar}>
          <fieldset disabled={ocupado || !listo}>
            <label>Promoción de cumpleaños
              <select value={campana} onChange={(e) => setCampana(e.target.value)}>
                <option value="">Campaña desactivada</option>
                {promociones.filter((p) => p.activa || String(p.id) === campana).map((p) =>
                  <option key={p.id} value={p.id}>{p.nombre}{!p.activa ? ' (inactiva)' : ''}</option>)}
              </select>
            </label>
            <button type="submit">Guardar campaña</button>
          </fieldset>
        </form>
        <form onSubmit={canjear}>
          <fieldset disabled={ocupado}>
            <label>Código del cupón<input name="codigo" pattern="[A-Fa-f0-9]{16}" required /></label>
            <button type="submit">Canjear cupón</button>
          </fieldset>
        </form>
      </details>
      {mensaje && <p role="status">{mensaje}</p>}
    </div>
  )
}
