import { test } from 'node:test'
import assert from 'node:assert/strict'
import { presentarNivel as cliente, etiquetaMovimiento } from '../client-app/src/niveles.js'
import { presentarNivel as admin } from '../admin-web/src/niveles.js'

for (const [valor, clase, nombre] of [
  ['Basico', 'basico', 'Básico'],
  ['Básico', 'basico', 'Básico'],
  ['Bronce', 'bronce', 'Bronce'],
  ['Plata', 'plata', 'Plata'],
  ['Oro', 'oro', 'Oro'],
  ['Diamante', 'diamante', 'Diamante'],
]) {
  test(`Nivel ${valor}, consistente en los dos sistemas`, () => {
    for (const mostrar of [cliente, admin]) {
      assert.equal(mostrar(valor).clase, clase)
      assert.equal(mostrar(valor).nombre, nombre)
    }
  })
}
test('Nivel no informado o desconocido: no inventa categoría', () => {
  for (const mostrar of [cliente, admin]) {
    for (const valor of [null, undefined, '', 'constructor', 'Futuro']) assert.equal(mostrar(valor).clase, 'neutral')
    assert.equal(mostrar(null).nombre, 'No disponible')
  }
})
test('Las etiquetas distinguen puntos por período y compra', () => {
  assert.equal(etiquetaMovimiento('acumulacion_periodo'), 'Puntos por consumo del período')
  assert.equal(etiquetaMovimiento('acumulacion'), 'Puntos por compra registrada')
})
test('Canje, ajuste y movimiento no identificado', () => {
  assert.equal(etiquetaMovimiento('canje'), 'Canje de promoción')
  assert.equal(etiquetaMovimiento('ajuste'), 'Ajuste de puntos')
  assert.equal(etiquetaMovimiento('otro'), 'Movimiento de puntos')
})
