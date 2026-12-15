import { Fragment, useState, useEffect } from 'react'
import axios from 'axios'
import ConsumoPeriodo from './ConsumoPeriodo'
import { CampanaCumpleanios, FrecuenciasPromociones, ValidarCupones } from './CampanaCupones'
import { CorregirCumpleanios, CumpleEnMostrador } from './CumpleaniosCliente'

// La validacion del navegador da respuesta inmediata; FastAPI vuelve a validarlo.
function cedulaGuayasValida(c) {
  if (!/^09[0-5][0-9]{7}$/.test(c)) return false
  const factores = [2, 1, 2, 1, 2, 1, 2, 1, 2]
  const suma = factores.reduce((total, factor, i) => {
    const producto = Number(c[i]) * factor
    return total + (producto > 9 ? producto - 9 : producto)
  }, 0)
  return (10 - suma % 10) % 10 === Number(c[9])
}

function App() {
  // === ESTADOS DE AUTENTICACIÓN ===
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [token, setToken] = useState(null)
  const [error, setError] = useState('')
  
  // === ESTADOS DE DATOS ===
  const [clientes, setClientes] = useState([])
  const [datosIa, setDatosIa] = useState([])
  const [refreshCount, setRefreshCount] = useState(0)
  const [historialVentas, setHistorialVentas] = useState([])
  const [totalVentas, setTotalVentas] = useState(0)
  const [totalPaginasVentas, setTotalPaginasVentas] = useState(1)
  const [paginaVentas, setPaginaVentas] = useState(1)
  const [buscarVentas, setBuscarVentas] = useState('')
  const [cargandoVentas, setCargandoVentas] = useState(false)
  const [errorVentas, setErrorVentas] = useState('')
  const [detalleVenta, setDetalleVenta] = useState(null)
  // === MEJORA 04: PROMOCIONES Y CANJES ===
  const [promociones, setPromociones] = useState([])
  const [pestanaCupones, setPestanaCupones] = useState('promociones')
  const [cupones, setCupones] = useState([])
  const [cedulaCanje, setCedulaCanje] = useState('')
  const [promocionCanjeId, setPromocionCanjeId] = useState('')
  const [nombrePromocion, setNombrePromocion] = useState('')
  const [descripcionPromocion, setDescripcionPromocion] = useState('')
  const [costoPromocion, setCostoPromocion] = useState('')
  const [nivelMinimoPromocion, setNivelMinimoPromocion] = useState('Basico')
  const [consultaCanje, setConsultaCanje] = useState(null)
  const [mensajeFidelizacion, setMensajeFidelizacion] = useState('')
  const [procesandoCanje, setProcesandoCanje] = useState(false)
  const [actualizarFidelizacion, setActualizarFidelizacion] = useState(0)


  // === ESTADOS DE NAVEGACIÓN E INTERFAZ ===
  // CAMBIO: Ahora iniciamos en la pantalla de 'inicio'
  const [menuActivo, setMenuActivo] = useState('inicio') 
  const [posTabActiva, setPosTabActiva] = useState('consumo') // 'consumo', 'nuevo_cliente', 'catalogo'
  const [filtroTabla, setFiltroTabla] = useState('')
  const [paginaActual, setPaginaActual] = useState(1)
  const [clienteFichaId, setClienteFichaId] = useState(null)
  const registrosPorPagina = 15 

  // === ESTADOS DE FORMULARIOS ===
  const [cedulaInput, setCedulaInput] = useState('')
  // M07: catalogo y carrito; el monto NO es editable desde el POS.
  const [productos, setProductos] = useState([])
  const [cargandoProductos, setCargandoProductos] = useState(false)
  const [mensajeProductos, setMensajeProductos] = useState('')
  const [carrito, setCarrito] = useState([])
  const [productoSeleccionado, setProductoSeleccionado] = useState('')
  const [cantidadSeleccionada, setCantidadSeleccionada] = useState(1)
  const [procesandoVenta, setProcesandoVenta] = useState(false)
  const [refreshProductos, setRefreshProductos] = useState(0)
  const [productoCodigo, setProductoCodigo] = useState('')
  const [productoNombre, setProductoNombre] = useState('')
  const [productoCategoria, setProductoCategoria] = useState('')
  const [productoDescripcion, setProductoDescripcion] = useState('')
  const [productoPrecio, setProductoPrecio] = useState('')
  const [productoTipo, setProductoTipo] = useState('Comida')
  const [productoPresentacion, setProductoPresentacion] = useState('')
  const [productoAlergenos, setProductoAlergenos] = useState('')
  const [productoTiempo, setProductoTiempo] = useState(0)
  const [editandoProducto, setEditandoProducto] = useState(null)
  const [mensajeCompra, setMensajeCompra] = useState('')

  const [nuevoCedula, setNuevoCedula] = useState('09')
  const [nuevoNombres, setNuevoNombres] = useState('')
  const [nuevoApellidos, setNuevoApellidos] = useState('')
  const [nuevoTelefono, setNuevoTelefono] = useState('')
  const [mensajeCliente, setMensajeCliente] = useState('')
  const [nuevoCorreo, setNuevoCorreo] = useState('')
  const [cuentaCedula, setCuentaCedula] = useState('')
  const [cuentaCorreo, setCuentaCorreo] = useState('')
  const [passwordAdminCorreo, setPasswordAdminCorreo] = useState('')
  const [identidadConfirmada, setIdentidadConfirmada] = useState(false)
  const [motivoCorreo, setMotivoCorreo] = useState('sin_correo')
  const [modoCuenta, setModoCuenta] = useState('crear')
  const [mensajeCuenta, setMensajeCuenta] = useState('')
  const [archivados, setArchivados] = useState([])
  const [cargandoArchivados, setCargandoArchivados] = useState(false)

  // === FUNCIONES DE LÓGICA ===
  const handleLogin = async (e) => {
    e.preventDefault()
    try {
      const response = await axios.post('http://127.0.0.1:8000/auth/login', { username, password })
      const accessToken = response.data.access_token
      // Comprobamos el rol en el SERVIDOR, no con el campo "rol" del formulario.
      const perfil = await axios.get('http://127.0.0.1:8000/auth/me', {
        headers: { Authorization: `Bearer ${accessToken}` }
      })
      if (perfil.data.rol !== 'admin') {
        setError('Esta cuenta no tiene permisos de administrador.')
        return
      }
      setToken(accessToken)
      setError('')
      // Aseguramos que al entrar vaya a inicio
      setMenuActivo('inicio')
    } catch (err) {
      setError(err.response?.status === 403
        ? 'Esta cuenta no tiene permisos de administrador.'
        : 'Credenciales incorrectas o no se pudo comprobar la sesion.')
    }
  }

  const handleCrearCliente = async (e) => {
    e.preventDefault()
    setMensajeCliente('')
    if (!cedulaGuayasValida(nuevoCedula)) {
      setMensajeCliente('❌ Para nuevos clientes: cédula de 10 dígitos, prefijo 09 y verificador ecuatoriano válido.')
      return
    }
    try {
      const r = await axios.post('http://127.0.0.1:8000/clientes', {
        cedula: nuevoCedula, nombres: nuevoNombres, apellidos: nuevoApellidos,
        telefono: nuevoTelefono.trim() || null, correo: nuevoCorreo.trim() || null
      }, { headers: { Authorization: `Bearer ${token}` } })
      const aviso = r.data.estado_envio === 'correo_enviado'
        ? 'Correo de activación enviado.'
        : r.data.estado_envio === 'simulado_en_terminal'
          ? 'Enlace de activación mostrado en la terminal de FastAPI (modo de prueba, NO se envió correo).'
          : 'Cuenta PWA pendiente: añade correo o configura SMTP y reenvía la invitación en Cuentas PWA.'
      setMensajeCliente(`✅ Cliente y cuenta creados. ${aviso}`)
      setNuevoCedula('09'); setNuevoNombres(''); setNuevoApellidos('');
      setNuevoTelefono(''); setNuevoCorreo('')
      setRefreshCount(prev => prev + 1)
    } catch (err) {
      setMensajeCliente('❌ ' + (err.response?.data?.detail || 'No se pudo registrar el cliente.'))
    }
  }

  // MEJORA 06: administración de cuentas con correo VERIFICADO.
  const gestionarCuenta = async (e) => {
    e.preventDefault()
    setMensajeCuenta('')
    if (!/^\d{10}$/.test(cuentaCedula)) return setMensajeCuenta('❌ Ingresa una cédula de 10 dígitos.')
    const config = { headers: { Authorization: `Bearer ${token}` } }
    try {
      let r
      if (modoCuenta === 'correo') {
        if (!cuentaCorreo.trim()) return setMensajeCuenta('❌ Introduce el nuevo correo.')
        if (!identidadConfirmada) return setMensajeCuenta('❌ Debes verificar presencialmente la identidad antes del cambio.')
        r = await axios.put(`http://127.0.0.1:8000/admin/clientes/${cuentaCedula}/correo`,
          { correo: cuentaCorreo.trim(), password_admin: passwordAdminCorreo,
            identidad_verificada: identidadConfirmada, motivo: motivoCorreo }, config)
      } else if (modoCuenta === 'recuperar') {
        r = await axios.post(`http://127.0.0.1:8000/admin/clientes/${cuentaCedula}/enviar-recuperacion`, {}, config)
      } else {
        r = await axios.post(`http://127.0.0.1:8000/admin/clientes/${cuentaCedula}/invitacion`, {}, config)
      }
      setMensajeCuenta(`✅ ${r.data.mensaje}. Estado: ${r.data.estado_envio || 'registrado'}`)
      setCuentaCorreo(''); setPasswordAdminCorreo(''); setIdentidadConfirmada(false)
      setRefreshCount(x => x + 1)
    } catch (err) {
      setMensajeCuenta('❌ ' + (err.response?.data?.detail || 'No se pudo completar la operación.'))
    }
  }

  // Eliminar de vista operativa = archivar (sin borrar compras ni puntos).
  const archivarCliente = async (fila) => {
    if (!window.confirm(`¿ARCHIVAR a ${fila.nombres} ${fila.apellidos} (${fila.cedula})?\n\nSe bloqueará su cuenta y no podrá registrar compras ni canjes. El historial no se borrará.`)) return
    try {
      await axios.delete(`http://127.0.0.1:8000/admin/clientes/${fila.cedula}`, {
        headers: { Authorization: `Bearer ${token}` }
      })
      setRefreshCount(x => x + 1)
      window.alert('Cliente archivado. Puedes restaurarlo desde Cuentas PWA.')
    } catch (err) {
      window.alert('No se pudo archivar: ' + (err.response?.data?.detail || 'Error de conexión'))
    }
  }

  const cargarArchivados = async () => {
    setCargandoArchivados(true)
    try {
      const r = await axios.get('http://127.0.0.1:8000/admin/clientes/archivados', {
        headers: { Authorization: `Bearer ${token}` }
      })
      setArchivados(r.data)
    } catch {
      setMensajeCuenta('❌ No se pudieron consultar los clientes archivados.')
    } finally { setCargandoArchivados(false) }
  }

  const restaurarCliente = async (cedula) => {
    if (!window.confirm(`¿Restaurar el cliente ${cedula}? Su cuenta PWA requerirá nueva activación.`)) return
    try {
      await axios.post(`http://127.0.0.1:8000/admin/clientes/${cedula}/restaurar`, {}, {
        headers: { Authorization: `Bearer ${token}` }
      })
      setArchivados(v => v.filter(x => x.cedula !== cedula))
      setRefreshCount(x => x + 1)
      setMensajeCuenta('✅ Perfil restaurado. Reenvía invitación cuando corresponda.')
    } catch (err) {
      setMensajeCuenta('❌ ' + (err.response?.data?.detail || 'No se pudo restaurar'))
    }
  }


  // Vista previa únicamente. FastAPI calcula y confirma el precio real desde MySQL.
  const carritoDetalles = carrito.map(linea => ({
    ...linea,
    producto: productos.find(p => p.id === linea.producto_id),
  })).filter(linea => linea.producto)
  const totalVistaCentavos = carritoDetalles.reduce(
    (suma, linea) => suma + Math.round(Number(linea.producto.precio) * 100) * linea.cantidad, 0
  )
  const dinero = (cantidad) => `$${Number(cantidad).toFixed(2)}`

  const agregarAlCarrito = () => {
    const id = Number(productoSeleccionado)
    const cantidad = Number(cantidadSeleccionada)
    const producto = productos.find(p => p.id === id && p.activo)
    if (!producto || !Number.isInteger(cantidad) || cantidad < 1 || cantidad > 30) {
      setMensajeCompra('❌ Selecciona un producto activo y una cantidad entre 1 y 30.')
      return
    }
    const actual = carrito.find(item => item.producto_id === id)?.cantidad || 0
    if (actual + cantidad > 30 || carrito.reduce((s, x) => s + x.cantidad, 0) + cantidad > 100) {
      setMensajeCompra('❌ Máximo 30 unidades por producto y 100 unidades por venta.')
      return
    }
    setCarrito(prev => actual
      ? prev.map(item => item.producto_id === id ? { ...item, cantidad: item.cantidad + cantidad } : item)
      : [...prev, { producto_id: id, cantidad }])
    setProductoSeleccionado('')
    setCantidadSeleccionada(1)
    setMensajeCompra('')
  }

  const handleRegistrarCompra = async (e) => {
    e.preventDefault()
    if (procesandoVenta) return
    setMensajeCompra('')
    const clienteEncontrado = clientes.find(c => c.cedula === cedulaInput)
    if (!clienteEncontrado) return setMensajeCompra('❌ No se encontró ningún cliente con esa cédula.')
    if (!carrito.length) return setMensajeCompra('❌ Agrega productos al carrito.')
    if (carritoDetalles.length !== carrito.length || carritoDetalles.some(x => !x.producto.activo)) {
      return setMensajeCompra('❌ Actualiza el catálogo antes de cobrar.')
    }
    setProcesandoVenta(true)
    try {
      const response = await axios.post('http://127.0.0.1:8000/compras-catalogo', {
        cliente_id: clienteEncontrado.id,
        items: carrito.map(({ producto_id, cantidad }) => ({ producto_id, cantidad })),
      }, { headers: { Authorization: `Bearer ${token}` } })
      setMensajeCompra(`✅ Compra #${response.data.id}: ${response.data.detalle}. Total ${dinero(response.data.monto_total)} y +${response.data.puntos_ganados} pts.`)
      setCedulaInput(''); setCarrito([])
      setRefreshCount(prev => prev + 1)
    } catch (err) {
      const detalle = err.response?.data?.detail
      const razon = typeof detalle === 'string' ? detalle : 'No se pudo registrar la venta. Comprueba el catálogo y la conexión.'
      setMensajeCompra('❌ ' + razon)
      setRefreshProductos(x => x + 1)
    } finally {
      setProcesandoVenta(false)
    }
  }

  const consultarProductosVenta = async (id) => {
    if (detalleVenta?.compra_id === id) {
      setDetalleVenta(null)
      return
    }
    try {
      const r = await axios.get(`http://127.0.0.1:8000/compras/${id}/productos`,
        { headers: { Authorization: `Bearer ${token}` } })
      setDetalleVenta(r.data)
    } catch (err) {
      const detalle = err.response?.data?.detail
      setMensajeCompra('❌ ' + (typeof detalle === 'string' ? detalle : 'No se pudo leer el desglose de esa compra.'))
    }
  }

  const limpiarFormularioProducto = () => {
    setEditandoProducto(null)
    setProductoCodigo(''); setProductoNombre(''); setProductoCategoria('')
    setProductoDescripcion(''); setProductoPrecio(''); setProductoTipo('Comida'); setProductoPresentacion(''); setProductoAlergenos(''); setProductoTiempo(0)
  }

  const editarProductoFormulario = (producto) => {
    setEditandoProducto(producto.id)
    setProductoCodigo(producto.codigo)
    setProductoNombre(producto.nombre)
    setProductoCategoria(producto.categoria)
    setProductoDescripcion(producto.descripcion || '')
    setProductoPrecio(String(producto.precio))
    setProductoTipo(producto.tipo_producto || 'Comida')
    setProductoPresentacion(producto.presentacion || '')
    setProductoAlergenos(producto.alergenos || '')
    setProductoTiempo(producto.tiempo_preparacion_min || 0)
    setPosTabActiva('catalogo')
    setMensajeProductos('')
  }

  const guardarProducto = async (e) => {
    e.preventDefault()
    setMensajeProductos('')
    const config = { headers: { Authorization: `Bearer ${token}` } }
    const datos = {
      nombre: productoNombre.trim(), categoria: productoCategoria.trim(),
      descripcion: productoDescripcion.trim(), precio: productoPrecio,
      tipo_producto: productoTipo, presentacion: productoPresentacion.trim(),
      alergenos: productoAlergenos.trim(), tiempo_preparacion_min: Number(productoTiempo),
    }
    try {
      if (editandoProducto) {
        await axios.patch(`http://127.0.0.1:8000/productos/${editandoProducto}`, datos, config)
        setMensajeProductos('✅ Producto actualizado. Las compras anteriores conservan el precio original.')
      } else {
        await axios.post('http://127.0.0.1:8000/productos', {
          ...datos, codigo: productoCodigo.trim().toUpperCase(),
        }, config)
        setMensajeProductos('✅ Producto creado correctamente.')
      }
      limpiarFormularioProducto()
      setRefreshProductos(x => x + 1)
    } catch (err) {
      const detalle = err.response?.data?.detail
      setMensajeProductos('❌ ' + (typeof detalle === 'string' ? detalle : 'Datos inválidos o producto duplicado.'))
    }
  }

  const alternarProducto = async (producto) => {
    if (!window.confirm(`${producto.activo ? 'Desactivar' : 'Activar'} ${producto.nombre}? Las ventas anteriores no se borrarán.`)) return
    try {
      await axios.patch(`http://127.0.0.1:8000/productos/${producto.id}`,
        { activo: !producto.activo }, { headers: { Authorization: `Bearer ${token}` } })
      setRefreshProductos(x => x + 1)
      setCarrito(prev => prev.filter(item => item.producto_id !== producto.id))
      setMensajeProductos('✅ Estado actualizado.')
    } catch (err) {
      const detalle = err.response?.data?.detail
      setMensajeProductos('❌ ' + (typeof detalle === 'string' ? detalle : 'No se pudo actualizar el producto.'))
    }
  }

  // El catalogo se obtiene por separado; un fallo de IA no impide usar POS.
  useEffect(() => {
    if (!token) return
    let activo = true
    const cargar = async () => {
      setCargandoProductos(true)
      try {
        const r = await axios.get('http://127.0.0.1:8000/productos?incluir_inactivos=true',
          { headers: { Authorization: `Bearer ${token}` } })
        if (activo) setProductos(r.data)
      } catch {
        if (activo) setMensajeProductos('❌ No se pudo cargar el catálogo de productos. Comprueba la migración SQL.')
      } finally { if (activo) setCargandoProductos(false) }
    }
    cargar()
    return () => { activo = false }
  }, [token, refreshProductos])

  // === CARGA DE DATOS ===
useEffect(() => {
    if (!token) return
    let componenteActivo = true
    
    const fetchData = async () => {
      try {
        const resClientes = await axios.get('http://127.0.0.1:8000/clientes', {
          headers: { Authorization: `Bearer ${token}` }
        })
        if (componenteActivo) setClientes(resClientes.data)
        const resIa = await axios.get('http://127.0.0.1:8000/analisis-riesgo', {
          headers: { Authorization: `Bearer ${token}` }
        })
        if (componenteActivo) setDatosIa(resIa.data) 
        
      } catch (err) {
        console.error("Error cargando datos", err)
      }
    }
    
    fetchData()
    return () => { componenteActivo = false }
  }, [token, refreshCount])

  // Historial paginado: el servidor busca sobre TODAS las compras de MySQL.
  // Solo se consulta al abrir esta vista, no al entrar en otros módulos.
  useEffect(() => {
    if (!token || menuActivo !== 'historial') return
    let activo = true
    const temporizador = setTimeout(async () => {
      setCargandoVentas(true)
      setErrorVentas('')
      try {
        const respuesta = await axios.get('http://127.0.0.1:8000/compras-historial', {
          params: { pagina: paginaVentas, limite: 15, buscar: buscarVentas },
          headers: { Authorization: `Bearer ${token}` },
        })
        if (activo) {
          setHistorialVentas(respuesta.data.registros)
          setTotalVentas(respuesta.data.total)
          setTotalPaginasVentas(respuesta.data.total_paginas)
        }
      } catch (err) {
        if (activo) setErrorVentas(err.response?.data?.detail || 'No se pudo cargar el historial.')
      } finally {
        if (activo) setCargandoVentas(false)
      }
    }, 250)
    return () => { activo = false; clearTimeout(temporizador) }
  }, [token, menuActivo, paginaVentas, buscarVentas, refreshCount])

  // Promociones y cupones: se consultan cuando se abre el modulo.
  useEffect(() => {
    if (!token || menuActivo !== 'fidelizacion') return
    let activo = true
    const headers = { Authorization: `Bearer ${token}` }
    Promise.all([
      axios.get('http://127.0.0.1:8000/promociones', { headers }),
      axios.get('http://127.0.0.1:8000/cupones', { headers }),
    ]).then(([rPromociones, rCupones]) => {
      if (!activo) return
      setPromociones(rPromociones.data)
      setCupones(rCupones.data)
    }).catch(err => {
      if (activo) setMensajeFidelizacion('❌ ' + (err.response?.data?.detail || 'No se pudieron cargar las promociones.'))
    })
    return () => { activo = false }
  }, [token, menuActivo, actualizarFidelizacion])

  // Consulta por cédula: el servidor decide disponibilidad, nivel y puntos.
  useEffect(() => {
    if (!token || menuActivo !== 'fidelizacion' || !/^\d{10}$/.test(cedulaCanje)) return
    let activo = true
    const tarea = setTimeout(async () => {
      try {
        const res = await axios.get(`http://127.0.0.1:8000/promociones/para-cliente/${cedulaCanje}`, { headers: { Authorization: `Bearer ${token}` } })
        if (activo) setConsultaCanje(res.data)
      } catch {
        if (activo) setConsultaCanje(null)
      }
    }, 250)
    return () => { activo = false; clearTimeout(tarea) }
  }, [token, menuActivo, cedulaCanje, actualizarFidelizacion, refreshCount])

  const registrarPromocion = async (evento) => {
    evento.preventDefault()
    setMensajeFidelizacion('')
    try {
      await axios.post('http://127.0.0.1:8000/promociones', {
        nombre: nombrePromocion.trim(), descripcion: descripcionPromocion.trim(),
        costo_puntos: Number(costoPromocion), nivel_minimo: nivelMinimoPromocion,
      }, { headers: { Authorization: `Bearer ${token}` } })
      setNombrePromocion(''); setDescripcionPromocion(''); setCostoPromocion(''); setNivelMinimoPromocion('Basico')
      setMensajeFidelizacion('✅ Promoción registrada correctamente.')
      setActualizarFidelizacion(x => x + 1)
    } catch (err) {
      setMensajeFidelizacion('❌ ' + (err.response?.data?.detail || 'No se pudo registrar la promoción.'))
    }
  }

  const cambiarPromocion = async (promocion) => {
    setMensajeFidelizacion('')
    try {
      await axios.patch(`http://127.0.0.1:8000/promociones/${promocion.id}/estado`, { activa: !promocion.activa }, {
        headers: { Authorization: `Bearer ${token}` },
      })
      setActualizarFidelizacion(x => x + 1)
    } catch (err) {
      setMensajeFidelizacion('❌ ' + (err.response?.data?.detail || 'No se pudo cambiar el estado.'))
    }
  }

  const realizarCanje = async (evento) => {
    evento.preventDefault()
    if (procesandoCanje) return
    setMensajeFidelizacion('')
    const cliente = clientes.find(c => c.cedula === cedulaCanje.trim())
    const promocion = promociones.find(p => p.id === Number(promocionCanjeId))
    if (!cliente) return setMensajeFidelizacion('❌ Busca una cédula registrada.')
    if (!promocion?.activa) return setMensajeFidelizacion('❌ Selecciona una promoción activa.')
    if (consultaCanje && !consultaCanje.promociones.some(p => p.id === promocion.id && p.puede_canjear)) {
      return setMensajeFidelizacion('❌ Esta promoción no está disponible para el nivel y saldo del cliente.')
    }
    const pendiente = consultaCanje?.promociones.find(p => p.id === promocion.id)?.cupon_pendiente_id
    if (!pendiente && cliente.puntos_acumulados < promocion.costo_puntos) {
      return setMensajeFidelizacion('❌ El cliente no tiene puntos suficientes.')
    }
    const pregunta = pendiente ? '¿Consultar el cupón pendiente de este cliente?' : `¿Canjear ${promocion.costo_puntos} puntos de ${cliente.nombres} por ${promocion.nombre}?`
    if (!window.confirm(pregunta)) return
    setProcesandoCanje(true)
    try {
      const respuesta = await axios.post('http://127.0.0.1:8000/canjes', {
        cliente_id: cliente.id, promocion_id: promocion.id,
      }, { headers: { Authorization: `Bearer ${token}` } })
      const { codigo, cupon_id, saldo_actual, emitido } = respuesta.data
      const valor = codigo ? ` · Código ${codigo}` : ''
      const operacion = emitido === false ? 'pendiente' : 'emitido'
      setMensajeFidelizacion(`✅ Cupón #${cupon_id} ${operacion}${valor}. Saldo: ${saldo_actual} puntos.`)
      setCedulaCanje(''); setPromocionCanjeId(''); setConsultaCanje(null)
      setRefreshCount(x => x + 1)
      setActualizarFidelizacion(x => x + 1)
    } catch (err) {
      setMensajeFidelizacion('❌ ' + (err.response?.data?.detail || 'No se pudo completar el canje.'))
    } finally {
      setProcesandoCanje(false)
    }
  }

  const marcarCuponUsado = async (cupon) => {
    if (!window.confirm(`¿Marcar el cupón #${cupon.id} como utilizado? No se descontarán puntos otra vez.`)) return
    setMensajeFidelizacion('')
    try {
      await axios.post(`http://127.0.0.1:8000/cupones/${cupon.id}/usar`, {}, {
        headers: { Authorization: `Bearer ${token}` },
      })
      setMensajeFidelizacion(`✅ Cupón #${cupon.id} registrado como utilizado.`)
      setActualizarFidelizacion(x => x + 1)
    } catch (err) {
      setMensajeFidelizacion('❌ ' + (err.response?.data?.detail || 'No se pudo usar el cupón.'))
    }
  }

  // === PAGINACIÓN Y FILTROS ===
  const datosFiltrados = menuActivo === 'ia' 
    ? datosIa.filter(c => c.cedula.includes(filtroTabla) || c.nombres.toLowerCase().includes(filtroTabla.toLowerCase()))
    : clientes.filter(c => c.cedula.includes(filtroTabla) || c.nombres.toLowerCase().includes(filtroTabla.toLowerCase()) || c.apellidos.toLowerCase().includes(filtroTabla.toLowerCase()))

  const indiceUltimoRegistro = paginaActual * registrosPorPagina
  const indicePrimerRegistro = indiceUltimoRegistro - registrosPorPagina
  const registrosMostrados = datosFiltrados.slice(indicePrimerRegistro, indiceUltimoRegistro)
  const totalPaginas = Math.ceil(datosFiltrados.length / registrosPorPagina)

  const obtenerEstiloRiesgo = (nivel) => {
    if (nivel === 'Alto') return { bg: '#f8d7da', color: '#721c24', emoji: '🔴' }
    if (nivel === 'Medio') return { bg: '#fff3cd', color: '#856404', emoji: '🟡' }
    return { bg: '#d4edda', color: '#155724', emoji: '🟢' }
  }

  const toggleMenu = (moduloElegido) => {
    if (menuActivo === moduloElegido) {
      setMenuActivo('inicio')
    } else {
      setMenuActivo(moduloElegido)
      setFiltroTabla('')
      setPaginaActual(1)
    }
  }
  
  // ==========================================
  // RENDERIZADO DEL LOGIN
  // ==========================================
  if (!token) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100vh', backgroundColor: '#f4f6f9' }}>
        <div style={{ background: 'white', padding: '40px', borderRadius: '10px', boxShadow: '0 4px 12px rgba(0,0,0,0.1)', width: '350px', textAlign: 'center' }}>
          <h1 style={{ color: '#28a745', marginBottom: '10px' }}>🦎 IguanaTu</h1>
          <h3 style={{ color: '#333', marginBottom: '30px' }}>Portal Administrativo</h3>
          <form onSubmit={handleLogin} style={{ display: 'flex', flexDirection: 'column', gap: '15px' }}>
            <input type="text" placeholder="Usuario" value={username} onChange={(e) => setUsername(e.target.value)} required style={{ padding: '12px', border: '1px solid #ccc', borderRadius: '5px' }} />
            <input type="password" placeholder="Contraseña" value={password} onChange={(e) => setPassword(e.target.value)} required style={{ padding: '12px', border: '1px solid #ccc', borderRadius: '5px' }} />
            <button type="submit" style={{ padding: '12px', background: '#343a40', color: 'white', border: 'none', borderRadius: '5px', cursor: 'pointer', fontWeight: 'bold', fontSize: '16px' }}>Ingresar al Sistema</button>
          </form>
          {error && <p style={{ color: 'red', marginTop: '15px' }}>{error}</p>}
        </div>
      </div>
    )
  }

  // ==========================================
  // RENDERIZADO DEL DASHBOARD PRINCIPAL
  // ==========================================
  return (
    <div style={{ display: 'flex', height: '100vh', backgroundColor: '#f4f6f9', fontFamily: 'system-ui, -apple-system, sans-serif' }}>
      
      {/* 1. BARRA LATERAL (SIDEBAR) */}
      <div style={{ width: '260px', backgroundColor: '#343a40', color: '#c2c7d0', display: 'flex', flexDirection: 'column', transition: '0.3s' }}>
        
        {/* LOGO SUPERIOR (Clickeable para ir al inicio) */}
        <div 
          onClick={() => setMenuActivo('inicio')}
          style={{ padding: '20px', textAlign: 'center', borderBottom: '1px solid #4f5962', backgroundColor: '#212529', cursor: 'pointer', transition: '0.2s' }}
          onMouseOver={(e) => e.currentTarget.style.backgroundColor = '#1a1d20'}
          onMouseOut={(e) => e.currentTarget.style.backgroundColor = '#212529'}
        >
          <h2 style={{ color: 'white', margin: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '10px' }}>
            <span>🦎</span> IguanaTu
          </h2>
          <span style={{ fontSize: '12px', color: '#adb5bd' }}>Sistema de Fidelización</span>
        </div>

        {/* Menú de Navegación */}
        <nav style={{ flex: 1, padding: '20px 10px', display: 'flex', flexDirection: 'column', gap: '5px' }}>
          
          <div style={{ fontSize: '12px', textTransform: 'uppercase', color: '#6c757d', paddingLeft: '10px', marginBottom: '5px', marginTop: '15px', fontWeight: 'bold' }}>Módulos del Sistema</div>

          <button onClick={() => toggleMenu('pos') } style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 15px', background: menuActivo === 'pos' ? '#007bff' : 'transparent', color: menuActivo === 'pos' ? 'white' : '#c2c7d0', border: 'none', borderRadius: '5px', cursor: 'pointer', textAlign: 'left', fontSize: '15px', transition: '0.2s' }}>
            🛒 Punto de Venta (POS)
          </button>
          
          <button onClick={() => toggleMenu('consumo-periodo')} style={{ padding: '12px 15px', background: menuActivo === 'consumo-periodo' ? '#007bff' : 'transparent', color: menuActivo === 'consumo-periodo' ? 'white' : '#c2c7d0', border: 'none', borderRadius: '5px', cursor: 'pointer', textAlign: 'left', fontSize: '15px' }}>
            Consumo por período
          </button>

          <button onClick={() => toggleMenu('historial')} style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 15px', background: menuActivo === 'historial' ? '#007bff' : 'transparent', color: menuActivo === 'historial' ? 'white' : '#c2c7d0', border: 'none', borderRadius: '5px', cursor: 'pointer', textAlign: 'left', fontSize: '15px', transition: '0.2s' }}>
            📋 Historial de Ventas
          </button>

          <button onClick={() => toggleMenu('clientes')} style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 15px', background: menuActivo === 'clientes' ? '#007bff' : 'transparent', color: menuActivo === 'clientes' ? 'white' : '#c2c7d0', border: 'none', borderRadius: '5px', cursor: 'pointer', textAlign: 'left', fontSize: '15px', transition: '0.2s' }}>
            👥 Directorio Clientes
          </button>
          
          <button onClick={() => toggleMenu('fidelizacion')} style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 15px', background: menuActivo === 'fidelizacion' ? '#007bff' : 'transparent', color: menuActivo === 'fidelizacion' ? 'white' : '#c2c7d0', border: 'none', borderRadius: '5px', cursor: 'pointer', textAlign: 'left', fontSize: '15px' }}>
            🎁 Promociones y Canjes
          </button>

          <button onClick={() => toggleMenu('cuentas')} style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 15px', background: menuActivo === 'cuentas' ? '#007bff' : 'transparent', color: menuActivo === 'cuentas' ? 'white' : '#c2c7d0', border: 'none', borderRadius: '5px', cursor: 'pointer', textAlign: 'left', fontSize: '15px' }}>
            🔐 Cuentas PWA
          </button>

          <button onClick={() => toggleMenu('ia')} style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 15px', background: menuActivo === 'ia' ? '#6f42c1' : 'transparent', color: menuActivo === 'ia' ? 'white' : '#c2c7d0', border: 'none', borderRadius: '5px', cursor: 'pointer', textAlign: 'left', fontSize: '15px', transition: '0.2s' }}>
            🧠 IA Predictiva
          </button>
        </nav>
      </div>

      {/* 2. ÁREA DERECHA (TOPBAR + CONTENIDO) */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        
        {/* Barra Superior (Topbar) */}
        <div style={{ height: '60px', backgroundColor: 'white', borderBottom: '1px solid #dee2e6', display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '0 30px', boxShadow: '0 2px 4px rgba(0,0,0,0.04)' }}>
          <div style={{ fontWeight: 'bold', color: '#495057', fontSize: '18px' }}>
            {menuActivo === 'inicio' && 'Panel Principal'}
            {menuActivo === 'pos' && 'Módulo de Facturación y Puntos'}
            {menuActivo === 'historial' && 'Historial de Ventas'}
            {menuActivo === 'consumo-periodo' && 'Consumo por período'}
            {menuActivo === 'fidelizacion' && 'Promociones y Canjes'}
            {menuActivo === 'clientes' && 'Gestión de Clientes'}
            {menuActivo === 'ia' && 'Centro de Inteligencia Artificial'}
            {menuActivo === 'cuentas' && 'Cuentas PWA y Correos'}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '20px' }}>
            <span style={{ color: '#6c757d' }}>👤 Administrador Activo</span>
            <button onClick={() => setToken(null)} style={{ padding: '8px 15px', background: '#dc3545', color: 'white', border: 'none', borderRadius: '5px', cursor: 'pointer', fontSize: '14px' }}>
              Cerrar Sesión
            </button>
          </div>
        </div>

        {/* 3. CONTENIDO DINÁMICO (Main Content) */}
        <div style={{ flex: 1, padding: '30px', overflowY: 'auto', display: 'flex', flexDirection: 'column' }}>
          
          {/* =========================================================
              VISTA 0: INICIO (LOGO Y BIENVENIDA) 
              ========================================================= */}
          {menuActivo === 'consumo-periodo' && (
            <ConsumoPeriodo token={token} apiUrl="http://127.0.0.1:8000" alConfirmar={() => setRefreshCount((anterior) => anterior + 1)} />
          )}
          {menuActivo === 'inicio' && (
            <div style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', textAlign: 'center', opacity: '0', animation: 'fadeIn 0.5s forwards' }}>
              <style>{`@keyframes fadeIn { to { opacity: 1; } }`}</style>
              
              {/* AQUÍ ESTÁ EL LOGO: Cuando tengas la imagen real, reemplaza el <div del emoji> por:
                  <img src="/ruta-de-tu-logo.png" alt="Logo IguanaTu" style={{ width: '200px', marginBottom: '20px' }} />
              */}
              <img src="/logoiguanatu.png" alt="Logo IguanaTu" style={{ width: '220px', marginBottom: '15px', filter: 'drop-shadow(0px 10px 10px rgba(0,0,0,0.1))' }} />
              
              <h1 style={{ color: '#343a40', fontSize: '40px', margin: '0', letterSpacing: '-1px' }}>IguanaTu</h1>
              <h2 style={{ color: '#28a745', fontWeight: '300', marginTop: '10px' }}>Sistema de Fidelización Inteligente</h2>
              
              <p style={{ color: '#6c757d', maxWidth: '500px', fontSize: '16px', lineHeight: '1.5', marginTop: '20px' }}>
                Bienvenido al panel de administración. Utiliza el menú lateral para gestionar los puntos de venta, 
                revisar el directorio de clientes, o consultar el análisis predictivo de la Inteligencia Artificial.
              </p>
            </div>
          )}

          {/* =========================================================
              VISTA 1: PUNTO DE VENTA 
              ========================================================= */}
          {menuActivo === 'pos' && (
            <div style={{ background: 'white', padding: '25px', borderRadius: '10px', boxShadow: '0 2px 10px rgba(0,0,0,0.05)', animation: 'fadeIn 0.3s forwards', maxWidth: '600px', margin: '0 auto', width: '100%' }}>
              
              {/* === ESTO VA PRIMERO: LOS BOTONES DE PESTAÑAS ARRIBA === */}
              <div style={{ display: 'flex', borderBottom: '2px solid #e9ecef', marginBottom: '25px' }}>
                <button 
                  onClick={() => setPosTabActiva('consumo')} 
                  style={{ flex: 1, padding: '15px', background: posTabActiva === 'consumo' ? 'transparent' : '#f8f9fa', color: posTabActiva === 'consumo' ? '#007bff' : '#6c757d', border: 'none', borderBottom: posTabActiva === 'consumo' ? '3px solid #007bff' : '3px solid transparent', cursor: 'pointer', fontWeight: 'bold', fontSize: '15px', transition: '0.2s' }}>
                  🛒 Registrar Consumo
                </button>
                <button 
                  onClick={() => setPosTabActiva('nuevo_cliente')} 
                  style={{ flex: 1, padding: '15px', background: posTabActiva === 'nuevo_cliente' ? 'transparent' : '#f8f9fa', color: posTabActiva === 'nuevo_cliente' ? '#17a2b8' : '#6c757d', border: 'none', borderBottom: posTabActiva === 'nuevo_cliente' ? '3px solid #17a2b8' : '3px solid transparent', cursor: 'pointer', fontWeight: 'bold', fontSize: '15px', transition: '0.2s' }}>
                  👤 Nuevo Cliente
                </button>
                <button type="button" onClick={() => setPosTabActiva('catalogo')}
                  style={{ flex: 1, padding: '15px 8px', background: posTabActiva === 'catalogo' ? '#eaf4ff' : '#f8f9fa', color: '#165c81', border: 'none', cursor: 'pointer', fontWeight: 'bold' }}>
                  📦 Catálogo
                </button>
              </div>

              {/* === ESTO VA DESPUÉS: LOS FORMULARIOS === */}
              {posTabActiva === 'consumo' && (
                <form onSubmit={handleRegistrarCompra} style={{ display: 'grid', gap: 14 }}>
                  <h3 style={{ margin: 0 }}>🛒 Venta desde catálogo</h3>
                  <p style={{ margin: 0, color: '#61717f', fontSize: 13 }}>Selecciona productos y cantidades. El total y los puntos los calcula FastAPI con los precios guardados en MySQL; no pueden editarse desde este formulario.</p>
                  <label>Cédula del cliente
                    <input type="text" list="lista-cedulas" inputMode="numeric" minLength={10} maxLength={10} pattern="[0-9]{10}" placeholder="10 dígitos" value={cedulaInput} onChange={e => setCedulaInput(e.target.value.replace(/\D/g, '').slice(0,10))} required style={{ width: '100%', padding: 12, boxSizing: 'border-box' }}/>
                  </label>
                  <datalist id="lista-cedulas">{clientes.map(c => <option key={c.id} value={c.cedula}>{c.nombres} {c.apellidos}</option>)}</datalist>
                  {clientes.find(c => c.cedula === cedulaInput) &&
                    <p style={{ margin: 0, color: '#16754e', fontWeight: 600 }}>Cliente: {clientes.find(c => c.cedula === cedulaInput).nombres} {clientes.find(c => c.cedula === cedulaInput).apellidos} · Saldo: {clientes.find(c => c.cedula === cedulaInput).puntos_acumulados} pts</p>}
                  <div style={{ border: '1px solid #d8e1e8', borderRadius: 10, padding: 14, display: 'grid', gap: 10 }}>
                    <label>Producto
                      <select value={productoSeleccionado} onChange={e => setProductoSeleccionado(e.target.value)} style={{ display: 'block', width: '100%', padding: 11, marginTop: 5 }}>
                        <option value="">Selecciona un producto activo</option>
                        {productos.filter(p => p.activo).map(p => <option key={p.id} value={p.id}>{p.categoria} · {p.nombre} · {dinero(p.precio)}</option>)}
                      </select>
                    </label>
                    <label>Cantidad
                      <input type="number" min="1" max="30" step="1" value={cantidadSeleccionada} onChange={e => setCantidadSeleccionada(e.target.value)} style={{ width: 90, marginLeft: 10, padding: 8 }}/>
                    </label>
                    <button type="button" onClick={agregarAlCarrito} disabled={!productoSeleccionado} style={{ padding: 11, border: 0, borderRadius: 6, background: '#d9efe4', color: '#136644', fontWeight: 'bold', cursor: 'pointer' }}>+ Agregar producto</button>
                    {!productos.some(p => p.activo) && <p style={{ color: '#885b14', margin: 0 }}>Primero registra productos en la pestaña Catálogo.</p>}
                  </div>
                  <div style={{ display: 'grid', gap: 8 }}>
                    <strong>Detalle de venta</strong>
                    {carritoDetalles.length === 0 && <p style={{ margin: 0, color: '#718096' }}>Carrito vacío.</p>}
                    {carritoDetalles.map(({ producto, cantidad }) => <div key={producto.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, borderBottom: '1px solid #e2e8f0', paddingBottom: 8 }}>
                      <span style={{ flex: 1 }}>{cantidad} × {producto.nombre}<small style={{ display: 'block', color: '#667085' }}>{dinero(producto.precio)} c/u</small></span>
                      <strong>{dinero(Number(producto.precio) * cantidad)}</strong>
                      <button type="button" onClick={() => setCarrito(prev => prev.filter(x => x.producto_id !== producto.id))} aria-label={`Quitar ${producto.nombre}`} style={{ border: '1px solid #ddd', background: 'white', padding: 8, cursor: 'pointer' }}>Quitar</button>
                    </div>)}
                  </div>
                  <div style={{ borderRadius: 10, background: '#f0f7f4', padding: 15 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10 }}><strong>Total estimado (solo lectura)</strong><strong style={{ fontSize: 24 }}>{dinero(totalVistaCentavos / 100)}</strong></div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10 }}><span>Puntos previstos</span><strong>+{Math.floor(totalVistaCentavos / 100)} pts*</strong></div>
                    <small>* Con la regla de 1 punto por dólar. FastAPI confirma el valor final según los parámetros actuales.</small>
                  </div>
                  <button disabled={procesandoVenta || carrito.length === 0 || cargandoProductos} type="submit" style={{ padding: 14, background: '#16865a', color: 'white', border: 0, borderRadius: 7, fontWeight: 'bold', opacity: procesandoVenta ? 0.7 : 1 }}>{procesandoVenta ? 'Registrando...' : 'CONFIRMAR VENTA Y SUMAR PUNTOS'}</button>
                  {mensajeCompra && <p role="status" style={{ margin: 0, color: mensajeCompra.startsWith('✅') ? '#126347' : '#a12a2a', fontWeight: 600 }}>{mensajeCompra}</p>}
                </form>
              )}

              {posTabActiva === 'catalogo' && (
                <div style={{ display: 'grid', gap: 16 }}>
                  <h3 style={{ margin: 0 }}>📦 Catálogo de productos</h3>
                  <p style={{ margin: 0, fontSize: 13, color: '#627182' }}>Administra precios, categorías y disponibilidad. Cambiar un precio no altera ventas anteriores.</p>
                  <form onSubmit={guardarProducto} style={{ display: 'grid', gap: 10 }}>
                    <label>Código interno (SKU)
                      <input required minLength={2} maxLength={30} pattern="[A-Z0-9_-]+" disabled={Boolean(editandoProducto)} value={productoCodigo} onChange={e => setProductoCodigo(e.target.value.toUpperCase().replace(/[^A-Z0-9_-]/g,''))} placeholder="HAMB01" style={{ display: 'block', width: '100%', padding: 10, boxSizing: 'border-box' }}/>
                    </label>
                    <label>Nombre del producto
                      <input required minLength={2} maxLength={100} value={productoNombre} onChange={e => setProductoNombre(e.target.value)} placeholder="Hamburguesa de la Casa" style={{ display: 'block', width: '100%', padding: 10, boxSizing: 'border-box' }}/>
                    </label>
                    <label>Categoría
                      <input required minLength={2} maxLength={60} value={productoCategoria} onChange={e => setProductoCategoria(e.target.value)} placeholder="Hamburguesas, bebidas, combos…" style={{ display: 'block', width: '100%', padding: 10, boxSizing: 'border-box' }}/>
                    </label>
                    <label>Descripción
                      <textarea maxLength={255} value={productoDescripcion} onChange={e => setProductoDescripcion(e.target.value)} placeholder="Ingredientes o presentación" style={{ display: 'block', width: '100%', padding: 10, boxSizing: 'border-box' }}/>
                    </label>
                    <label>Tipo de producto
                      <select value={productoTipo} onChange={e => setProductoTipo(e.target.value)} style={{ display: 'block', width: '100%', padding: 10 }}>
                        {['Comida','Bebida','Postre','Combo','Otro'].map(t => <option key={t} value={t}>{t}</option>)}
                      </select>
                    </label>
                    <label>Presentación / tamaño
                      <input maxLength={80} value={productoPresentacion} onChange={e => setProductoPresentacion(e.target.value)} placeholder="Ej. Individual, 500 ml" style={{ display:'block',width:'100%',padding:10,boxSizing:'border-box' }}/>
                    </label>
                    <label>Alérgenos o advertencias (informativo)
                      <input maxLength={255} value={productoAlergenos} onChange={e => setProductoAlergenos(e.target.value)} placeholder="Ej. Contiene trigo, lácteos" style={{ display:'block',width:'100%',padding:10,boxSizing:'border-box' }}/>
                    </label>
                    <label>Preparación estimada (minutos)
                      <input type="number" min="0" max="180" step="1" value={productoTiempo} onChange={e => setProductoTiempo(e.target.value)} style={{ display:'block',width:'100%',padding:10,boxSizing:'border-box' }}/>
                    </label>
                    <label>Precio unitario en USD
                      <input required type="number" min="0.01" max="9999" step="0.01" value={productoPrecio} onChange={e => setProductoPrecio(e.target.value)} style={{ display: 'block', width: '100%', padding: 10, boxSizing: 'border-box' }}/>
                    </label>
                    <div style={{ display: 'flex', gap: 9 }}>
                      <button type="submit" style={{ background: '#16865a', border: 0, color: 'white', padding: 12, borderRadius: 6, fontWeight: 'bold' }}>{editandoProducto ? 'Guardar cambios' : 'Agregar al catálogo'}</button>
                      {editandoProducto && <button type="button" onClick={limpiarFormularioProducto} style={{ border: '1px solid #ddd', padding: 12 }}>Cancelar edición</button>}
                    </div>
                  </form>
                  {mensajeProductos && <p role="status" style={{ margin: 0 }}>{mensajeProductos}</p>}
                  <hr style={{ border: 'none', borderTop: '1px solid #dde5ec' }}/>
                  <h4 style={{ margin: 0 }}>Productos registrados ({productos.length})</h4>
                  {productos.map(p => <div key={p.id} style={{ display: 'flex', gap: 10, justifyContent: 'space-between', alignItems: 'center', padding: 10, border: '1px solid #e4e8ee', borderRadius: 8, opacity: p.activo ? 1 : 0.6 }}>
                    <div style={{ flex: 1 }}><strong>{p.nombre}</strong><small style={{ display: 'block' }}>{p.codigo} · {p.categoria} / {p.tipo_producto} · {p.presentacion || 'Sin presentación'} · {dinero(p.precio)} · {p.activo ? 'Disponible' : 'Inactivo'}</small><small style={{display:'block',color:'#65717d'}}>Preparación: {p.tiempo_preparacion_min} min · Alérgenos: {p.alergenos || 'No especificados'}</small></div>
                    <button type="button" onClick={() => editarProductoFormulario(p)}>Editar</button>
                    <button type="button" onClick={() => alternarProducto(p)}>{p.activo ? 'Desactivar' : 'Activar'}</button>
                  </div>)}
                </div>
              )}

              {posTabActiva === 'nuevo_cliente' && (
                <form onSubmit={handleCrearCliente} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                  <h3 style={{ marginTop: 0, color: '#333' }}>Crear Perfil Express</h3>
                  <input type="text" inputMode="numeric" minLength={10} maxLength={10} pattern="09[0-5][0-9]{7}" title="10 dígitos, empieza en 09 y supera el verificador Módulo 10" placeholder="Cédula Guayas: 09XXXXXXXX" value={nuevoCedula} onChange={(e) => setNuevoCedula(e.target.value.replace(/\D/g, '').slice(0, 10))} required style={{ width: '100%', padding: '12px', border: '1px solid #ced4da', borderRadius: '5px', boxSizing: 'border-box' }} />
                  <input type="text" placeholder="Nombres Completos" value={nuevoNombres} onChange={(e) => setNuevoNombres(e.target.value)} required style={{ width: '100%', padding: '12px', border: '1px solid #ced4da', borderRadius: '5px', boxSizing: 'border-box' }} />
                  <input type="text" placeholder="Apellidos" value={nuevoApellidos} onChange={(e) => setNuevoApellidos(e.target.value)} required style={{ width: '100%', padding: '12px', border: '1px solid #ced4da', borderRadius: '5px', boxSizing: 'border-box' }} />
                  <input type="text" placeholder="Teléfono móvil (opcional)" value={nuevoTelefono} onChange={(e) => setNuevoTelefono(e.target.value)} maxLength={15} style={{ width: '100%', padding: '12px', border: '1px solid #ced4da', borderRadius: '5px', boxSizing: 'border-box' }} />
                  <input type="email" placeholder="Correo electrónico (para activar la PWA)" value={nuevoCorreo} onChange={e => setNuevoCorreo(e.target.value)} style={{ width: '100%', padding: '12px', border: '1px solid #ced4da', borderRadius: '5px', boxSizing: 'border-box' }} />
                  <p style={{ margin: 0, fontSize: 13, color: '#596674' }}>La cuenta PWA se crea siempre. Sin correo podrá acumular puntos, pero no iniciar sesión. Cuando disponga de un correo, en Cuentas PWA → Cambiar correo, el administrador verificará su identidad y enviará el enlace. Al confirmarlo recibirá una invitación para crear su contraseña.</p>
                  <button type="submit" style={{ padding: '12px', background: '#17a2b8', color: 'white', border: 'none', borderRadius: '5px', cursor: 'pointer', fontWeight: 'bold' }}>Guardar Cliente</button>
                  {mensajeCliente && <div style={{ padding: '10px', borderRadius: '5px', background: mensajeCliente.includes('✅') ? '#d4edda' : '#f8d7da', color: mensajeCliente.includes('✅') ? '#155724' : '#721c24', fontWeight: 'bold', textAlign: 'center' }}>{mensajeCliente}</div>}
                </form>
              )}
            </div>
          )}

          {menuActivo === 'cuentas' && (
            <section style={{ padding: '24px', borderRadius: '10px', background: 'white', maxWidth: '770px', width: '100%', margin: '0 auto', boxSizing: 'border-box' }}>
              <h2>🔐 Cuentas PWA y correos</h2>
              <p style={{ color: '#65717d', lineHeight: 1.6 }}>
                La cédula y, tras verificarlo, el correo pueden utilizarse para ingresar. Para cambios de correo sin acceso al anterior se requiere comprobación presencial y contraseña administrativa. Nunca se reenvían contraseñas existentes.
              </p>
              <form onSubmit={gestionarCuenta} style={{ display: 'grid', gap: '14px' }}>
                <label>Operación
                  <select value={modoCuenta} onChange={e => setModoCuenta(e.target.value)} style={{ display: 'block', width: '100%', padding: 12, marginTop: 5 }}>
                    <option value="crear">Enviar / reenviar invitación (cuentas pendientes)</option>
                    <option value="correo">Cambiar correo: confirmar desde nueva dirección</option>
                    <option value="recuperar">Enviar recuperación de contraseña (cuentas activas)</option>
                  </select>
                </label>
                <label>Cédula del cliente
                  <input list="cuentas-cedulas" type="text" inputMode="numeric" minLength={10} pattern="[0-9]{10}" maxLength={10} required value={cuentaCedula}
                    onChange={e => setCuentaCedula(e.target.value)} style={{ display: 'block', width: '100%', padding: 12, boxSizing: 'border-box', marginTop: 5 }}/>
                </label>
                <datalist id="cuentas-cedulas">{clientes.map(c => <option value={c.cedula} key={c.id}>{c.nombres} {c.apellidos}</option>)}</datalist>
                {modoCuenta === 'correo' && <div style={{ display: 'grid', gap: 12, padding: 16, background: '#f0f8f5', borderRadius: 12 }}>
                  <p style={{ margin: 0, fontSize: 13, color: '#334c45' }}>
                    Si no tenía correo, lo perdió o se registró uno incorrecto: revisa presencialmente
                    el documento y un comprobante o historial de compra. El correo nuevo NO se activa
                    hasta que el cliente confirme el enlace; después podrá activar o recuperar su contraseña.
                  </p>
                  <label>Motivo del cambio
                    <select value={motivoCorreo} onChange={e => setMotivoCorreo(e.target.value)} style={{ width: '100%', padding: 10 }}>
                      <option value="sin_correo">No tenía correo</option>
                      <option value="correo_erroneo">Correo registrado incorrectamente</option>
                      <option value="sin_acceso_al_anterior">Perdió acceso al correo anterior</option>
                    </select>
                  </label>
                  <label>Correo electrónico nuevo
                    <input type="email" maxLength={254} required value={cuentaCorreo} onChange={e => setCuentaCorreo(e.target.value)} style={{ display: 'block', width: '100%', padding: 12, boxSizing: 'border-box' }}/>
                  </label>
                  <label>Confirmar contraseña del administrador
                    <input type="password" autoComplete="current-password" required value={passwordAdminCorreo} onChange={e => setPasswordAdminCorreo(e.target.value)} style={{ display: 'block', width: '100%', padding: 12, boxSizing: 'border-box' }}/>
                  </label>
                  <label style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
                    <input type="checkbox" checked={identidadConfirmada} onChange={e => setIdentidadConfirmada(e.target.checked)} required />
                    Confirmo que comprobé en persona la identidad del titular y un comprobante o historial relevante.
                  </label>
                </div>}
                <button type="submit" style={{ padding: '13px', background: '#16865a', color: 'white', border: 0, borderRadius: 8, fontWeight: 750 }}>
                  {modoCuenta === 'correo' ? 'Enviar verificación al correo nuevo' : modoCuenta === 'recuperar' ? 'Enviar recuperación segura' : 'Reenviar invitación'}
                </button>
                {mensajeCuenta && <p role="status" style={{ margin: 0 }}>{mensajeCuenta}</p>}
              </form>
              <CorregirCumpleanios token={token} apiUrl="http://127.0.0.1:8000" />
              <hr style={{ margin: '25px 0' }}/>
              <h3>🗄️ Clientes archivados</h3>
              <p style={{ color: '#65717d' }}>Archivar evita nuevos movimientos y bloquea la PWA; conserva el historial por auditoría.</p>
              <button type="button" onClick={cargarArchivados} disabled={cargandoArchivados}>
                {cargandoArchivados ? 'Consultando...' : 'Ver clientes archivados'}
              </button>
              <div style={{ marginTop: 12, display: 'grid', gap: 8 }}>
                {archivados.map(c => <div key={c.id} style={{ border: '1px solid #dee2e6', borderRadius: 8, padding: 10, display: 'flex', gap: 12, alignItems: 'center', justifyContent: 'space-between' }}>
                  <span>{c.nombres} {c.apellidos} · {c.cedula} · {c.puntos_acumulados} pts</span>
                  <button type="button" onClick={() => restaurarCliente(c.cedula)}>Restaurar</button>
                </div>)}
              </div>
            </section>
          )}

          {/* =========================================================
              MEJORA 04: PROMOCIONES Y CANJES
              ========================================================= */}
          {menuActivo === 'fidelizacion' && (
            <section style={{ display: 'grid', gap: '20px' }}>
              <header style={{ background: 'white', padding: '22px', borderRadius: '10px' }}>
                <h2 style={{ margin: '0 0 8px', color: '#343a40' }}>🎁 Promociones y Canjes</h2>
                <nav className="pestanas-cupones" aria-label="Promociones y Canjes">
                  <button type="button" aria-pressed={pestanaCupones === 'promociones'} onClick={() => setPestanaCupones('promociones')}>Promociones</button>
                  <button type="button" aria-pressed={pestanaCupones === 'cumpleanios'} onClick={() => setPestanaCupones('cumpleanios')}>Cumpleaños</button>
                  <button type="button" aria-pressed={pestanaCupones === 'validar'} onClick={() => setPestanaCupones('validar')}>Validar cupones</button>
                </nav>
                {mensajeFidelizacion && <p role="status" style={{ background: mensajeFidelizacion.startsWith('✅') ? '#d4edda' : '#f8d7da', borderRadius: '6px', padding: '12px', color: '#343a40' }}>{mensajeFidelizacion}</p>}
              </header>

              {pestanaCupones === 'cumpleanios' && <CampanaCumpleanios token={token} apiUrl="http://127.0.0.1:8000"
                promociones={promociones} alGuardar={() => setActualizarFidelizacion(x => x + 1)} />}
              {pestanaCupones === 'validar' && <ValidarCupones token={token} apiUrl="http://127.0.0.1:8000"
                alConfirmar={() => setActualizarFidelizacion(x => x + 1)} />}
              {pestanaCupones === 'promociones' && <>
                <FrecuenciasPromociones token={token} apiUrl="http://127.0.0.1:8000"
                  promociones={promociones} revision={actualizarFidelizacion} />
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '20px' }}>
                <div style={{ background: 'white', padding: '22px', borderRadius: '10px' }}>
                  <h3 style={{ marginTop: 0 }}>Crear promoción</h3>
                  <form onSubmit={registrarPromocion} style={{ display: 'grid', gap: '12px' }}>
                    <label>Nombre de la recompensa<input required minLength="3" maxLength="100" value={nombrePromocion} onChange={e => setNombrePromocion(e.target.value)} placeholder="Ej. Cupón de descuento" style={{ display: 'block', width: '100%', boxSizing: 'border-box', padding: '10px', marginTop: '5px' }}/></label>
                    <label>Descripción<input required minLength="3" maxLength="255" value={descripcionPromocion} onChange={e => setDescripcionPromocion(e.target.value)} placeholder="Ej. Descuento en la siguiente visita" style={{ display: 'block', width: '100%', boxSizing: 'border-box', padding: '10px', marginTop: '5px' }}/></label>
                    <label>Costo en puntos<input required type="number" min="1" step="1" value={costoPromocion} onChange={e => setCostoPromocion(e.target.value)} style={{ display: 'block', width: '100%', boxSizing: 'border-box', padding: '10px', marginTop: '5px' }}/></label>
                    <label>Nivel mínimo para acceder<select value={nivelMinimoPromocion} onChange={e => setNivelMinimoPromocion(e.target.value)} style={{display:'block',width:'100%',padding:10}}>{['Basico','Bronce','Plata','Oro','Diamante'].map(n => <option value={n} key={n}>{n === 'Basico' ? 'Básico' : n}</option>)}</select></label>
                    <button type="submit" style={{ padding: '11px', background: '#007bff', color: 'white', border: 'none', borderRadius: '6px', cursor: 'pointer' }}>Guardar promoción</button>
                  </form>
                </div>

                <div style={{ background: 'white', padding: '22px', borderRadius: '10px' }}>
                  <h3 style={{ marginTop: 0 }}>Canjear puntos por una promoción</h3>
                  <form onSubmit={realizarCanje} style={{ display: 'grid', gap: '12px' }}>
                    <label>Cédula del cliente<input required list="cedulas-para-canje" value={cedulaCanje} onChange={e => { setCedulaCanje(e.target.value.replace(/\D/g, '').slice(0, 10)); setConsultaCanje(null); setPromocionCanjeId('') }} placeholder="Busca por cédula" style={{ display: 'block', width: '100%', boxSizing: 'border-box', padding: '10px', marginTop: '5px' }}/></label>
                    <datalist id="cedulas-para-canje">{clientes.map(c => <option key={c.id} value={c.cedula}>{c.nombres} {c.apellidos}</option>)}</datalist>
                    {consultaCanje && <div style={{background:'#edf8f2',padding:12,borderRadius:8}}>
                      <strong>{consultaCanje.cliente} · Nivel {consultaCanje.nivel === 'Basico' ? 'Básico' : consultaCanje.nivel}</strong>
                      <p style={{margin:'5px 0'}}>Saldo: {consultaCanje.saldo} puntos · Históricamente ganados: {consultaCanje.puntos_historicos}</p>
                      {consultaCanje.promociones.map(pr => <p key={pr.id} style={{margin:'5px 0',color:pr.puede_canjear?'#126b40':'#626b67'}}>{pr.puede_canjear ? '✅' : '🔒'} {pr.nombre}: {pr.motivo}</p>)}
                    </div>}
                    <label>Promoción<select required value={promocionCanjeId} onChange={e => setPromocionCanjeId(e.target.value)} style={{ display: 'block', width: '100%', boxSizing: 'border-box', padding: '10px', marginTop: '5px' }}>
                      <option value="">Selecciona una promoción activa</option>
                      {(consultaCanje?.promociones || []).map(p => (
                        <option key={p.id} value={p.id} disabled={!p.puede_canjear}>
                          {p.nombre} · {p.costo_puntos} puntos{!p.puede_canjear && " · " + p.motivo}
                        </option>
                      ))}
                    </select></label>
                    <button type="submit" disabled={procesandoCanje} style={{ padding: '11px', background: procesandoCanje ? '#adb5bd' : '#198754', color: 'white', border: 'none', borderRadius: '6px', cursor: procesandoCanje ? 'not-allowed' : 'pointer' }}>{procesandoCanje ? 'Procesando...' : 'Confirmar canje y emitir cupón'}</button>
                  </form>
                  {consultaCanje && <CumpleEnMostrador key={consultaCanje.cedula} cedula={consultaCanje.cedula}
                    token={token} apiUrl="http://127.0.0.1:8000" />}
                </div>
              </div>

              <div style={{ background: 'white', padding: '22px', borderRadius: '10px', overflowX: 'auto' }}>
                <h3 style={{ marginTop: 0 }}>Promociones registradas</h3>
                <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: '620px' }}>
                  <thead><tr style={{ textAlign: 'left', background: '#f8f9fa' }}><th style={{ padding: '10px' }}>Nombre</th><th>Descripción</th><th>Costo</th><th>Nivel mínimo</th><th>Estado</th><th>Acción</th></tr></thead>
                  <tbody>{promociones.map(p => <tr key={p.id} style={{ borderBottom: '1px solid #e9ecef' }}>
                    <td style={{ padding: '10px' }}>{p.nombre}</td><td>{p.descripcion}</td><td>{p.costo_puntos} pts</td><td>{p.nivel_minimo === 'Basico' ? 'Básico' : p.nivel_minimo}</td>
                    <td>{p.activa ? 'Activa' : 'Inactiva'}</td><td><button type="button" onClick={() => cambiarPromocion(p)}>{p.activa ? 'Desactivar' : 'Activar'}</button></td>
                  </tr>)}</tbody>
                </table>
                {promociones.length === 0 && <p style={{ color: '#6c757d' }}>Todavía no hay promociones registradas.</p>}
              </div>

              <div style={{ background: 'white', padding: '22px', borderRadius: '10px', overflowX: 'auto' }}>
                <h3 style={{ marginTop: 0 }}>Últimos 30 cupones emitidos</h3>
                <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: '660px' }}>
                  <thead><tr style={{ textAlign: 'left', background: '#f8f9fa' }}><th style={{ padding: '10px' }}>Cupón</th><th>Cliente</th><th>Promoción</th><th>Fecha</th><th>Estado</th><th>Acción</th></tr></thead>
                  <tbody>{cupones.map(c => <tr key={c.id} style={{ borderBottom: '1px solid #e9ecef' }}>
                    <td style={{ padding: '10px' }}>#{c.id}</td><td>{c.cliente}</td><td>{c.promocion}</td><td>{c.fecha_emision?.replace('T', ' ').slice(0, 19)}</td><td>{c.estado}</td>
                    <td>{c.estado === 'disponible' && (c.requiere_codigo ? 'Validar por código' : <button type="button" onClick={() => marcarCuponUsado(c)}>Marcar utilizado</button>)}</td>
                  </tr>)}</tbody>
                </table>
                {cupones.length === 0 && <p style={{ color: '#6c757d' }}>Todavía no hay cupones emitidos.</p>}
              </div>
              </>}
            </section>
          )}

          {/* =========================================================
              HISTORIAL DE VENTAS (paginación real en la API)
              ========================================================= */}
          {menuActivo === 'historial' && (
            <section style={{ background: 'white', padding: '25px', borderRadius: '10px', boxShadow: '0 2px 10px rgba(0,0,0,0.05)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '15px', marginBottom: '20px' }}>
                <div>
                  <h2 style={{ margin: 0, color: '#343a40' }}>📋 Historial de Ventas</h2>
                  <small style={{ color: '#6c757d' }}>Compras almacenadas en MySQL · Total: {totalVentas}</small>
                </div>
                <input
                  type="search"
                  aria-label="Buscar compras"
                  placeholder="🔍 Cédula, cliente o comida..."
                  value={buscarVentas}
                  onChange={(e) => { setBuscarVentas(e.target.value); setPaginaVentas(1) }}
                  style={{ minWidth: '260px', maxWidth: '100%', padding: '12px 15px', border: '1px solid #ced4da', borderRadius: '20px' }}
                />
              </div>
              {errorVentas && <p role="alert" style={{ color: '#b71c1c' }}>⚠️ {errorVentas}</p>}
              {cargandoVentas && <p style={{ color: '#6c757d' }}>Cargando compras...</p>}
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: '930px', fontSize: '14px' }}>
                  <thead>
                    <tr style={{ background: '#f8f9fa', color: '#495057', textAlign: 'left', borderBottom: '2px solid #dee2e6' }}>
                      {['ID', 'Fecha', 'Cédula', 'Cliente', 'Detalle de compra', 'Monto', 'Puntos ganados', 'Saldo actual'].map(col => (
                        <th key={col} style={{ padding: '13px 10px' }}>{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {historialVentas.map((venta) => (
                      <Fragment key={venta.compra_id}>
                      <tr style={{ borderBottom: '1px solid #e9ecef' }}>
                        <td style={{ padding: '12px 10px' }}>{venta.compra_id}</td>
                        <td style={{ padding: '12px 10px', whiteSpace: 'nowrap' }}>{venta.fecha?.replace('T', ' ').slice(0, 19)}</td>
                        <td style={{ padding: '12px 10px' }}>{venta.cedula}</td>
                        <td style={{ padding: '12px 10px', fontWeight: 600 }}>{venta.cliente}</td>
                        <td style={{ padding: '12px 10px' }}><span>{venta.detalle}</span><button type="button" onClick={() => consultarProductosVenta(venta.compra_id)} style={{ display: 'block', border: 0, background: 'transparent', color: '#075aa0', textDecoration: 'underline', cursor: 'pointer', padding: '6px 0' }}>{detalleVenta?.compra_id === venta.compra_id ? 'Ocultar desglose' : 'Ver desglose'}</button></td>
                        <td style={{ padding: '12px 10px', textAlign: 'right' }}>${venta.monto_total.toFixed(2)}</td>
                        <td style={{ padding: '12px 10px', color: '#0d6efd', fontWeight: 600, textAlign: 'right' }}>{venta.puntos_ganados == null ? <span title="Movimiento antiguo sin compra asociada" style={{ color: '#6c757d', fontWeight: 400 }}>Sin vínculo</span> : `+${venta.puntos_ganados}`}</td>
                        <td style={{ padding: '12px 10px', color: '#198754', fontWeight: 600, textAlign: 'right' }}>{venta.saldo_actual}</td>
                      </tr>
                      {detalleVenta?.compra_id === venta.compra_id && <tr>
                        <td colSpan={8} style={{padding:16,background:'#f1f9fc',borderBottom:'2px solid #d5e3e9'}}>
                          <strong>Desglose de compra #{detalleVenta.compra_id}</strong>
                          {detalleVenta.historica_sin_desglose
                            ? <p style={{marginBottom:0}}>Compra histórica anterior a M07: solo se conserva la descripción de la venta, sin desglose estructurado.</p>
                            : <table style={{width:'100%',marginTop:10,borderCollapse:'collapse'}}>
                                <thead><tr><th style={{textAlign:'left'}}>Producto</th><th>Cantidad</th><th>Precio aplicado</th><th>Subtotal</th></tr></thead>
                                <tbody>{detalleVenta.items.map((item,ix)=><tr key={ix}>
                                  <td>{item.nombre} ({item.codigo})</td><td>{item.cantidad}</td><td>{dinero(item.precio_unitario)}</td><td>{dinero(item.subtotal)}</td>
                                </tr>)}</tbody>
                              </table>}
                        </td>
                      </tr>}
                      </Fragment>
                    ))}
                    {!cargandoVentas && historialVentas.length === 0 && !errorVentas && (
                      <tr><td colSpan="8" style={{ padding: '22px', textAlign: 'center', color: '#6c757d' }}>No se encontraron compras.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
              <p style={{ color: '#6c757d', fontSize: '12px', marginTop: '15px' }}>
                * Los puntos se muestran solo si existe un movimiento relacionado con esta compra. «Sin vínculo» indica una venta histórica sin relación verificada. El saldo corresponde al total actual del cliente, no al saldo de ese día.
              </p>
              <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '15px', marginTop: '18px' }}>
                <button disabled={paginaVentas <= 1 || cargandoVentas} onClick={() => setPaginaVentas(p => Math.max(1, p - 1))} style={{ padding: '9px 15px', cursor: 'pointer' }}>◀ Anterior</button>
                <span style={{ fontSize: '14px' }}>Página {paginaVentas} de {totalPaginasVentas}</span>
                <button disabled={paginaVentas >= totalPaginasVentas || cargandoVentas} onClick={() => setPaginaVentas(p => p + 1)} style={{ padding: '9px 15px', cursor: 'pointer' }}>Siguiente ▶</button>
              </div>
            </section>
          )}

          {/* =========================================================
              VISTAS 2 Y 3: TABLAS DE DATOS (Clientes y AI) 
              ========================================================= */}
          {(menuActivo === 'clientes' || menuActivo === 'ia') && (
            <div style={{ background: 'white', padding: '25px', borderRadius: '10px', boxShadow: '0 2px 10px rgba(0,0,0,0.05)', animation: 'fadeIn 0.3s forwards' }}>
              
              {/* CABECERA CON BUSCADOR */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
                <input type="text" placeholder="🔍 Buscar por cédula o nombre..." value={filtroTabla} onChange={(e) => { setFiltroTabla(e.target.value); setPaginaActual(1); }} style={{ width: '300px', padding: '10px 15px', borderRadius: '20px', border: '1px solid #ced4da', outline: 'none' }} />
                <span style={{ background: '#e9ecef', padding: '5px 15px', borderRadius: '15px', fontSize: '13px', fontWeight: 'bold', color: '#495057' }}>Total registros: {datosFiltrados.length}</span>
              </div>

              {/* === PAGINACIÓN EN LA PARTE SUPERIOR === */}
              {totalPaginas > 1 && (
                <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '20px', marginBottom: '20px', paddingTop: '10px', borderBottom: '1px solid #e9ecef', paddingBottom: '15px' }}>
                  <button onClick={() => setPaginaActual(prev => Math.max(prev - 1, 1))} disabled={paginaActual === 1} style={{ padding: '8px 15px', background: paginaActual === 1 ? '#e9ecef' : '#343a40', color: paginaActual === 1 ? '#adb5bd' : 'white', border: 'none', borderRadius: '5px', cursor: paginaActual === 1 ? 'not-allowed' : 'pointer' }}>◀ Anterior</button>
                  <span style={{ fontSize: '14px', color: '#6c757d', fontWeight: '500' }}>Página {paginaActual} de {totalPaginas}</span>
                  <button onClick={() => setPaginaActual(prev => Math.min(prev + 1, totalPaginas))} disabled={paginaActual === totalPaginas} style={{ padding: '8px 15px', background: paginaActual === totalPaginas ? '#e9ecef' : '#343a40', color: paginaActual === totalPaginas ? '#adb5bd' : 'white', border: 'none', borderRadius: '5px', cursor: paginaActual === totalPaginas ? 'not-allowed' : 'pointer' }}>Siguiente ▶</button>
                </div>
              )}

              {/* CONTENEDOR DE LA TABLA */}
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '14px', minWidth: menuActivo === 'ia' ? '1120px' : '750px' }}>
                  <thead>
                    <tr style={{ background: menuActivo === 'clientes' ? '#f8f9fa' : '#f3e5f5', color: '#495057', textAlign: 'left', borderBottom: '2px solid #dee2e6' }}>
                      <th style={{ padding: '15px 10px' }}>Cédula</th>
                      <th style={{ padding: '15px 10px' }}>Nombre del Cliente</th>
                      {menuActivo === 'clientes' ? (
                        <>
                          <th style={{ padding: '10px 8px' }}>Nivel</th>
                          <th style={{ padding: '10px 8px', textAlign: 'right' }}>Saldo</th>
                          <th style={{ padding: '15px 10px' }}>Acción</th>
                        </>
                      ) : (
                        <>
                          <th style={{ padding: '15px 10px' }}>Recencia (Última vez)</th>
                          <th style={{ padding: '15px 10px' }}>Ticket Promedio</th>
                          <th style={{ padding: '15px 10px' }}>Riesgo Matemático</th>
                          <th style={{ padding: '15px 10px', textAlign: 'center' }}>Alerta de Retención</th>
                          <th style={{ padding: '15px 10px' }}>Acción sugerida (demostrativa)</th>
                        </>
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {registrosMostrados.length === 0 ? (
                      <tr><td colSpan="6" style={{ padding: '20px', textAlign: 'center', color: '#6c757d' }}>No se encontraron registros.</td></tr>
                    ) : (
                      registrosMostrados.map((fila, index) => {
                        const estilo = menuActivo === 'ia' ? obtenerEstiloRiesgo(fila.nivel_riesgo) : null;
                        return (
                          <tr key={index} style={{ borderBottom: '1px solid #e9ecef', backgroundColor: 'white', transition: '0.2s' }} onMouseOver={(e) => e.currentTarget.style.backgroundColor = '#f8f9fa'} onMouseOut={(e) => e.currentTarget.style.backgroundColor = 'white'}>
                            <td style={{ padding: '15px 10px', color: '#6c757d' }}>{fila.cedula}</td>
                            <td style={{ padding: '15px 10px', fontWeight: '600', color: '#333' }}>{fila.nombres} {fila.apellidos || ''}</td>
                            {menuActivo === 'clientes' ? (
                              <>
                                <td style={{ padding: '10px 8px' }}><strong>{fila.nivel_fidelizacion === 'Basico' ? 'Básico' : fila.nivel_fidelizacion}</strong></td>
                                <td style={{ padding: '15px 10px', fontWeight: 'bold', color: '#28a745', textAlign: 'right', fontSize: '16px' }}>{fila.puntos_acumulados}</td>
                                <td><button type="button" onClick={() => setClienteFichaId(clienteFichaId === fila.id ? null : fila.id)}>{clienteFichaId === fila.id ? 'Cerrar ficha' : 'Ver ficha'}</button>{' '}<button type="button" onClick={() => archivarCliente(fila)} title="Archivar conservando el historial" style={{ color: '#852d2d' }}>Archivar</button></td>
                              </>
                            ) : (
                              <>
                                <td style={{ padding: '15px 10px' }}>Hace {fila.recencia_dias} días</td>
                                <td style={{ padding: '15px 10px' }}>${fila.gasto_promedio}</td>
                                <td style={{ padding: '15px 10px', fontWeight: 'bold' }}>{fila.probabilidad_abandono}%</td>
                                <td style={{ padding: '15px 10px', textAlign: 'center' }}><span style={{ background: estilo.bg, color: estilo.color, padding: '6px 12px', borderRadius: '20px', fontSize: '12px', fontWeight: 'bold', display: 'inline-block' }}>{estilo.emoji} Riesgo {fila.nivel_riesgo}</span></td>
                                <td style={{ padding: '10px',maxWidth:320 }}><strong>{fila.accion_sugerida}</strong><small style={{display:'block',color:'#667085',marginTop:4}}>{fila.explicacion_rfm}</small><button type="button" style={{marginTop:8,color:'#126347',cursor:'pointer',border:'1px solid #b3d9c6',background:'#eef9f2',padding:7,borderRadius:6}} onClick={() => { setCedulaCanje(fila.cedula); setConsultaCanje(null); setPromocionCanjeId(''); setMenuActivo('fidelizacion') }}>Consultar promociones para este cliente</button></td>
                              </>
                            )}
                          </tr>
                        )
                      })
                    )}
                  </tbody>
                </table>
              </div>

              {menuActivo === 'clientes' && clientes.find(c => c.id === clienteFichaId) && (
                <section style={{background:'#f2f8f5',border:'1px solid #cee6d7',borderRadius:8,padding:16,marginTop:14}}>
                  {(() => { const c = clientes.find(x => x.id === clienteFichaId); return <>
                    <h3 style={{marginTop:0}}>Ficha: {c.nombres} {c.apellidos}</h3>
                    <p>Cédula: {c.cedula} · Teléfono: {c.telefono} · Correo: {c.correo || 'Sin correo'}</p>
                    <p>Nivel: {c.nivel_fidelizacion} · Puntos ganados: {c.puntos_historicos} · Saldo para canjear: {c.puntos_acumulados}</p>
                    <p style={{marginBottom:0}}>Correo verificado: {c.correo_verificado ? 'Sí' : 'No'}</p>
                  </> })()}
                </section>
              )}

              {/* Controles de Paginación */}
              {totalPaginas > 1 && (
                <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '20px', marginTop: '20px', paddingTop: '15px', borderTop: '1px solid #e9ecef' }}>
                  <button onClick={() => setPaginaActual(prev => Math.max(prev - 1, 1))} disabled={paginaActual === 1} style={{ padding: '8px 15px', background: paginaActual === 1 ? '#e9ecef' : '#343a40', color: paginaActual === 1 ? '#adb5bd' : 'white', border: 'none', borderRadius: '5px', cursor: paginaActual === 1 ? 'not-allowed' : 'pointer' }}>◀ Anterior</button>
                  <span style={{ fontSize: '14px', color: '#6c757d', fontWeight: '500' }}>Página {paginaActual} de {totalPaginas}</span>
                  <button onClick={() => setPaginaActual(prev => Math.min(prev + 1, totalPaginas))} disabled={paginaActual === totalPaginas} style={{ padding: '8px 15px', background: paginaActual === totalPaginas ? '#e9ecef' : '#343a40', color: paginaActual === totalPaginas ? '#adb5bd' : 'white', border: 'none', borderRadius: '5px', cursor: paginaActual === totalPaginas ? 'not-allowed' : 'pointer' }}>Siguiente ▶</button>
                </div>
              )}
            </div>
          )}

        </div>
      </div>
    </div>
  )
}

export default App