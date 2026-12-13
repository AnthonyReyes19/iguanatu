"""Importación de reportes acumulados y acreditación por cliente y mes."""
import hashlib
import json
from collections import Counter
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from itertools import batched
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import inspect, update

from altas_desde_reporte import candidatos_del_reporte, registrar_altas
from models import Cliente, Compra, MovimientoPunto, Parametro
from modelos_fidelizacion import (AcreditacionPeriodo, ConfiguracionFidelizacion, ConsumoPeriodo,
                         LoteConsumo, PerfilFidelizacion)

QUITO = ZoneInfo("America/Guayaquil")
PUNTOS_PERIODO = "acumulacion_periodo"
MAX_MYSQL_INT = 2_147_483_647
MAX_MONTO = Decimal("9999999999.99")
ESTADOS_DE_ALTA = {"cliente_no_registrado", "documento_sin_vinculo_m08"}


def hoy_local():
    return datetime.now(QUITO).date()


def bloquear_configuracion(db):
    # Un único registro serializa confirmaciones, enlaces RUC y campañas.
    db.execute(update(ConfiguracionFidelizacion).where(ConfiguracionFidelizacion.id == 1).values(id=ConfiguracionFidelizacion.id))
    configuracion = db.query(ConfiguracionFidelizacion).filter_by(id=1).with_for_update().one_or_none()
    if configuracion is None:
        raise HTTPException(503, "Prepara las tablas de fidelización en MySQL")
    return configuracion


