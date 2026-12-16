import { useEffect, useRef } from 'react'
import { presentarNivel } from './niveles.js'

const modulos = [
  ['inicio', 'Inicio', '⌂'],
  ['consumo-periodo', 'Consumo por período', '▤'],
  ['clientes', 'Directorio de clientes', '♧'],
  ['fidelizacion', 'Promociones y canjes', '✦'],
  ['cuentas', 'Cuentas PWA', '◎'],
  ['ia', 'IA predictiva', '◈'],
  ['historial', 'Historial de ventas', '≡'],
  ['pos', 'Punto de venta (POS)', '▦'],
]

export function NivelCliente({ valor }) {
  const nivel = presentarNivel(valor)
  return <span className={`admin-nivel admin-nivel-${nivel.clase}`}>{nivel.nombre}</span>
}

export function MarcoAdmin({ activo, navegar, cerrar, children }) {
  const contenido = useRef(null)
  const derecha = useRef(null)
  const titulo = modulos.find(([id]) => id === activo)?.[1] || 'IguanaTu'
  useEffect(() => {
    contenido.current?.scrollTo({ top: 0 })
    derecha.current?.scrollTo({ top: 0 })
  }, [activo])
  return (
    <div className="admin-marco">
      <aside className="admin-lateral">
        <button type="button" className="admin-marca" onClick={() => navegar('inicio')}>
          <img src="/logoiguanatu.png" alt="" />
          <span><strong>IguanaTu</strong><small>Administración</small></span>
        </button>
        <nav className="admin-menu" aria-label="Módulos del sistema">
          {modulos.map(([id, nombre, icono]) => (
            <button type="button" key={id} className={activo === id ? 'admin-menu-activo' : ''}
              aria-current={activo === id ? 'page' : undefined} onClick={() => navegar(id)}>
              <span aria-hidden="true">{icono}</span>{nombre}
            </button>
          ))}
        </nav>
        <label className="admin-menu-movil">Módulo
          <select value={activo} onChange={e => navegar(e.target.value)}>
            {modulos.map(([id, nombre]) => <option key={id} value={id}>{nombre}</option>)}
          </select>
        </label>
      </aside>
      <div className="admin-derecha" ref={derecha}>
        <header className="admin-topbar">
          <h1>{titulo}</h1>
          <div className="admin-sesion"><span>Administrador</span><button type="button" onClick={cerrar}>Cerrar sesión</button></div>
        </header>
        <main className="admin-contenido" ref={contenido} id="contenido-administrativo">{children}</main>
      </div>
    </div>
  )
}

export function InicioAdmin({ navegar }) {
  const accesos = [
    ['consumo-periodo', 'Importar reporte', 'Revisar y acreditar el consumo informado por el facturador.'],
    ['clientes', 'Directorio de clientes', 'Consultar perfiles, niveles y saldos.'],
    ['fidelizacion', 'Promociones y canjes', 'Configurar recompensas y validar códigos.'],
    ['cuentas', 'Cuentas PWA', 'Administrar invitaciones, correos y cumpleaños.'],
  ]
  return <section className="admin-inicio">
    <div className="admin-inicio-cabecera">
      <div><h2>Gestiona la fidelización de IguanaTu</h2><p>Accede a las operaciones del restaurante desde un mismo lugar.</p></div>
      <img src="/logoiguanatu.png" alt="IguanaTu" />
    </div>
    <div className="admin-accesos">
      {accesos.map(([id, titulo, descripcion]) => <button type="button" key={id} onClick={() => navegar(id)}>
        <strong>{titulo}</strong><span>{descripcion}</span><span className="admin-acceso-accion">Abrir módulo →</span>
      </button>)}
    </div>
  </section>
}
