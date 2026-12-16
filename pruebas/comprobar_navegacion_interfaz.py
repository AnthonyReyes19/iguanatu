"""Prueba de interfaz en navegador aislado, NO usa MySQL ni la API real.
Requiere las carpetas dist compiladas, playwright y Chromium.
Todas las solicitudes a la API son interceptadas y no salen del navegador.
Los datos de prueba son exclusivos del navegador y no son datos de investigación.
"""
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit, parse_qs
import os
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent
CAPTURAS = Path(os.environ["IGUANATU_CAPTURAS_INTERFAZ"]) if "IGUANATU_CAPTURAS_INTERFAZ" in os.environ else None
if CAPTURAS:
    CAPTURAS.mkdir(parents=True, exist_ok=True)


class Silencioso(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


@contextmanager
def servir(carpeta):
    assert (carpeta / "index.html").is_file(), f"Compila primero: {carpeta}"
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), partial(Silencioso, directory=str(carpeta)))
    hilo = Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        yield f"http://127.0.0.1:{servidor.server_port}"
    finally:
        servidor.shutdown()
        servidor.server_close()


def captura(page, nombre):
    if CAPTURAS:
        page.screenshot(path=str(CAPTURAS / f"{nombre}.png"), full_page=True)


def comprobar_ancho(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Desbordamiento de página"


def contexto(browser, rol, url):
    ctx = browser.new_context(viewport={"width": 1366, "height": 850}, service_workers="block")
    estado = {"nivel": "Plata", "saldo": 305, "historicos": 305, "cumple": False,
              "cupon": False, "canjeado": False}
    errores, no_previstas, peticiones = [], [], []
    perfil = {"id": 1, "cedula": "0000000001", "nombres": "Cuenta", "apellidos": "de prueba",
              "telefono": None, "correo": None, "correo_verificado": False, "nombre_usuario": "prueba"}
    normal = {"id": 10, "nombre": "Recompensa de prueba", "descripcion": "Solo prueba visual",
              "costo_puntos": 10, "nivel_minimo": "Basico", "activa": True}
    pag = lambda registros, pagina=1, total_paginas=1: {
        "registros": registros, "pagina": pagina, "total_paginas": total_paginas, "total": len(registros)}
    def intercepcion(route):
        req = route.request
        parsed = urlsplit(req.url)
        if req.url.startswith(url + "/"):
            return route.continue_()
        if parsed.netloc != "127.0.0.1:8000":
            no_previstas.append(req.url)
            return route.abort()
        metodo, ruta = req.method, parsed.path
        headers = {"access-control-allow-origin": "*", "access-control-allow-headers": "*",
                   "access-control-allow-methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS"}
        if metodo == "OPTIONS":
            return route.fulfill(status=204, headers=headers)
        peticiones.append((metodo,ruta))
        cliente = {**perfil, "nivel_fidelizacion": estado["nivel"], "puntos_acumulados": estado["saldo"],
                   "puntos_historicos": estado["historicos"]}
        cupon = {"id": 1, "promocion": normal["nombre"], "descripcion": normal["descripcion"],
                 "cliente": "Cuenta de prueba", "estado": "canjeado" if estado["canjeado"] else "disponible",
                 "codigo": None if estado["canjeado"] else "P1234567890ABCDEF", "requiere_codigo": True,
                 "fecha_emision":"2026-12-16T12:00:00"}
        mov = [{"id": 3, "tipo": "acumulacion_periodo", "variacion": 138, "compra_id": None, "fecha": "2026-11-30T12:00:00"},
               {"id": 2, "tipo": "canje", "variacion": -10, "compra_id": None, "fecha": "2026-11-29T12:00:00"}]
        disponible = {**normal, "cumple_nivel": True, "puede_canjear": not estado["cupon"],
                     "emision_habilitada": True, "frecuencia": "semanal", "faltan_puntos": 0,
                     "cupon_pendiente_id": 1 if estado["cupon"] else None}
        cumple = {"dia":16 if estado["cumple"] else 10, "mes":12 if estado["cumple"] else 1,
                  "puede_reclamar":estado["cumple"], "promocion":"Premio de cumpleaños", "cupon":None,
                  "cliente":"Cuenta de prueba"}
        datos = {
            "/auth/me": {"rol":rol},
            "/clientes/me": cliente,
            "/clientes": [cliente],
            "/productos": [],
            "/analisis-riesgo": [],
            "/compras-historial": pag([]),
            "/clientes/me/compras": pag([{"id":1,"detalle":"Compra histórica de prueba", "fecha":"2026-10-01T12:00:00",
                                        "puntos_ganados":1,"monto_total":1,"items":[]}]),
            "/clientes/me/movimientos": pag(mov),
            "/clientes/me/consumos-periodo": pag([{"mes":"2026-11-01","corte":"2026-11-30","cantidad":4,"monto":138.34,"puntos":138}]),
            "/clientes/me/promociones": [disponible],
            "/clientes/me/cupones": [cupon] if estado["cupon"] else [],
            "/clientes/me/cumpleanios": cumple,
            "/admin/clientes/0000000001/cumpleanios": cumple,
            "/admin/consumo-periodo/tarifa": {"puntos_por_dolar":1},
            "/promociones": [normal],
            "/cupones": [cupon] if estado["cupon"] else [],
            "/admin/promociones/reglas": {"10":{"frecuencia":"semanal","cumpleanios":False}},
            "/admin/cumpleanios/configuracion":{"promocion_id":None},
            "/admin/cumpleanios/premios": [],
            "/admin/clientes/archivados": [],
            "/promociones/para-cliente/0000000001": {"cliente":"Cuenta de prueba","cedula":perfil["cedula"],
                "nivel":estado["nivel"],"saldo":estado["saldo"],"puntos_historicos":estado["historicos"],
                "promociones":[{**normal,"puede_canjear": True,"motivo":"Disponible"}]},
        }
        if metodo == "POST" and ruta == "/auth/login":
            valor = {"access_token":"token-de-prueba"}
        elif metodo == "POST" and ruta == "/clientes/me/promociones/10/cupon":
            if not estado["cupon"]:
                estado["saldo"] -= 10
            estado["cupon"] = True
            valor = cupon
        elif metodo == "POST" and ruta in ("/admin/cupones/consultar","/admin/cupones/validar"):
            if ruta.endswith("/validar"):
                estado["canjeado"] = True
            valor = {"promocion":normal["nombre"],"cliente":"Cuenta de prueba","cedula_terminacion":"0001",
                     "tipo":"normal","estado":"canjeado" if estado["canjeado"] else "disponible"}
        elif metodo == "GET" and ruta in datos:
            valor = datos[ruta]
        else:
            no_previstas.append(f"{metodo} {ruta}")
            return route.fulfill(status=400, json={"detail":"Ruta no prevista; bloqueo de prueba"}, headers=headers)
        return route.fulfill(status=200, json=valor, headers=headers)
    ctx.route("**/*", intercepcion)
    page = ctx.new_page()
    page.on("pageerror", lambda e: errores.append(str(e)))
    return ctx, page, estado, errores, no_previstas, peticiones


def verificar_cliente(browser, url):
    ctx, page, estado, errores, no_previstas, peticiones = contexto(browser, "cliente", url)
    try:
        page.goto(url)
        page.locator("#cedula").fill("prueba")
        page.locator("#contrasena").fill("clave-prueba")
        page.get_by_role("button", name="Ingresar a mi cuenta").click()
        expect(page.locator(".nivel-plata")).to_be_visible()
        assert page.locator(".pestana").count() == 5
        for nombre, clase in [("Basico","basico"), ("Bronce","bronce"), ("Plata","plata"), ("Oro","oro"), ("Diamante","diamante")]:
            estado["nivel"] = nombre
            page.get_by_role("button",name="Actualizar información").click()
            expect(page.locator(f".tarjeta-saldo.nivel-{clase}")).to_be_visible()
            expect(page.locator(".saldo-valor")).to_contain_text("305")
            captura(page, f"nivel_{clase}")
        page.get_by_role("button",name="Puntos",exact=True).click()
        expect(page.get_by_text("Mi consumo por período")).to_be_visible()
        expect(page.get_by_text("noviembre de 2026",exact=False)).to_be_visible()
        expect(page.get_by_text("Movimientos de puntos",exact=True)).to_be_visible()
        expect(page.get_by_text("Puntos por consumo del período")).to_be_visible()
        expect(page.get_by_text("Canje de promoción",exact=True)).to_be_visible()
        expect(page.get_by_text("Compra histórica de prueba")).not_to_be_visible()
        page.locator(".compras-anteriores summary").click()
        expect(page.get_by_text("Compra histórica de prueba")).to_be_visible()
        page.locator(".compras-anteriores summary").click()
        captura(page,"cliente_puntos")
        page.get_by_role("button",name="Promociones",exact=True).click()
        expect(page.locator(".cumpleanios-bloqueado")).to_be_visible()
        estado["cumple"] = True
        page.get_by_role("button",name="Actualizar información").click()
        expect(page.locator(".cumpleanios-dorado")).to_be_visible()
        captura(page,"cliente_promociones")
        page.get_by_role("button",name="Obtener cupón").click()
        expect(page.get_by_text("Cupones de promociones")).to_be_visible()
        expect(page.locator(".saldo-valor")).to_contain_text("295")
        expect(page.locator(".nivel-diamante")).to_be_visible()
        page.get_by_text("Ver código",exact=True).click()
        expect(page.get_by_text("P1234567890ABCDEF",exact=True)).to_be_visible()
        estado["canjeado"] = True
        page.get_by_role("button",name="Actualizar información").click()
        expect(page.get_by_text("Canjeado",exact=True)).to_be_visible()
        expect(page.get_by_text("P1234567890ABCDEF",exact=True)).not_to_be_visible()
        page.get_by_role("button",name="Mi cuenta",exact=True).click()
        expect(page.get_by_text("Mi cumpleaños",exact=True)).to_be_visible()
        expect(page.get_by_text("Cambiar mi contraseña",exact=True)).to_be_visible()
        for ancho in (320,390,768):
            page.set_viewport_size({"width":ancho,"height":844})
            for tab in ("Inicio","Puntos","Promociones","Cupones","Mi cuenta"):
                page.get_by_role("button",name=tab,exact=True).click()
                comprobar_ancho(page)
            if ancho == 390:
                page.get_by_role("button",name="Puntos",exact=True).click()
                captura(page,"cliente_movil_puntos")
        assert not errores and not no_previstas, (errores,no_previstas)
        assert ("GET","/clientes/me/consumos-periodo") in peticiones
        print("Cliente: 5 niveles, Puntos, consulta histórica, cumpleaños, cupones, cuenta y 3 anchos OK")
    finally:
        ctx.close()


def verificar_admin(browser, url):
    ctx, page, estado, errores, no_previstas, _ = contexto(browser, "admin", url)
    try:
        page.goto(url)
        page.get_by_label("Usuario",exact=True).fill("prueba")
        page.get_by_label("Contraseña",exact=True).fill("clave-prueba")
        page.get_by_role("button",name="Ingresar al sistema").click()
        expect(page.get_by_text("Gestiona la fidelización de IguanaTu")).to_be_visible()
        captura(page,"admin_inicio")
        nav = page.get_by_role("navigation",name="Módulos del sistema")
        nav.get_by_role("button", name="Consumo por período").click()
        expect(page.get_by_text("Revisar reporte de ventas",exact=True)).to_be_visible()
        captura(page,"admin_consumo")
        nav.get_by_role("button",name="Directorio de clientes").click()
        expect(page.locator(".admin-nivel-plata")).to_be_visible()
        page.get_by_role("button",name="Ver ficha").click()
        page.get_by_role("button",name="Gestionar cuenta PWA").click()
        expect(page.get_by_label("Cédula del cliente",exact=True).first).to_have_value("0000000001")
        expect(page.get_by_text("Corregir cumpleaños",exact=True)).to_be_visible()
        caja=page.locator(".admin-cuentas").bounding_box()
        panel=page.locator(".admin-contenido").bounding_box()
        assert abs((caja["x"] + caja["width"]/2)-(panel["x"]+panel["width"]/2)) < 15
        captura(page,"admin_cuentas")
        nav.get_by_role("button",name="Directorio de clientes").click()
        # Cuando la ficha sigue abierta, se puede navegar al canje sin volver a buscar.
        if not page.get_by_role("button",name="Consultar promociones",exact=True).is_visible():
            page.get_by_role("button",name="Ver ficha").click()
        page.get_by_role("button",name="Consultar promociones",exact=True).click()
        expect(page.get_by_text("Saldo: 305 puntos",exact=False)).to_be_visible()
        captura(page,"admin_promociones")
        page.get_by_role("button",name="Cumpleaños",exact=True).click()
        expect(page.get_by_text("Campaña de cumpleaños",exact=True)).to_be_visible()
        page.get_by_role("button",name="Validar cupones",exact=True).click()
        page.get_by_label("Código del cupón").fill("P1234567890ABCDEF")
        page.get_by_role("button",name="Consultar código").click()
        expect(page.get_by_role("button",name="Confirmar entrega")).to_be_visible()
        page.get_by_role("button",name="Confirmar entrega").click()
        expect(page.get_by_text("Entrega confirmada.",exact=True)).to_be_visible()
        expect(page.get_by_role("button",name="Confirmar entrega")).not_to_be_visible()
        nav.get_by_role("button",name="Punto de venta (POS)").click()
        expect(page.get_by_role("button",name="Registrar Consumo",exact=False)).to_be_visible()
        expect(page.get_by_role("button",name="Catálogo",exact=False)).to_be_visible()
        nav.get_by_role("button",name="Historial de ventas").click()
        expect(page.get_by_text("Compras almacenadas en MySQL",exact=False)).to_be_visible()
        page.set_viewport_size({"width":390,"height":844})
        selector=page.locator(".admin-menu-movil select")
        for id in ("inicio","consumo-periodo","clientes","fidelizacion","cuentas","ia","historial","pos"):
            selector.select_option(id)
            comprobar_ancho(page)
        selector.select_option("cuentas")
        captura(page,"admin_movil_cuentas")
        assert not errores and not no_previstas, (errores,no_previstas)
        print("Admin: inicio, importación, directorio, accesos, cuentas, promociones, validación, POS, historial y móvil OK")
    finally:
        ctx.close()


def main():
    with servir(ROOT/"admin-web"/"dist") as admin, servir(ROOT/"client-app"/"dist") as cliente, sync_playwright() as pw:
        opciones = {"headless":True}
        if os.getenv("IGUANATU_CHROMIUM"):
            opciones["executable_path"] = os.environ["IGUANATU_CHROMIUM"]
        browser = pw.chromium.launch(**opciones)
        try:
            verificar_cliente(browser, cliente)
            verificar_admin(browser, admin)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
