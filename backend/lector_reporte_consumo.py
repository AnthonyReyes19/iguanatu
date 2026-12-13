"""Lectura de Ventas por Cliente para la vista previa administrativa."""
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import BytesIO
import re
import unicodedata
from zipfile import ZipFile, is_zipfile

from lxml import html
from openpyxl import load_workbook


class FormatoError(ValueError):
    pass


def texto(valor):
    return ' '.join(str(valor).split()) if valor is not None else ''


def etiqueta(valor):
    return ''.join(c for c in unicodedata.normalize('NFKD', texto(valor).casefold())
                   if not unicodedata.combining(c))


# Contrato del formato. Las posiciones y los datos del período se leen del archivo.
CAMPOS = ('Cedula', 'RazonSocial', 'Cantidad', 'Subtotal', 'IVA', 'Desc.', 'Total', 'Costo', 'Utilidad')
IMPORTES = CAMPOS[3:]


def decimal(valor):
    if isinstance(valor, bool) or valor is None:
        raise FormatoError('valor numérico ausente o inválido')
    if isinstance(valor, (int, float, Decimal)):
        n = Decimal(str(valor))
    else:
        s = texto(valor).removeprefix('$').strip()
        if re.fullmatch(r'-?[0-9]{1,3}(,[0-9]{3})+\.[0-9]{2}', s):
            s = s.replace(',', '')
        elif re.fullmatch(r'-?[0-9]{1,3}(\.[0-9]{3})+,[0-9]{2}', s):
            s = s.replace('.', '').replace(',', '.')
        elif re.fullmatch(r'-?[0-9]+([,.][0-9]{1,2})?', s):
            s = s.replace(',', '.')
        else:
            raise FormatoError('importe ambiguo o inválido')
        n = Decimal(s)
    try:
        if not n.is_finite() or n != n.quantize(Decimal('0.01')):
            raise FormatoError('importe no finito o con fracciones de centavo')
    except InvalidOperation as exc:
        raise FormatoError('importe fuera de la precisión admitida') from exc
    return n.quantize(Decimal('0.01'))


MAX_BYTES = 12 * 1024**2
MAX_BYTES_XLSX = 64 * 1024**2
MAX_FILAS = 25000
MAX_COLUMNAS = 100


def filas(fuente, hoja):
    if is_zipfile(fuente):
        fuente.seek(0)
        with ZipFile(fuente) as archivo:
            entradas = archivo.infolist()
            if (len(entradas) > 500 or sum(e.file_size for e in entradas) > MAX_BYTES_XLSX
                    or 'xl/workbook.xml' not in archivo.namelist()):
                raise FormatoError('El archivo no es un XLSX compatible o excede el límite de lectura')
        fuente.seek(0)
        libro = load_workbook(fuente, read_only=True, data_only=False, keep_links=False)
        try:
            if hoja is None and len(libro.worksheets) != 1:
                raise FormatoError('Indica el nombre de la hoja')
            if hoja is not None and hoja not in [ws.title for ws in libro.worksheets]:
                raise FormatoError('La hoja indicada no existe')
            ws = libro[hoja] if hoja else libro.worksheets[0]
            # No confiar en la dimensión declarada por el archivo para recorrer las filas.
            ws.reset_dimensions()
            for fila in ws.iter_rows(max_col=MAX_COLUMNAS, values_only=True):
                yield fila
        finally:
            libro.close()
        return

    fuente.seek(0)
    inicio = fuente.read(512).lstrip(b'\xef\xbb\xbf \t\r\n').lower()
    if not inicio.startswith((b'<html', b'<!doctype html', b'<table')):
        raise FormatoError('Selecciona un XLSX o la tabla HTML UTF-8 exportada como XLS')
    if hoja is not None:
        raise FormatoError('Deja vacía la hoja para la exportación XLS en HTML')
    fuente.seek(0)
    raiz = html.parse(fuente, html.HTMLParser(encoding='utf-8', no_network=True))
    tablas = raiz.xpath('//table')
    if len(tablas) != 1:
        raise FormatoError('La exportación HTML debe tener una sola tabla')
    for tr in tablas[0].xpath('.//tr'):
        yield tuple(c.text_content().strip() for c in tr.xpath('./td|./th'))


@dataclass(frozen=True)
class VentaPeriodo:
    fila: int
    documento: tuple[str, str]
    formato_ok: bool
    consumidor_final: bool
    cantidad: int | None
    total: Decimal
    razon_social: str = ""
    correo: str = ""


def documento(valor):
    if not isinstance(valor, str):
        return ('', ''), False
    partes = texto(valor).split(' ', 1)
    if len(partes) != 2:
        return ('', ''), False
    tipo, numero = partes[0].upper(), partes[1]
    if tipo == 'CED':
        valido = bool(re.fullmatch(r'[0-9]{10}', numero))
    elif tipo == 'RUC':
        valido = bool(re.fullmatch(r'[0-9]{13}', numero))
    elif tipo == 'PAS':
        # El país y la verificación documental son decisiones posteriores.
        valido = bool(re.fullmatch(r'[A-Za-z0-9-]+', numero))
    else:
        valido = False
    return (tipo, numero), valido


