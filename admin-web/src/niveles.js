// Representación visual, nunca autorización ni cálculo de recompensas.
const niveles = {
  basico: 'Básico',
  bronce: 'Bronce',
  plata: 'Plata',
  oro: 'Oro',
  diamante: 'Diamante',
}

export function presentarNivel(valor) {
  const texto = typeof valor === 'string' ? valor.trim() : ''
  const clave = texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  return Object.hasOwn(niveles, clave)
    ? { nombre: niveles[clave], clase: clave }
    : { nombre: texto || 'No disponible', clase: 'neutral' }
}
