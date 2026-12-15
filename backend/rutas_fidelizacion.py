from datetime import date
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Path, Query, Response, UploadFile
from lxml import etree
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

import beneficios
import importacion_consumos as consumo
from altas_desde_reporte import AltaAutorizada, enviar_invitacion_pendiente
from lector_reporte_consumo import FormatoError, MAX_BYTES, MAX_FILAS, leer_resumen
from modelos_fidelizacion import ConfiguracionFidelizacion, ConsumoPeriodo

LISTA_ALTAS = TypeAdapter(list[AltaAutorizada])


def leer_carga(archivo, desde, hasta, hoja, cabecera):
    if desde > hasta or (desde.year, desde.month) != (hasta.year, hasta.month):
        raise HTTPException(422, "Indica un intervalo válido dentro del mismo mes")
    contenido = archivo.file.read(MAX_BYTES + 1)
    if len(contenido) > MAX_BYTES:
        raise HTTPException(413, "El archivo supera los 12 MiB")
    try:
        return leer_resumen(contenido, (hoja or "").strip() or None, cabecera)
    except FormatoError as error:
        raise HTTPException(422, str(error)) from error
    except (ValueError, BadZipFile, KeyError, ParseError, etree.LxmlError, InvalidFileException) as error:
        raise HTTPException(422, "No se pudo leer la estructura del reporte") from error


