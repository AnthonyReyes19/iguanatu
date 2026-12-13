import { useState } from 'react'
import axios from 'axios'
import GestionFidelizacion from './GestionFidelizacion'
import './ConsumoPeriodo.css'

const etiquetas = {
  cliente_identificado: 'Cliente identificado',
  cliente_no_registrado: 'Cédula sin coincidencia',
  cliente_archivado: 'Cliente archivado',
  consumidor_final: 'Consumidor final',
  sin_consumo: 'Sin consumo',
  documento_sin_vinculo_m08: 'RUC o pasaporte pendiente de vincular',
  documento_invalido: 'Documento por revisar',
  documento_repetido: 'Documento repetido en el reporte',
  importe_o_cantidad_negativa: 'Importe o cantidad negativa',
  cantidad_por_revisar: 'Cantidad por revisar',
  valor_fuera_de_rango: 'Valor fuera de rango',
  compra_previa_pos: 'Compra previa en POS',
  varios_documentos_cliente: 'Más de un documento para el cliente',
  actualizado: 'Consumo registrado o actualizado',
  ya_registrado: 'Consumo ya registrado',
}
const formatoUSD = new Intl.NumberFormat('es-EC', { style: 'currency', currency: 'USD' })
const dinero = (monto) => formatoUSD.format(Number(monto))
const TAMANO_PAGINA = 20

