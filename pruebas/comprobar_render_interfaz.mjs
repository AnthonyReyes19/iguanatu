import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const raiz = resolve(dirname(fileURLToPath(import.meta.url)), '..')
async function conReact(proyecto, ejecutar) {
  const carpeta = resolve(raiz, proyecto)
  const require = createRequire(resolve(carpeta, 'package.json'))
  const { createServer } = await import(pathToFileURL(require.resolve('vite')).href)
  const React = require('react')
  const { renderToStaticMarkup } = require('react-dom/server')
  const servidor = await createServer({
    root: carpeta,
    configFile: false,
    server: { middlewareMode: true, watch: null, ws: false },
    appType: 'custom',
    esbuild: { jsx: 'automatic' },
  })
  try {
    const cargar = (ruta) => servidor.ssrLoadModule(ruta)
    const render = (Componente, props, ...hijos) => renderToStaticMarkup(React.createElement(Componente, props, ...hijos))
    await ejecutar({ cargar, render, React })
  } finally {
    await servidor.close()
  }
}
test('Tarjeta: cinco niveles y saldo independiente del nivel histórico', async () => {
  await conReact('client-app', async ({cargar,render}) => {
    const {default: Tarjeta} = await cargar('/src/TarjetaNivel.jsx')
    for (const [nivel, clase] of [['Basico','basico'],['Bronce','bronce'],['Plata','plata'],['Oro','oro'],['Diamante','diamante']]) {
      const resultado = render(Tarjeta,{perfil:{nivel_fidelizacion:nivel,puntos_acumulados:0,puntos_historicos:1000}})
      assert.match(resultado,new RegExp(`nivel-${clase}`))
      assert.match(resultado, /saldo-valor">0 /)
      assert.match(resultado, /1000<\/strong> puntos ganados históricamente/)
    }
    assert.match(render(Tarjeta,{perfil:{}}),/No disponible/)
  })
})
test('Admin: menú conserva ocho módulos, POS e historial incluidos', async () => {
  await conReact('admin-web', async ({cargar,render,React}) => {
    const {MarcoAdmin, InicioAdmin, NivelCliente} = await cargar('/src/InterfazAdmin.jsx')
    const contenido = React.createElement(InicioAdmin,{navegar:()=>{}})
    const html = render(MarcoAdmin,{activo:'consumo-periodo',navegar:()=>{},cerrar:()=>{}},contenido)
    for (const texto of ['Inicio','Consumo por período','Directorio de clientes','Promociones y canjes','Cuentas PWA','IA predictiva','Historial de ventas','Punto de venta (POS)']) assert.ok(html.includes(texto))
    assert.ok(html.includes('aria-current="page"'))
    assert.ok(html.includes('admin-menu-movil'))
    assert.ok(html.includes('Importar reporte'))
    assert.match(render(NivelCliente,{valor:'Diamante'}),/admin-nivel-diamante/)
  })
})

test('PWA: activación conserva nombre de usuario requerido y acceso por usuario', async () => {
  await conReact('client-app', async ({cargar,render}) => {
    const anterior = globalThis.window
    try {
      globalThis.window = {location:{hash:'#activar=token-de-ensayo'}}
      const {default: App} = await cargar('/src/App.jsx')
      const activacion = render(App,{})
      assert.match(activacion,/Activa tu cuenta IguanaTu/)
      const campo = activacion.match(/<input[^>]*id="nombre-usuario-activar"[^>]*>/)?.[0] || ''
      assert.match(campo,/required/)
      assert.match(campo,/minLength="3"/i)
      assert.match(campo,/maxLength="30"/i)
      assert.match(activacion,/id="clave-activar"/)
      assert.match(activacion,/id="clave-confirmar"/)
      globalThis.window.location.hash = ''
      const acceso = render(App,{})
      assert.match(acceso,/Cédula, nombre de usuario o correo verificado/)
    } finally {
      if (anterior === undefined) delete globalThis.window
      else globalThis.window = anterior
    }
  })
})