def crear_router_fidelizacion(get_db, exigir_admin, exigir_cliente, perfil_cliente):
    router = APIRouter(tags=["Consumo y beneficios"])

    def db_fidelizacion(db=Depends(get_db)):
        if not inspect(db.connection()).has_table(ConfiguracionFidelizacion.__tablename__):
            raise HTTPException(503, "Prepara las tablas de fidelización en MySQL")
        return db

    @router.post("/admin/consumo-periodo/vista-previa")
    def vista_previa(
        response: Response,
        archivo: UploadFile = File(...),
        desde: date = Form(...),
        hasta: date = Form(...),
        hoja: str | None = Form(None, max_length=128),
        cabecera: int = Form(1, ge=1, le=MAX_FILAS),
        admin=Depends(exigir_admin),
        db=Depends(db_fidelizacion),
    ):
        conciliacion, ventas = leer_carga(archivo, desde, hasta, hoja, cabecera)
        response.headers["Cache-Control"] = "no-store"
        return consumo.previsualizar(db, conciliacion, ventas, desde, hasta)

    @router.post("/admin/consumo-periodo/confirmar")
    def confirmar(
        response: Response,
        tareas: BackgroundTasks,
        archivo: UploadFile = File(...),
        desde: date = Form(...),
        hasta: date = Form(...),
        huella: str = Form(..., pattern=r"^[0-9a-f]{64}$"),
        aceptar_regla: bool = Form(...),
        altas: str = Form("[]", max_length=1_048_576),
        hoja: str | None = Form(None, max_length=128),
        cabecera: int = Form(1, ge=1, le=MAX_FILAS),
        admin=Depends(exigir_admin),
        db=Depends(db_fidelizacion),
    ):
        if not aceptar_regla:
            raise HTTPException(422, "Confirma que el reporte es acumulado y que se utilizará Total como base")
        try:
            aprobadas = LISTA_ALTAS.validate_json(altas)
        except ValidationError as error:
            raise HTTPException(422, "La selección de filas para alta no es válida") from error
        if len(aprobadas) != len({alta.fila for alta in aprobadas}):
            raise HTTPException(422, "Selecciona cada fila una sola vez")
        conciliacion, ventas = leer_carga(archivo, desde, hasta, hoja, cabecera)
        response.headers["Cache-Control"] = "no-store"
        try:
            return consumo.confirmar(
                db, conciliacion, ventas, desde, hasta, huella, admin.id, aprobadas,
                lambda *datos: tareas.add_task(enviar_invitacion_pendiente, *datos),
            )
        except HTTPException:
            db.rollback()
            raise
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(409, "La operación entró en conflicto con otro registro. Revisa el archivo otra vez") from error

    @router.get("/clientes/me/consumos-periodo")
    def mis_consumos(response: Response, pagina: int = Query(1, ge=1),
                     usuario=Depends(exigir_cliente), db=Depends(db_fidelizacion)):
        response.headers["Cache-Control"] = "no-store"
        cliente = perfil_cliente(db, usuario)
        consulta = db.query(ConsumoPeriodo).filter_by(cliente_id=cliente.id)
        total = consulta.count()
        filas = consulta.order_by(ConsumoPeriodo.mes.desc()).offset((pagina - 1) * 12).limit(12).all()
        return {"total_paginas": max(1, (total + 11) // 12),
                "registros": [{"mes": f.mes, "corte": f.corte, "monto": str(f.monto),
                               "cantidad": f.cantidad, "puntos": f.puntos} for f in filas]}

    @router.post("/admin/consumo-periodo/documentos/ruc")
    def asociar_ruc(datos: beneficios.VinculoRuc, admin=Depends(exigir_admin), db=Depends(db_fidelizacion)):
        return beneficios.vincular_ruc(db, datos)

    @router.get("/admin/consumo-periodo/tarifa")
    def consultar_tarifa(admin=Depends(exigir_admin), db=Depends(db_fidelizacion)):
        return beneficios.tarifa_puntos(db)

    @router.put("/admin/consumo-periodo/tarifa")
    def ajustar_tarifa(datos: beneficios.TarifaPuntos, admin=Depends(exigir_admin), db=Depends(db_fidelizacion)):
        return beneficios.tarifa_puntos(db, datos)

    @router.get("/admin/cumpleanios/configuracion")
    def campana_actual(admin=Depends(exigir_admin), db=Depends(db_fidelizacion)):
        configuracion = db.get(ConfiguracionFidelizacion, 1)
        return {"promocion_id": configuracion.promocion_cumple_id if configuracion else None}

    @router.put("/admin/cumpleanios/configuracion")
    def configurar(datos: beneficios.CampanaCumple, admin=Depends(exigir_admin), db=Depends(db_fidelizacion)):
        return beneficios.configurar_campana(db, datos)

    @router.post("/admin/cumpleanios/canjear")
    def usar_cupon(datos: beneficios.CodigoCumple, admin=Depends(exigir_admin), db=Depends(db_fidelizacion)):
        return beneficios.canjear_cumple(db, datos, admin.id)

    @router.get("/admin/clientes/{cedula}/cumpleanios")
    def cumple_cliente(response: Response, cedula: str = Path(pattern=r"^[0-9]{10}$"),
                       admin=Depends(exigir_admin), db=Depends(db_fidelizacion)):
        response.headers["Cache-Control"] = "no-store"
        return beneficios.consultar_cumple_en_mostrador(db, beneficios.cliente_activo_por_cedula(db, cedula))

    @router.put("/admin/clientes/{cedula}/cumpleanios")
    def corregir_cumple_cliente(datos: beneficios.CorregirFechaCumple, response: Response,
                                cedula: str = Path(pattern=r"^[0-9]{10}$"),
                                admin=Depends(exigir_admin), db=Depends(db_fidelizacion)):
        response.headers["Cache-Control"] = "no-store"
        cliente = beneficios.cliente_activo_por_cedula(db, cedula)
        return beneficios.corregir_cumple(db, cliente, datos, admin.id)

    @router.post("/admin/clientes/{cedula}/cumpleanios/cupon")
    def emitir_cumple_en_mostrador(response: Response, cedula: str = Path(pattern=r"^[0-9]{10}$"),
                                  admin=Depends(exigir_admin), db=Depends(db_fidelizacion)):
        response.headers["Cache-Control"] = "no-store"
        return beneficios.emitir_cupon(db, beneficios.cliente_activo_por_cedula(db, cedula))

    @router.get("/clientes/me/cumpleanios")
    def mi_cumple(response: Response, usuario=Depends(exigir_cliente), db=Depends(db_fidelizacion)):
        response.headers["Cache-Control"] = "no-store"
        return beneficios.consultar_cumple(db, perfil_cliente(db, usuario))

    @router.put("/clientes/me/cumpleanios")
    def guardar_cumple(datos: beneficios.FechaCumple, usuario=Depends(exigir_cliente), db=Depends(db_fidelizacion)):
        return beneficios.guardar_cumple(db, perfil_cliente(db, usuario), datos)

    @router.post("/clientes/me/cumpleanios/cupon")
    def reclamar(response: Response, usuario=Depends(exigir_cliente), db=Depends(db_fidelizacion)):
        response.headers["Cache-Control"] = "no-store"
        return beneficios.emitir_cupon(db, perfil_cliente(db, usuario))

    return router