def leer_resumen(contenido, hoja=None, cabecera=1):
    if not contenido or len(contenido) > MAX_BYTES:
        raise FormatoError('Selecciona un archivo de hasta 12 MiB')
    if not 1 <= cabecera <= MAX_FILAS:
        raise FormatoError('Fila de encabezados fuera del intervalo admitido')
    origen = enumerate(filas(BytesIO(contenido), hoja), 1)
    header = next((r for i, r in origen if i == cabecera), None)
    if header is None:
        raise FormatoError('cabecera ausente')
    if len(header) > MAX_COLUMNAS:
        raise FormatoError('La tabla supera el límite de columnas')
    etiquetas = [etiqueta(c) for c in header]
    indices = {}
    for campo in CAMPOS:
        if etiquetas.count(etiqueta(campo)) != 1:
            raise FormatoError(f'columna ausente o ambigua: {campo}')
        indices[campo] = etiquetas.index(etiqueta(campo))
    columnas_correo = [i for i, campo in enumerate(etiquetas) if campo in ("email", "e-mail", "correo", "correo electronico")]
    if len(columnas_correo) == 1:
        indices["Correo"] = columnas_correo[0]

    def leer(fila, campo):
        j = indices.get(campo)
        return fila[j] if j is not None and j < len(fila) else None
    totales = Counter()
    tipos = Counter()
    activas_tipo = Counter()
    docs = Counter()
    ventas = []
    conteos = Counter()
    tot_cf = Decimal(0)
    cantidad_cf = Decimal(0)
    pie = None
    for numero_fila, fila in origen:
        if numero_fila > MAX_FILAS or len(fila) > MAX_COLUMNAS:
            raise FormatoError('La tabla supera el límite de filas o columnas')
        ref = leer(fila,'Cedula')
        # El paginador del HTML puede ocupar una sola celda, con controles dentro.
        if not any(texto(c) for c in fila):
            conteos['filas_vacias'] += 1
            continue
        if etiqueta(ref).startswith('registros por pagina:'):
            conteos['filas_paginador'] += 1
            continue
        if pie is not None:
            raise FormatoError(f'fila inesperada después del total general ({numero_fila})')
        marca = re.fullmatch(r'registros\s+([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)', etiqueta(ref))
        footer = bool(marca)
        try:
            montos = {campo: decimal(leer(fila, campo)) for campo in IMPORTES}
            raw_cant = leer(fila,'Cantidad')
            cant = None
            if texto(raw_cant):
                numero_cantidad = decimal(raw_cant)
                if numero_cantidad != numero_cantidad.to_integral_value():
                    raise FormatoError('cantidad fraccionaria fuera del perfil')
                cant = int(numero_cantidad)
        except FormatoError as e:
            raise FormatoError(f'fila {numero_fila}: {e}') from e
        if footer:
            if cant is None:
                raise FormatoError('cantidad de control ausente')
            pie = dict(montos, Cantidad=cant, registros=int(marca[1].replace(',','')))
            continue
        llave, formato_ok = documento(ref)
        tipo, num = llave
        razon_social = texto(leer(fila, 'RazonSocial'))
        es_final = (etiqueta(razon_social) == 'consumidor final'
                    or num == '9' * 13)
        ventas.append(VentaPeriodo(numero_fila, llave, formato_ok, es_final, cant, montos['Total'],
                                  razon_social, texto(leer(fila, 'Correo'))))
        docs[llave] += 1
        tipos[tipo if tipo in ('CED','RUC','PAS') else 'otro'] += 1
        conteos['filas_clientes'] += 1
        conteos['formato_documental_pendiente'] += int(not formato_ok)
        conteos['ceros_iniciales'] += num.startswith('0')
        conteos['cantidad_vacia'] += cant is None
        total = montos['Total']
        if total > 0:
            conteos['filas_con_ventas'] += 1
            activas_tipo[tipo if tipo in ('CED','RUC','PAS') else 'otro'] += 1
        elif total == 0:
            conteos['filas_total_cero'] += 1
        else:
            conteos['filas_total_negativo'] += 1
        conteos['filas_importe_o_cantidad_negativa'] += any(v<0 for v in montos.values()) or (cant or 0)<0
        conteos['total_distinto_subtotal_mas_iva'] += total != montos['Subtotal']+montos['IVA']
        conteos['cantidad_incoherente_con_total'] += ((cant or 0)>0) != (total>0)
        if es_final:
            conteos['consumidor_final'] += 1
            tot_cf += total
            cantidad_cf += cant or 0
        totales.update(montos)
        totales['Cantidad'] += cant or 0
    if pie is None:
        raise FormatoError('falta el total general con el número de registros')
    conteos['documentos_repetidos_excedentes'] = sum(v-1 for v in docs.values())
    totales['registros'] = conteos['filas_clientes']
    publico = {
        'conteos': dict(conteos), 'tipos': dict(tipos),'con_ventas_por_tipo':dict(activas_tipo),
        'sumas_de_filas': {k: str(v) for k,v in totales.items()},
        'pie': {k:str(v) for k,v in pie.items()},
        'diferencias_filas_menos_pie': {k:str(totales[k]-v) for k,v in pie.items() if totales[k]!=v},
        'total_consumidor_final': str(tot_cf), 'cantidad_consumidor_final': str(cantidad_cf),
        'total_sin_consumidor_final':str(totales['Total']-tot_cf),
    }
    return publico, ventas
