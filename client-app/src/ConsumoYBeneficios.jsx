import { useEffect, useState } from 'react'

const dinero = new Intl.NumberFormat('es-EC', { style: 'currency', currency: 'USD' })
const meses = new Intl.DateTimeFormat('es-EC', { month: 'long', year: 'numeric', timeZone: 'UTC' })
const dia = new Intl.DateTimeFormat('es-EC', { dateStyle: 'medium', timeZone: 'UTC' })
const errorApi = (e) => typeof e.response?.data?.detail === 'string'
  ? e.response.data.detail
  : 'No se pudo consultar la información. Intenta de nuevo.'

export function MiConsumo({ api, token, actualizacion }) {
  const [pagina, setPagina] = useState(1)
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const ctrl = new AbortController()
    api.get('/clientes/me/consumos-periodo', {
      params: { pagina }, signal: ctrl.signal, headers: { Authorization: `Bearer ${token}` },
    }).then((r) => {
      setDatos(r.data)
      setError('')
    }).catch((e) => { if (e.code !== 'ERR_CANCELED') setError(errorApi(e)) })
    return () => ctrl.abort()
  }, [api, token, pagina, actualizacion])

  function cambiar(nueva) {
    setDatos(null)
    setPagina(nueva)
  }

  return (
    <section className="tarjeta">
      <h2>Mi consumo por período</h2>
      {error && <p className="mensaje-error" role="alert">{error}</p>}
      {!datos && !error && <p role="status">Cargando consumo…</p>}
      {datos && !datos.registros.length && <p>Todavía no tienes consumos por período registrados.</p>}
      {datos?.registros.map((r) => (
        <div className="fila" key={r.mes}>
          <div>
            <strong>{meses.format(new Date(r.mes))}</strong>
            <span>Acumulado hasta el {dia.format(new Date(r.corte))}</span>
            {r.cantidad != null && <small>Cantidad informada por el restaurante: {r.cantidad}</small>}
          </div>
          <div><b>{dinero.format(Number(r.monto))}</b><b className="positivo">+{r.puntos} pts</b></div>
        </div>
      ))}
      {datos?.total_paginas > 1 && <div className="paginacion">
        <button type="button" disabled={pagina <= 1} onClick={() => cambiar(pagina - 1)}>Anterior</button>
        <span>Página {pagina} de {datos.total_paginas}</span>
        <button type="button" disabled={pagina >= datos.total_paginas} onClick={() => cambiar(pagina + 1)}>Siguiente</button>
      </div>}
    </section>
  )
}

function mensajeCumple(datos) {
  if (!datos) return ''
  if (!datos.mes) return 'Registra el día y el mes de tu cumpleaños en Mi cuenta.'
  if (datos.cupon?.estado === 'canjeado') return 'Ya canjeaste tu premio de cumpleaños este año.'
  if (datos.cupon?.estado === 'vencido') return 'Tu cupón de cumpleaños de este año venció.'
  if (!datos.promocion) return 'La campaña de cumpleaños no está activa.'
  return 'Podrás reclamar tu premio el día de tu cumpleaños.'
}

export function MiCumple({ api, token, actualizacion, perfil = false, destacada = false, alReclamar }) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [revision, setRevision] = useState(0)
  const ruta = '/clientes/me/cumpleanios'
  useEffect(() => {
    const ctrl = new AbortController()
    api.get(ruta, { signal: ctrl.signal, headers: { Authorization: `Bearer ${token}` } })
      .then((r) => {
        setDatos(r.data)
        setError('')
      })
      .catch((e) => { if (e.code !== 'ERR_CANCELED') setError(errorApi(e)) })
    return () => ctrl.abort()
  }, [api, token, revision, actualizacion])

  async function ejecutar(metodo, destino, datosEnvio) {
    setError('')
    setOcupado(true)
    try {
      if (metodo === 'put') {
        await api.put(destino, datosEnvio, { headers: { Authorization: `Bearer ${token}` } })
        setDatos(null)
      } else {
        const r = await api.post(destino, null, { headers: { Authorization: `Bearer ${token}` } })
        setDatos((previo) => ({ ...previo, cupon: r.data, puede_reclamar: false }))
        alReclamar?.()
      }
      setRevision((n) => n + 1)
    } catch (e) {
      setError(errorApi(e))
    } finally {
      setOcupado(false)
    }
  }

  function guardar(e) {
    e.preventDefault()
    const campos = new FormData(e.currentTarget)
    return ejecutar('put', ruta, { mes: Number(campos.get('mes')), dia: Number(campos.get('dia')) })
  }

  if (perfil) return (
    <section className="tarjeta">
      <h2>Mi cumpleaños</h2>
      {error && <p className="mensaje-error" role="alert">{error}</p>}
      {datos?.mes && <p className="ayuda">
        Cumpleaños registrado: {datos.dia}/{datos.mes}. Para corregirlo, contacta al restaurante.
      </p>}
      {datos && !datos.mes && <>
        <p className="ayuda">Si quieres recibir el beneficio, registra el día y el mes de tu cumpleaños.</p>
        <form className="formulario-clave" onSubmit={guardar}>
          <label>Día<input name="dia" type="number" min="1" max="31" required /></label>
          <label>Mes<input name="mes" type="number" min="1" max="12" required /></label>
          <button className="boton-primario" type="submit" disabled={ocupado}>Guardar cumpleaños</button>
        </form>
      </>}
    </section>
  )

  if (destacada) {
    const cuponActivo = datos?.cupon?.estado === 'disponible'
    const dorada = datos?.puede_reclamar || cuponActivo
    return (
      <section className={`tarjeta ${dorada ? 'cumpleanios-dorado' : 'cumpleanios-bloqueado'}`}>
        <div className="cabecera-seccion">
          <h2>{dorada ? '¡Feliz cumpleaños!' : 'Premio de cumpleaños'}</h2>
          <span className="chip">0 puntos</span>
        </div>
        {(datos?.cupon?.nombre || datos?.promocion) && <p>{datos.cupon?.nombre || datos.promocion}</p>}
        {error && <p className="mensaje-error" role="alert">{error}</p>}
        {!dorada && datos && <p className="ayuda">{mensajeCumple(datos)}</p>}
        {datos?.puede_reclamar && <button type="button" className="boton-primario" disabled={ocupado}
          onClick={() => ejecutar('post', `${ruta}/cupon`)}>Reclamar mi cupón</button>}
        {cuponActivo && <button type="button" className="boton-primario" onClick={alReclamar}>Ver mi cupón</button>}
      </section>
    )
  }

  return (
    <section className="tarjeta">
      <h2>Cupón de cumpleaños</h2>
      {error && <p className="mensaje-error" role="alert">{error}</p>}
      {datos?.mes && <p className="ayuda">Cumpleaños registrado: {datos.dia}/{datos.mes}.</p>}
      {datos && !datos.cupon && <p className="ayuda">
        {datos.puede_reclamar ? 'Tu premio ya está disponible en Promociones.' : mensajeCumple(datos)}
      </p>}
      {datos?.cupon && <div className="fila">
        <div>
          <strong>{datos.cupon.nombre}</strong>
          {datos.cupon.descripcion && <span>{datos.cupon.descripcion}</span>}
          <span>0 puntos · Válido el {dia.format(new Date(datos.cupon.valido_el))}</span>
          {datos.cupon.codigo && <small>Muestra este código en el restaurante para canjearlo.</small>}
        </div>
        <b>{datos.cupon.codigo ?? datos.cupon.estado}</b>
      </div>}
    </section>
  )
}
