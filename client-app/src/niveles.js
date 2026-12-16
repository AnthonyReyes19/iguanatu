// El nivel llega de la API: no se calcula a partir del saldo disponible.
const niveles = Object.freeze({
  basico: { nombre: 'Básico', clase: 'basico', emblema: '✦' },
  bronce: { nombre: 'Bronce', clase: 'bronce', emblema: '◆' },
  plata: { nombre: 'Plata', clase: 'plata', emblema: '✧' },
  oro: { nombre: 'Oro', clase: 'oro', emblema: '★' },
  diamante: { nombre: 'Diamante', clase: 'diamante', emblema: '◇' },
})

export function presentarNivel(valor) {
  const texto = typeof valor === 'string' ? valor.trim() : ''
  const clave = texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  return Object.hasOwn(niveles, clave) ? niveles[clave] : { nombre: texto || 'No disponible', clase: 'neutral', emblema: '•' }
}

export function etiquetaMovimiento(tipo) {
  switch (tipo) {
    case 'acumulacion_periodo': return 'Puntos por consumo del período'
    case 'acumulacion': return 'Puntos por compra registrada'
    case 'canje': return 'Canje de promoción'
    case 'ajuste': return 'Ajuste de puntos'
    default: return 'Movimiento de puntos'
  }
}