export default function ConsumoPeriodo({ token, apiUrl, alConfirmar }) {
  const [resultado, setResultado] = useState(null)
  const [estado, setEstado] = useState('todas')
  const [pagina, setPagina] = useState(1)
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState('')
  const [archivoRevisado, setArchivoRevisado] = useState(null)
  const [aceptar, setAceptar] = useState(false)
  const [confirmacion, setConfirmacion] = useState(null)
  const [altas, setAltas] = useState({})

  function limpiar() {
    setResultado(null)
    setArchivoRevisado(null)
    setConfirmacion(null)
    setAceptar(false)
    setAltas({})
    setError('')
  }

  function seleccionarAlta(fila, seleccionada) {
    setAltas((anteriores) => {
      const siguientes = { ...anteriores }
      if (seleccionada) {
        siguientes[fila.fila] = { fila: fila.fila, huella: fila.alta.huella, invitar: false }
      } else {
        delete siguientes[fila.fila]
      }
      return siguientes
    })
  }

  async function revisar(event) {
    event.preventDefault()
    const datos = new FormData(event.currentTarget)
    limpiar()
    setCargando(true)
    try {
      const respuesta = await axios.post(`${apiUrl}/admin/consumo-periodo/vista-previa`, datos, {
        headers: { Authorization: `Bearer ${token}` },
      })
      setEstado('todas')
      setPagina(1)
      setResultado(respuesta.data)
      setArchivoRevisado(datos)
    } catch (err) {
      const detalle = err.response?.data?.detail
      setError(typeof detalle === 'string' ? detalle : 'Comprueba el archivo, las fechas y la conexión al servidor.')
    } finally {
      setCargando(false)
    }
  }

  async function confirmar(event) {
    event.preventDefault()
    const datos = new FormData()
    for (const [campo, valor] of archivoRevisado.entries()) datos.append(campo, valor)
    datos.set('huella', resultado.huella)
    datos.set('aceptar_regla', String(aceptar))
    datos.set('altas', JSON.stringify(Object.values(altas)))
    setError('')
    setCargando(true)
    try {
      const respuesta = await axios.post(`${apiUrl}/admin/consumo-periodo/confirmar`, datos, {
        headers: { Authorization: `Bearer ${token}` },
      })
      setConfirmacion(respuesta.data)
      setAltas({})
      if (respuesta.data.perfiles_creados || respuesta.data.estados?.actualizado) alConfirmar?.()
    } catch (err) {
      const detalle = err.response?.data?.detail
      setError(typeof detalle === 'string' ? detalle : 'No se pudo confirmar el consumo.')
    } finally {
      setAceptar(false)
      setCargando(false)
    }
  }

  const conciliacion = resultado?.conciliacion
  const diferencias = Object.entries(conciliacion?.diferencias_filas_menos_pie ?? {})
  const filas = resultado?.filas.filter((fila) => {
    if (estado === 'todas') return fila.estado !== 'sin_consumo'
    if (estado === 'altas') return Boolean(fila.alta)
    return fila.estado === estado
  }) ?? []
  const cantidadAltas = resultado?.filas.filter((fila) => fila.alta).length ?? 0
  const paginas = Math.max(1, Math.ceil(filas.length / TAMANO_PAGINA))
  const visibles = filas.slice((pagina - 1) * TAMANO_PAGINA, pagina * TAMANO_PAGINA)

  return (
    <section className="consumo-periodo" aria-label="Vista previa de consumo por período">
      <div className="consumo-tarjeta">
        <h2>Revisar reporte de ventas</h2>
        <p>Carga «Ventas por Cliente» y escribe el intervalo que elegiste en el facturador.</p>
        <form onSubmit={revisar} onChange={limpiar}>
          <fieldset disabled={cargando}>
            <label className="consumo-archivo">Archivo de ventas
              <input type="file" name="archivo" accept=".xls,.xlsx" required />
            </label>
            <label>Desde<input type="date" name="desde" required /></label>
            <label>Hasta<input type="date" name="hasta" required /></label>
            <label>Hoja de Excel (opcional)<input name="hoja" maxLength={128} placeholder="Ej. Sheet0" /></label>
            <label>Fila de encabezados<input type="number" name="cabecera" min={1} max={25000} defaultValue={1} required /></label>
            <button type="submit">{cargando ? 'Revisando…' : 'Revisar archivo'}</button>
          </fieldset>
        </form>
        {error && !resultado && <p role="alert" className="consumo-incidencia">{error}</p>}
      </div>
      {resultado && (
        <div className="consumo-tarjeta">
          <h2>Resultado de la revisión</h2>
          <p>Período declarado del {resultado.periodo_declarado.desde} al {resultado.periodo_declarado.hasta}.</p>
          <dl className="consumo-metricas">
            <div><dt>Filas del reporte</dt><dd>{conciliacion.conteos.filas_clientes}</dd></div>
            <div><dt>Filas con consumo</dt><dd>{conciliacion.conteos.filas_con_ventas ?? 0}</dd></div>
            <div><dt>Total del reporte</dt><dd>{dinero(conciliacion.sumas_de_filas.Total ?? 0)}</dd></div>
            <div><dt>Consumo de clientes identificados</dt><dd>{dinero(resultado.total_clientes_identificados)}</dd></div>
          </dl>
          {resultado.confirmable && !confirmacion ? (
            <form onSubmit={confirmar} className="consumo-confirmar">
              {cantidadAltas > 0 && (
                <p>Para dar de alta clientes, localiza su fila en el reporte y marca la identidad y autorización comprobadas. Filas autorizadas ({Object.keys(altas).length}).</p>
              )}
              <label><span><input type="checkbox" checked={aceptar} onChange={(e) => setAceptar(e.target.checked)} disabled={cargando} /> Confirmo que el reporte cubre todas las ventas de IguanaTu desde el día 1 y acepto usar su columna Total como base de puntos.</span></label>
              <button type="submit" disabled={cargando || !aceptar}>Confirmar consumo y acreditar puntos</button>
            </form>
          ) : !resultado.confirmable && <p className="consumo-incidencia">Para confirmar, usa un corte del mismo mes desde el día 1 y comprueba el total y el número de filas.</p>}
          {error && <p role="alert" className="consumo-incidencia">{error}</p>}
          {confirmacion && <div className="consumo-resultado" role="status">
            <strong>Lote {confirmacion.lote_id} · {confirmacion.puntos_acreditados} puntos acreditados</strong>
            <p>Perfiles creados ({confirmacion.perfiles_creados ?? 0}) · RUC vinculados ({confirmacion.ruc_vinculados ?? 0}) · Invitaciones programadas ({confirmacion.invitaciones_programadas ?? 0})</p>
            <ul>{Object.entries(confirmacion.estados).map(([clave, cantidad]) =>
              <li key={clave}>{etiquetas[clave]}: {cantidad}</li>)}</ul>
          </div>}
          {diferencias.length > 0 && <p className="consumo-incidencia">
            Diferencias entre el detalle y el pie del reporte ({diferencias.map(([campo, monto]) =>
              `${campo} ${campo === 'registros' || campo === 'Cantidad' ? monto : dinero(monto)}`).join(', ')}).
          </p>}
          <label className="consumo-filtro">
            Filtrar filas
            <select value={estado} onChange={(e) => { setEstado(e.target.value); setPagina(1) }}>
              <option value="todas">Consumos e incidencias</option>
              {cantidadAltas > 0 && <option value="altas">Filas aptas para alta ({cantidadAltas})</option>}
              {Object.entries(resultado.estados).map(([clave, cantidad]) => (
                <option key={clave} value={clave}>{etiquetas[clave]} ({cantidad})</option>
              ))}
            </select>
          </label>
          {filas.length ? <>
            <div className="consumo-tabla">
              <table>
                <thead><tr><th>Fila</th><th>Documento</th><th>Cantidad informada</th><th>Total</th><th>Estado</th></tr></thead>
                <tbody>{visibles.map((fila) => (
                  <tr key={fila.fila}>
                    <td>{fila.fila}</td>
                    <td>{fila.tipo_documento ?? '—'}{fila.terminacion ? ` ••••${fila.terminacion}` : ''}</td>
                    <td>{fila.cantidad_informada ?? '—'}</td>
                    <td>{dinero(fila.total)}</td>
                    <td>
                      {etiquetas[fila.estado]}
                      {fila.alta && !confirmacion && <>
                        {fila.tipo_documento === 'RUC' && <p>Cédula ••••{fila.alta.cedula_terminacion} en la fila {fila.alta.fila_cedula}</p>}
                        <label><span>
                          <input type="checkbox" checked={Boolean(altas[fila.fila])} disabled={cargando}
                            onChange={(e) => seleccionarAlta(fila, e.target.checked)} />
                          {' '}Comprobé la identidad y la autorización para el alta
                        </span></label>
                        {fila.alta.permite_invitacion && altas[fila.fila] && (
                          <label><span>
                            <input type="checkbox" checked={altas[fila.fila].invitar} disabled={cargando}
                              onChange={(e) => setAltas({
                                ...altas, [fila.fila]: { ...altas[fila.fila], invitar: e.target.checked },
                              })} />
                            {' '}Verifiqué el correo del Excel y autorizo la invitación
                          </span></label>
                        )}
                      </>}
                    </td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <div className="consumo-paginacion">
              <button type="button" disabled={pagina === 1} onClick={() => setPagina(pagina - 1)}>Anterior</button>
              <span>Página {pagina} de {paginas}</span>
              <button type="button" disabled={pagina === paginas} onClick={() => setPagina(pagina + 1)}>Siguiente</button>
            </div>
          </> : <p>El filtro seleccionado no contiene filas.</p>}
        </div>
      )}
      <GestionFidelizacion token={token} apiUrl={apiUrl} />
    </section>
  )
}