def huella(datos):
    serializado = json.dumps(datos, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(serializado.encode()).hexdigest()


def huella_reporte(ventas):
    filas = [(list(v.documento), v.consumidor_final, v.cantidad, str(v.total)) for v in ventas]
    return huella(sorted(filas, key=str))


def buscar_clientes(db, ventas, bloqueo=False):
    resultados = {}
    for tipo in ("CED", "RUC"):
        numeros = {v.documento[1] for v in ventas if v.documento[0] == tipo
                   and v.formato_ok and v.total > 0 and not v.consumidor_final}
        for lote in batched(sorted(numeros), 500):
            if tipo == "CED":
                consulta = db.query(Cliente, Cliente.cedula).filter(Cliente.cedula.in_(lote))
            else:
                consulta = db.query(Cliente, PerfilFidelizacion.ruc).join(
                    PerfilFidelizacion, PerfilFidelizacion.cliente_id == Cliente.id
                ).filter(PerfilFidelizacion.ruc.in_(lote))
            consulta = consulta.order_by(Cliente.id)
            if bloqueo:
                consulta = consulta.with_for_update().populate_existing()
            resultados.update({(tipo, numero): cliente for cliente, numero in consulta.all()})
    return resultados


def clasificar(venta, documentos, cliente):
    if venta.consumidor_final:
        return "consumidor_final"
    if not venta.formato_ok:
        return "documento_invalido"
    if documentos[venta.documento] > 1:
        return "documento_repetido"
    if venta.total < 0 or (venta.cantidad is not None and venta.cantidad < 0):
        return "importe_o_cantidad_negativa"
    if venta.total > MAX_MONTO or (venta.cantidad is not None and venta.cantidad > MAX_MYSQL_INT):
        return "valor_fuera_de_rango"
    if venta.total == 0:
        return "sin_consumo" if not venta.cantidad else "cantidad_por_revisar"
    if cliente is None:
        return "cliente_no_registrado" if venta.documento[0] == "CED" else "documento_sin_vinculo_m08"
    if cliente.archivado:
        return "cliente_archivado"
    return "cliente_identificado"


def compras_en_periodo(db, clientes, desde, hasta, bloqueo):
    inicio = datetime.combine(desde, time.min, QUITO).astimezone(timezone.utc).replace(tzinfo=None)
    fin = datetime.combine(hasta + timedelta(days=1), time.min, QUITO).astimezone(timezone.utc).replace(tzinfo=None)
    ids = set()
    for lote in batched(sorted(clientes), 500):
        consulta = db.query(Compra.cliente_id).filter(
            Compra.cliente_id.in_(lote), Compra.fecha >= inicio, Compra.fecha < fin
        )
        if bloqueo:
            consulta = consulta.with_for_update()
        ids.update(cliente_id for (cliente_id,) in consulta)
    return ids


def evaluar_filas(db, ventas, desde, hasta, bloqueo=False):
    clientes = buscar_clientes(db, ventas, bloqueo)
    documentos = Counter(v.documento for v in ventas if v.formato_ok)
    coincidencias = [(v, clientes.get(v.documento)) for v in ventas]
    candidatos = [(v, c) for v, c in coincidencias
                  if clasificar(v, documentos, c) == "cliente_identificado"]
    por_cliente = Counter(cliente_id for cliente_id, _ in {
        (c.id, v.documento) for v, c in coincidencias if c is not None and v.total > 0
    })
    pos = compras_en_periodo(db, {c.id for _, c in candidatos}, desde, hasta, bloqueo)
    for venta, cliente in coincidencias:
        estado = clasificar(venta, documentos, cliente)
        if estado == "cliente_identificado":
            if por_cliente[cliente.id] > 1:
                estado = "varios_documentos_cliente"
            elif cliente.id in pos:
                estado = "compra_previa_pos"
        yield venta, cliente, estado


def candidatos_para_alta(ventas, firma, tarifa=None):
    documentos = Counter(v.documento for v in ventas if v.formato_ok)
    admisibles = (v for v in ventas if clasificar(v, documentos, None) in ESTADOS_DE_ALTA
                  and (tarifa is None or int(v.total * tarifa) <= MAX_MYSQL_INT))
    return candidatos_del_reporte(ventas, documentos, admisibles, firma, huella)


def previsualizar(db, conciliacion, ventas, desde, hasta):
    filas = []
    estados = Counter()
    monto_identificado = Decimal("0.00")
    firma = huella_reporte(ventas)
    confirmable = corte_confirmable(conciliacion, desde, hasta)
    altas = candidatos_para_alta(ventas, firma) if confirmable else {}
    for venta, _, estado in evaluar_filas(db, ventas, desde, hasta):
        tipo, numero = venta.documento
        estados[estado] += 1
        if estado == "cliente_identificado":
            monto_identificado += venta.total
        filas.append({
            "fila": venta.fila,
            "tipo_documento": tipo if tipo in {"CED", "RUC", "PAS"} else None,
            "terminacion": numero[-4:] if venta.formato_ok and numero.isascii()
                          and numero.isdigit() and not venta.consumidor_final else None,
            "cantidad_informada": venta.cantidad,
            "total": str(venta.total),
            "estado": estado,
            "alta": altas[venta.fila].vista() if estado in ESTADOS_DE_ALTA and venta.fila in altas else None,
        })
    return {
        "periodo_declarado": {"desde": desde.isoformat(), "hasta": hasta.isoformat()},
        "conciliacion": conciliacion,
        "estados": dict(estados),
        "total_clientes_identificados": str(monto_identificado),
        "huella": firma,
        "confirmable": confirmable,
        "filas": filas,
    }


def corte_confirmable(conciliacion, desde, hasta):
    diferencias = conciliacion["diferencias_filas_menos_pie"]
    return (desde.day == 1 and hasta <= hoy_local()
            and not ({"Total", "registros"} & diferencias.keys())
            and Decimal(conciliacion["pie"]["Total"]) >= 0)


def confirmar(db, conciliacion, ventas, desde, hasta, huella_previa, administrador_id,
              altas=(), programar_invitacion=None):
    if not corte_confirmable(conciliacion, desde, hasta):
        raise HTTPException(422, "Usa el acumulado desde el día 1 hasta un corte vigente y verifica el total y el número de filas")
    firma = huella_reporte(ventas)
    if firma != huella_previa:
        raise HTTPException(409, "El reporte cambió después de la vista previa")
    bloquear_configuracion(db)
    anterior = (db.query(LoteConsumo).filter_by(mes=desde).order_by(LoteConsumo.corte.desc())
                .with_for_update().first())
    if anterior and (hasta < anterior.corte or (hasta == anterior.corte and firma != anterior.huella)):
        raise HTTPException(409, "El corte es anterior al último registrado o cambió el contenido de un corte confirmado")
    repetido = bool(anterior and hasta == anterior.corte)
    tarifa = anterior.tarifa if anterior else db.query(Parametro.puntos_por_dolar).order_by(Parametro.id).limit(1).with_for_update().scalar()
    if not isinstance(tarifa, int) or tarifa <= 0:
        raise HTTPException(409, "Configura una tarifa positiva de puntos por dólar en M08")
    previos = {c.cliente_id: c for c in db.query(ConsumoPeriodo).filter_by(mes=desde).with_for_update()}
    titulares = {c.documento_huella: c.cliente_id for c in previos.values()}
    por_huella = {huella(v.documento): v for v in ventas if v.formato_ok and not v.consumidor_final}
    for previo in previos.values():
        fila = por_huella.get(previo.documento_huella)
        if fila is None or fila.total < previo.monto:
            raise HTTPException(409, "El nuevo corte reduce o elimina un consumo ya acreditado. Revisa el reporte")
    perfiles_creados, ruc_vinculados, envios = 0, 0, []
    if altas:
        perfiles_creados, ruc_vinculados, envios = registrar_altas(
            db, altas, candidatos_para_alta(ventas, firma, tarifa))
    evaluadas = evaluar_filas(db, ventas, desde, hasta, bloqueo=True)
    fecha = datetime.now(timezone.utc).replace(tzinfo=None)
    lote = anterior if repetido else LoteConsumo(
        mes=desde, corte=hasta, huella=firma, administrador_id=administrador_id, fecha=fecha,
        tarifa=tarifa, total_reporte=Decimal(conciliacion["pie"]["Total"]), resumen={}
    )
    if not repetido:
        db.add(lote)
        db.flush()
    estados = Counter()
    puntos_nuevos = 0
    for venta, cliente, estado in evaluadas:
        if estado != "cliente_identificado":
            estados[estado] += 1
            continue
        registro = previos.get(cliente.id)
        documento = huella(venta.documento)
        if (registro and registro.documento_huella != documento) or titulares.get(documento, cliente.id) != cliente.id:
            estados["varios_documentos_cliente"] += 1
            continue
        if registro and registro.corte == hasta:
            estados["ya_registrado"] += 1
            continue
        puntos = int(venta.total * tarifa)
        incremento = puntos - (registro.puntos if registro else 0)
        nuevo_saldo = (cliente.puntos_acumulados or 0) + incremento
        if max(puntos, nuevo_saldo) > MAX_MYSQL_INT:
            estados["valor_fuera_de_rango"] += 1
            continue
        if registro is None:
            registro = ConsumoPeriodo(cliente_id=cliente.id, mes=desde, documento_huella=documento)
            db.add(registro)
        registro.corte = hasta
        registro.monto = venta.total
        registro.cantidad = venta.cantidad
        registro.puntos = puntos
        movimiento = None
        if incremento:
            movimiento = MovimientoPunto(cliente_id=cliente.id, tipo=PUNTOS_PERIODO,
                                         cantidad=incremento, fecha=fecha)
            cliente.puntos_acumulados = nuevo_saldo
            db.add(movimiento)
        db.flush()
        db.add(AcreditacionPeriodo(lote_id=lote.id, consumo_id=registro.id,
                                   movimiento_id=movimiento.id if movimiento else None,
                                   administrador_id=administrador_id, fecha=fecha,
                                   monto=venta.total, puntos_incrementales=incremento))
        puntos_nuevos += incremento
        estados["actualizado"] += 1
    respuesta = {"lote_id": lote.id, "corte": hasta.isoformat(), "repetido": repetido,
                 "tarifa": tarifa, "puntos_acreditados": puntos_nuevos, "estados": dict(estados),
                 "perfiles_creados": perfiles_creados, "ruc_vinculados": ruc_vinculados,
                 "invitaciones_programadas": len(envios)}
    if not repetido or estados["actualizado"]:
        lote.resumen = {"estados": dict(estados), "diferencias": conciliacion["diferencias_filas_menos_pie"]}
    db.commit()
    if programar_invitacion:
        for envio in envios:
            programar_invitacion(*envio)
    return respuesta


def proteger_compra_manual(db, cliente_id):
    if not inspect(db.connection()).has_table(ConsumoPeriodo.__tablename__):
        return
    fecha = hoy_local()
    consumo = db.query(ConsumoPeriodo.id).filter_by(cliente_id=cliente_id, mes=fecha.replace(day=1)).filter(
        ConsumoPeriodo.corte >= fecha
    ).with_for_update().first()
    if consumo:
        raise HTTPException(409, "Este cliente ya tiene un reporte confirmado que cubre el día de hoy")
