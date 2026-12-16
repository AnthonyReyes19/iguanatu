
import { useEffect, useRef, useState } from 'react'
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

  return (
    <span className={`admin-nivel admin-nivel-${nivel.clase}`}>
      {nivel.nombre}
    </span>
  )
}

export function MarcoAdmin({ activo, navegar, cerrar, children }) {
  const contenido = useRef(null)
  const derecha = useRef(null)
  const menu = useRef(null)

  const titulo =
    modulos.find(([id]) => id === activo)?.[1] || 'IguanaTu'

  // Reiniciar el desplazamiento al cambiar de módulo
  useEffect(() => {
    contenido.current?.scrollTo({ top: 0 })
    derecha.current?.scrollTo({ top: 0 })
  }, [activo])

  // Mover el indicador al botón seleccionado
  useEffect(() => {
    const nav = menu.current
    if (!nav) return

    const actualizarIndicador = () => {
      const activoElemento = nav.querySelector('.admin-menu-activo')
      if (!activoElemento) return

      const navRect = nav.getBoundingClientRect()
      const botonRect = activoElemento.getBoundingClientRect()

      const posicion = botonRect.top - navRect.top

      nav.style.setProperty('--indicador-y', `${posicion}px`)
      nav.style.setProperty('--indicador-alto', `${botonRect.height}px`)
    }

    actualizarIndicador()

    window.addEventListener('resize', actualizarIndicador)

    return () => {
      window.removeEventListener('resize', actualizarIndicador)
    }
  }, [activo])

  return (
    <div className="admin-marco">
     <aside className="admin-lateral">

        <button
          type="button"
          className="admin-marca"
          onClick={() => navegar('inicio')}
        >
          <img src="/logoiguanatu.png" alt="" />

          <span>
            <strong>IguanaTu</strong>
            <small>Administración</small>
          </span>
        </button>

        <nav
          ref={menu}
          className="admin-menu"
          aria-label="Módulos del sistema"
        >
        
 {modulos.map(([id, nombre, icono]) => (
  <button
    type="button"
    key={id}
    title={nombre}
    className={activo === id ? 'admin-menu-activo' : ''}
    aria-current={activo === id ? 'page' : undefined}
    onClick={() => navegar(id)}
  >
    <span className="admin-menu-icono" aria-hidden="true">
      {icono}
    </span>

    <span className="admin-menu-texto">
      {nombre}
    </span>
  </button>
))}
        </nav>

        <label className="admin-menu-movil">
          Módulo

          <select
            value={activo}
            onChange={e => navegar(e.target.value)}
          >
            {modulos.map(([id, nombre]) => (
              <option key={id} value={id}>
                {nombre}
              </option>
            ))}
          </select>
        </label>

      </aside>

      <div className="admin-derecha" ref={derecha}>

        <header className="admin-topbar">
          <h1>{titulo}</h1>

          <div className="admin-sesion">
            <span>Administrador</span>

            <button type="button" onClick={cerrar}>
              Cerrar sesión
            </button>
          </div>
        </header>

        <main
          className="admin-contenido"
          ref={contenido}
          id="contenido-administrativo"
        >
          <div key={activo} className="admin-modulo-transicion">
            {children}
          </div>
        </main>

      </div>
    </div>
  )
}


export function InicioAdmin({ navegar }) {
  const accesos = [
    [
      'consumo-periodo',
      'Importar reporte',
      'Revisar y acreditar el consumo del facturador.',
      '▤'
    ],
    [
      'clientes',
      'Directorio de clientes',
      'Consultar perfiles, niveles y puntos.',
      '♧'
    ],
    [
      'fidelizacion',
      'Promociones y canjes',
      'Administrar recompensas y validar cupones.',
      '✦'
    ],
    [
      'cuentas',
      'Cuentas PWA',
      'Gestionar invitaciones, correos y cumpleaños.',
      '◎'
    ],
  ]

  return (
    <section className="admin-inicio">

      <div className="admin-inicio-cabecera">
        <div>
          <h2>Gestiona la fidelización de IguanaTu</h2>
          <p>
            Accede a las operaciones del restaurante desde un mismo lugar.
          </p>
        </div>

        <img src="/logoiguanatu.png" alt="IguanaTu" />
      </div>

      <section className="admin-acciones-rapidas">
        <h3>Acciones rápidas</h3>

        <div className="admin-accesos">
          {accesos.map(([id, titulo, descripcion, icono], i) => (
            <button
              type="button"
              key={id}
              className={`admin-acceso admin-acceso-${i + 1}`}
              onClick={() => navegar(id)}
            >
              <span className="admin-acceso-icono" aria-hidden="true">
                {icono}
              </span>

              <strong>{titulo}</strong>

              <span className="admin-acceso-descripcion">
                {descripcion}
              </span>

              <span className="admin-acceso-flecha" aria-hidden="true">
                →
              </span>
            </button>
          ))}
        </div>
      </section>

    </section>
  )
}

