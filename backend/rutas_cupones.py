"""Emisión desde la PWA y validación de códigos en el restaurante."""
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy.exc import IntegrityError

import cupones_promocion as cupones
from beneficios import PremioCumple, crear_premio_cumple, resumen_premio_cumple
from modelos_fidelizacion import ReglaPromocion
from models import Promocion


def crear_router_cupones(get_db, exigir_admin, exigir_cliente, perfil, nivel, compatible):
    router = APIRouter(tags=["Cupones por código"])

    def db_cupones(db=Depends(get_db)):
        if not cupones.habilitado(db):
            raise HTTPException(503, "Prepara las tablas de cupones en MySQL")
        return db

    @router.post("/clientes/me/promociones/{promocion_id}/cupon")
    def obtener_cupon(response: Response, promocion_id: int = Path(gt=0),
                      usuario=Depends(exigir_cliente), db=Depends(db_cupones)):
        response.headers["Cache-Control"] = "no-store"
        try:
            return cupones.emitir(db, perfil(db, usuario).id, promocion_id, nivel, compatible)
        except IntegrityError as error:
            db.rollback()
            raise HTTPException(409, "No se pudo registrar el cupón. Vuelve a consultar la promoción.") from error

    @router.get("/admin/promociones/reglas")
    def listar_reglas(admin=Depends(exigir_admin), db=Depends(db_cupones)):
        reservadas = cupones.promociones_cumple(db)
        reglas = {r.promocion_id: r for r in db.query(ReglaPromocion)}
        return {p: {"cumpleanios": p in reservadas, "frecuencia": cupones.frecuencia_de(reglas.get(p))}
                for (p,) in db.query(Promocion.id)}

    @router.put("/admin/promociones/{promocion_id}/frecuencia")
    def actualizar_regla(datos: cupones.FrecuenciaPromocion, promocion_id: int = Path(gt=0),
                         admin=Depends(exigir_admin), db=Depends(db_cupones)):
        return cupones.guardar_frecuencia(db, promocion_id, datos.frecuencia)

    @router.get("/admin/cumpleanios/premios")
    def premios_cumple(admin=Depends(exigir_admin), db=Depends(db_cupones)):
        reservadas = cupones.promociones_cumple(db)
        premios = db.query(Promocion).filter(Promocion.id.in_(reservadas)).order_by(Promocion.nombre)
        return [resumen_premio_cumple(p) for p in premios]

    @router.post("/admin/cumpleanios/premios", status_code=201)
    def registrar_premio(datos: PremioCumple, admin=Depends(exigir_admin), db=Depends(db_cupones)):
        return crear_premio_cumple(db, datos)

    @router.post("/admin/cupones/consultar")
    def consultar(datos: cupones.CodigoCupon, response: Response,
                  admin=Depends(exigir_admin), db=Depends(db_cupones)):
        response.headers["Cache-Control"] = "no-store"
        return cupones.validar(db, datos.codigo)

    @router.post("/admin/cupones/validar")
    def confirmar(datos: cupones.CodigoCupon, response: Response,
                  admin=Depends(exigir_admin), db=Depends(db_cupones)):
        response.headers["Cache-Control"] = "no-store"
        return cupones.validar(db, datos.codigo, admin.id)

    return router
