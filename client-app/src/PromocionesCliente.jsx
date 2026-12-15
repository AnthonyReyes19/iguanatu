import { useState } from 'react'
import './Cupones.css'

const dia = new Intl.DateTimeFormat('es-EC', { dateStyle: 'medium', timeZone: 'UTC' })
const diaEcuador = new Intl.DateTimeFormat('es-EC', { dateStyle: 'medium', timeZone: 'America/Guayaquil' })

function fechaEmision(fecha) {
  return diaEcuador.format(new Date(/(?:Z|[+-]\d{2}:\d{2})$/.test(fecha) ? fecha : `${fecha}Z`))
}

export function PromocionesCliente({ api, token, promociones, alObtener }) {
  const [ocupado, setOcupado] = useState(null)
  const [error, setError] = useState('')

  async function obtener(promocion) {
    setOcupado(promocion.id)
    setError('')
    try {
      await api.post(`/clientes/me/promociones/${promocion.id}/cupon`, {}, {
        headers: { Authorization: `Bearer ${token}` },
      })
      alObtener()
    } catch (e) {
      const detalle = e.response?.data?.detail
      setError(typeof detalle === 'string' ? detalle : 'No se pudo obtener el cupón.')
    } finally {
      setOcupado(null)
    }
  }

  return (
    <section className="tarjeta">
      <div className="cabecera-seccion"><h2>Promociones disponibles</h2><span className="chip">{promociones.length} activas</span></div>
      {error && <p className="mensaje-error" role="alert">{error}</p>}
      {promociones.length === 0 && <p className="ayuda">Por ahora no hay promociones activas.</p>}
      <div className="promo-grid">
        {promociones.map((p) => {
          const pendiente = p.cupon_pendiente_id != null
          const puedeEmitir = p.emision_habilitada && (pendiente || p.puede_canjear)
          return (
            <article className="promo promo-con-cupon" key={p.id}>
              <h3>{p.nombre}</h3>
              <p>{p.descripcion}</p>
              <div className="promo-pie">
                <strong>{p.costo_puntos} pts · Nivel {p.nivel_minimo === 'Basico' ? 'Básico' : p.nivel_minimo}</strong>
                {p.frecuencia && <small>{p.frecuencia === 'mensual' ? 'Una vez al mes' : 'Una vez por semana'}</small>}
                {puedeEmitir ? <button type="button" className="boton-primario" disabled={ocupado !== null}
                  onClick={() => obtener(p)}>
                  {ocupado === p.id ? 'Procesando…' : pendiente ? 'Ver mi cupón' : 'Obtener cupón'}
                </button> : <span className="etiqueta-neutra">
                  {p.disponible_desde ? `Disponible desde el ${dia.format(new Date(p.disponible_desde))}`
                    : !p.cumple_nivel ? `Requiere nivel ${p.nivel_minimo}`
                    : !p.puede_canjear ? `Te faltan ${p.faltan_puntos} puntos`
                    : 'Solicítala en el restaurante'}
                </span>}
              </div>
            </article>
          )
        })}
      </div>
    </section>
  )
}

export function CuponesNormales({ cupones }) {
  return (
    <section className="tarjeta">
      <h2>Cupones de promociones</h2>
      {cupones.length === 0 && <p className="ayuda">Todavía no tienes cupones de promociones.</p>}
      <div className="lista">
        {cupones.map((c) => (
          <article className="fila fila-cupon-normal" key={c.id}>
            <div>
              <strong>{c.promocion}</strong><span>{c.descripcion}</span>
              {c.fecha_emision && <small>Emitido el {fechaEmision(c.fecha_emision)}</small>}
              {c.codigo && <details className="codigo-cupon-cliente"><summary>Ver código</summary>
                <strong>{c.codigo}</strong><small>Muestra el código en el restaurante.</small>
              </details>}
            </div>
            <span className={c.estado === 'disponible' ? 'etiqueta-positiva' : 'etiqueta-neutra'}>
              {c.estado === 'disponible' ? 'Disponible' : c.estado === 'canjeado' ? 'Canjeado' : 'Vencido'}
            </span>
          </article>
        ))}
      </div>
    </section>
  )
}
