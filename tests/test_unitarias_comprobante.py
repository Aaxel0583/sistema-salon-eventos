"""
Fase de cierre · Comprobante de pagos en PDF del portal del cliente (D-39).
Pruebas unitarias sin base de datos: contenido del documento según el
estado del evento, escape de texto y paginación.
"""
import re
from datetime import date, datetime, time
from decimal import Decimal

from app.dominio.modelos import Evento, Pago, Paquete, Platillo
from app.servicios.comprobante_pdf import (LEYENDA_NO_FISCAL, ComprobantePDF, DatosNegocio, contacto,
                                           fecha_larga, moneda)

NEGOCIO = DatosNegocio("Salón Los Arcos", "492 123 4567")
EMITIDO = datetime(2026, 11, 25, 17, 30)


def _evento(**cambios):
    datos = dict(id_evento=1, clave_proyecto="EVT-2026-0001", fecha_evento=date(2026, 12, 26),
                 hora_inicio=time(18), hora_fin=time(23, 59), num_asistentes=200,
                 costo_total=Decimal("122000"), estado="CONFIRMADO", id_cliente=2,
                 nombre_cliente="Maria Ruiz", id_salon=1, nombre_salon="Salon Principal",
                 capacidad_maxima=250, nombre_evento="Boda Ruiz", total_pagado=Decimal("65000"),
                 saldo=Decimal("57000"), correo_cliente="mafer@correo.mx", telefono_cliente="4921110011",
                 nombre_paquete="Paquete Gala", id_paquete=3, nombre_gerente="Laura Mendez")
    datos.update(cambios)
    return Evento(**datos)


def _pago(n, monto="1000", tipo="TRANSFERENCIA", referencia="SPEI 1"):
    return Pago(id_pago=n, id_evento=1, monto=Decimal(monto), tipo=tipo,
                fecha_pago=datetime(2026, 11, 20, 10, n % 60), referencia=referencia)


def _paquete():
    return Paquete(id_paquete=3, nombre="Paquete Gala", precio_persona=Decimal("520"), tipo="ESTANDAR",
                   platillos=[Platillo(1, "Ensalada de la casa", "ENTRADA"),
                              Platillo(2, "Filete de res al vino tinto", "PLATO_FUERTE")])


def _texto(pdf: bytes) -> str:
    """Texto de los flujos sin comprimir: los no ASCII van como escapes octales (\\355 = í)."""
    crudo = pdf.decode("latin-1").replace("\\(", "(").replace("\\)", ")").replace(") Tj (", "")
    return re.sub(r"\\([0-7]{3})", lambda m: bytes([int(m.group(1), 8)]).decode("cp1252"), crudo)


def _pdf(evento=None, pagos=None, paquete=None) -> bytes:
    evento = evento or _evento()
    pagos = [_pago(1, "40000"), _pago(2, "25000", "EFECTIVO", "Recibo 118")] if pagos is None else pagos
    return ComprobantePDF(NEGOCIO, evento, paquete, pagos, EMITIDO).generar(comprimir=False)


class TestFormato:
    def test_moneda_contacto_y_fecha_como_en_pantalla(self):
        assert moneda(Decimal("122000")) == "$122,000.00" and moneda(0) == "$0.00"
        assert contacto("ana@x.mx / 4921110011") == "ana@x.mx / 492 111 0011"
        assert fecha_larga(date(2026, 12, 12)) == "sábado 12 de diciembre de 2026"


class TestContenido:
    def test_es_un_pdf_con_folio_cifras_y_leyenda_no_fiscal(self):
        pdf = _pdf(paquete=_paquete())
        assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
        texto = _texto(pdf)
        for esperado in ("Comprobante de pagos", "Folio", "EVT-2026-0001", "$122,000.00", "$65,000.00",
                         "$57,000.00", "SPEI 1", "Recibo 118", "Menú contratado · Paquete Gala",
                         "Filete de res al vino tinto", "$520.00 por persona", "Laura Mendez",
                         "492 111 0011", "Emitido el 25/11/2026 a las 17:30", "sábado 26 de diciembre de 2026",
                         "Fecha límite para liquidar: sábado 5 de diciembre de 2026", LEYENDA_NO_FISCAL):
            assert esperado in texto, esperado

    def test_nombre_de_archivo_y_titulo_por_estado(self):
        assert ComprobantePDF(NEGOCIO, _evento(), None, [], EMITIDO).nombre_archivo == "Comprobante-EVT-2026-0001.pdf"
        cotizacion = _texto(_pdf(_evento(estado="COTIZACION"), [_pago(1)]))
        assert "Cotización y comprobante de pagos" in cotizacion
        assert "la fecha todavía no está apartada" in cotizacion

    def test_liquidado_cancelado_y_fecha_limite_vencida(self):
        liquidado = _texto(_pdf(_evento(finiquitado="S", fecha_finiquito=date(2026, 11, 20),
                                        total_pagado=Decimal("122000"), saldo=Decimal("0"))))
        assert "Liquidado el 20/11/2026" in liquidado and "Fecha límite" not in liquidado
        cancelado = _texto(_pdf(_evento(estado="CANCELADO")))
        assert "Evento cancelado: sin saldo por cobrar" in cancelado and "$57,000.00" not in cancelado
        vencida = _texto(_pdf(_evento(fecha_evento=date(2026, 12, 3))))     # límite: 12 de noviembre
        assert "La fecha límite para liquidar fue el jueves 12 de noviembre de 2026" in vencida

    def test_texto_capturado_no_rompe_el_documento(self):
        pdf = _pdf(_evento(nombre_evento="Boda <Ana> & Beto"), [_pago(1, referencia="<b>&")])
        texto = _texto(pdf)
        assert pdf.startswith(b"%PDF-") and texto.count("Boda <Ana> & Beto") >= 2 and "<b>&" in texto

    def test_muchos_abonos_ocupan_mas_de_una_pagina_con_pie_en_cada_una(self):
        texto = _texto(_pdf(pagos=[_pago(n, "100") for n in range(1, 61)]))
        assert "EVT-2026-0001 · página 1" in texto and "EVT-2026-0001 · página 2" in texto
        assert "60 abonos" in texto and texto.count(LEYENDA_NO_FISCAL) >= 2
