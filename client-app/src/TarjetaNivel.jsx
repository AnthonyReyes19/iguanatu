import { presentarNivel } from './niveles.js'

export default function TarjetaNivel({ perfil }) {
  const nivel = presentarNivel(perfil?.nivel_fidelizacion)
  return (
    <section className={`tarjeta-saldo nivel-${nivel.clase}`} aria-label="Saldo y nivel de fidelización">
      <div className="saldo-contenido">
        <p className="saldo-etiqueta">Puntos disponibles</p>
        <div className="saldo-valor">{perfil?.puntos_acumulados ?? '—'} <span>pts</span></div>
        <div className="saldo-informacion">
          <span className="nivel-insignia"><span aria-hidden="true">{nivel.emblema}</span> Nivel {nivel.nombre}</span>
          <span className="saldo-historico"><strong>{perfil?.puntos_historicos ?? '—'}</strong> puntos ganados históricamente</span>
        </div>
      </div>
      <div className="saldo-ilustracion" aria-hidden="true">{nivel.emblema}</div>
    </section>
  )
}
