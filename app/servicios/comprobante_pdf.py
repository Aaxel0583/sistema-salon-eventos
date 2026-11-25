"""
Comprobante de pagos en PDF del portal del cliente.

C-07 Portal del cliente · HU-008 · RF-40 (ampliación de la fase de cierre, D-39)

El cliente descarga desde IU-10 un PDF con los datos de su evento, el
menú contratado, los abonos registrados y el saldo. Las cifras salen de
las mismas filas que ya muestra la pantalla (vista IB-01 y tabla PAGO),
de modo que el archivo y la página nunca dicen cosas distintas.

No es un comprobante fiscal (CFDI): emitirlo exige timbrar con un PAC
autorizado por el SAT, servicio de pago fuera del alcance (SRS §3.4,
RD-05). El documento lo dice en su pie.

Solo usa las fuentes estándar de PDF (Helvetica), que cubren el español
(acentos, ñ, ¿ ¡) sin incrustar archivos de fuente.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

from app.dominio.modelos import ESTADO_CANCELADO, ESTADO_COTIZACION, Evento, Pago, Paquete

# Colores de DESIGN.md («La Agenda del Salón»)
_MARINO = colors.HexColor("#1f3864")
_TINTA = colors.HexColor("#1d2533")
_TINTA_SUAVE = colors.HexColor("#555e6e")
_AZUL_CLARO = colors.HexColor("#d9e2f3")
_PANEL = colors.HexColor("#f2f5fa")
_BORDE = colors.HexColor("#9eb6dd")
_AMBAR = colors.HexColor("#8a6408")

_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")

LEYENDA_NO_FISCAL = ("Este documento no es un comprobante fiscal digital (CFDI). "
                     "Si necesitas factura fiscal, solicítala directamente al salón.")


def moneda(valor: Decimal | float | int) -> str:
    """Mismo formato que el filtro «moneda» de las plantillas: $12,345.00."""
    valor = Decimal(valor or 0)
    signo = "−" if valor < 0 else ""
    return f"{signo}${abs(valor):,.2f}"


def contacto(valor: str | None) -> str:
    """Mismo formato que el filtro «contacto»: 4921110011 -> 492 111 0011."""
    return re.sub(r"(?<!\d)(\d{3})(\d{3})(\d{4})(?!\d)", r"\1 \2 \3", valor or "")


def fecha_larga(valor: date) -> str:
    return f"{_DIAS[valor.weekday()]} {valor.day} de {_MESES[valor.month - 1]} de {valor.year}"


@dataclass(frozen=True)
class DatosNegocio:
    """Lo que el comprobante dice del salón; viene del .env (DA-06, RNF-17)."""
    nombre: str
    telefono: str = ""


class ComprobantePDF:
    """
    Arma el PDF de un evento. Recibe objetos del dominio ya filtrados por
    titular (ServicioPortal): esta clase no decide quién puede verlo.
    """

    def __init__(self, negocio: DatosNegocio, evento: Evento, paquete: Paquete | None,
                 pagos: list[Pago], emitido: datetime):
        self.negocio = negocio
        self.evento = evento
        self.paquete = paquete
        self.pagos = pagos
        self.emitido = emitido
        self._estilos = self._crear_estilos()

    # ------------------------------ API ------------------------------
    @property
    def titulo(self) -> str:
        if self.evento.estado == ESTADO_COTIZACION:
            return "Cotización y comprobante de pagos"
        return "Comprobante de pagos"

    @property
    def nombre_archivo(self) -> str:
        return f"Comprobante-{self.evento.clave_proyecto}.pdf"

    def generar(self, comprimir: bool = True) -> bytes:
        """Devuelve los bytes del PDF (carta, una o más páginas)."""
        salida = BytesIO()
        documento = SimpleDocTemplate(
            salida, pagesize=LETTER, leftMargin=18 * mm, rightMargin=18 * mm,
            topMargin=16 * mm, bottomMargin=20 * mm,
            title=f"{self.titulo} {self.evento.clave_proyecto}", author=self.negocio.nombre,
            subject=self.evento.titulo, pageCompression=1 if comprimir else 0,
        )
        documento.build(self._contenido(), onFirstPage=self._pie, onLaterPages=self._pie)
        return salida.getvalue()

    # --------------------------- contenido ---------------------------
    def _contenido(self) -> list:
        e = self.evento
        return [
            self._encabezado(),
            Spacer(1, 6 * mm),
            self._bloque_datos(),
            Spacer(1, 6 * mm),
            KeepTogether([self._titulo_seccion("Estado de cuenta"), self._tabla_cuenta()]),
            Spacer(1, 5 * mm),
            KeepTogether([self._titulo_seccion("Pagos registrados"), self._tabla_pagos()]),
            Spacer(1, 5 * mm),
            *self._menu(),
            *self._notas(e),
        ]

    def _encabezado(self) -> Table:
        e, s = self.evento, self._estilos
        izquierda = [Paragraph(escape(self.negocio.nombre.upper()), s["negocio"])]
        if self.negocio.telefono:
            izquierda.append(Paragraph(f"Tel. {escape(self.negocio.telefono)}", s["suave"]))
        derecha = [
            Paragraph(escape(self.titulo), s["titulo"]),
            Paragraph(f"Folio <b>{escape(e.clave_proyecto)}</b>", s["derecha"]),
            Paragraph(f"Emitido el {self.emitido:%d/%m/%Y a las %H:%M}", s["derecha_suave"]),
        ]
        tabla = Table([[izquierda, derecha]], colWidths=["50%", "50%"])
        tabla.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, 0), 1.2, _MARINO),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ]))
        return tabla

    def _bloque_datos(self) -> Table:
        e, s = self.evento, self._estilos
        cliente = [Paragraph("Cliente", s["etiqueta"]),
                   Paragraph(escape(e.nombre_cliente), s["valor_fuerte"])]
        if e.contacto_cliente:
            cliente.append(Paragraph(escape(contacto(e.contacto_cliente)), s["suave"]))

        filas_evento = [
            ("Evento", e.titulo),
            ("Salón", e.nombre_salon),
            ("Fecha", fecha_larga(e.fecha_evento)),
            ("Horario", e.horario),
            ("Invitados", str(e.num_asistentes)),
            ("Estatus", e.estado_legible),
        ]
        if e.nombre_gerente:
            filas_evento.append(("Te atiende", e.nombre_gerente))
        evento = Table([[Paragraph(k, s["etiqueta"]), Paragraph(escape(v), s["valor"])] for k, v in filas_evento],
                       colWidths=[24 * mm, None])
        evento.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))

        tabla = Table([[cliente, evento]], colWidths=["42%", "58%"])
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), _PANEL),
            ("BOX", (0, 0), (-1, -1), 0.6, _BORDE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ]))
        return tabla

    def _tabla_cuenta(self) -> Table:
        e, s = self.evento, self._estilos
        concepto = f"Renta del {e.nombre_salon}"
        if e.nombre_paquete:
            concepto += f" y {e.nombre_paquete} para {e.num_asistentes} invitados"
        else:
            concepto += f" para {e.num_asistentes} invitados"

        filas = [
            [Paragraph("Concepto", s["cabecera"]), Paragraph("Importe", s["cabecera_derecha"])],
            [Paragraph(escape(concepto), s["valor"]), Paragraph(moneda(e.costo_total), s["cifra"])],
            [Paragraph("Total del evento", s["valor_fuerte"]), Paragraph(moneda(e.costo_total), s["cifra_fuerte"])],
            [Paragraph("Pagado", s["valor"]), Paragraph(moneda(e.total_pagado), s["cifra"])],
            self._fila_saldo(),
        ]
        tabla = Table(filas, colWidths=[None, 40 * mm])
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), _AZUL_CLARO),
            ("LINEBELOW", (0, 1), (-1, 1), 0.5, _BORDE),
            ("LINEABOVE", (0, -1), (-1, -1), 1, _MARINO),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        return tabla

    def _fila_saldo(self) -> list:
        e, s = self.evento, self._estilos
        if e.estado == ESTADO_CANCELADO:
            return [Paragraph("Evento cancelado: sin saldo por cobrar", s["valor_fuerte"]),
                    Paragraph("—", s["cifra_fuerte"])]
        if e.esta_finiquitado:
            fecha = f" el {e.fecha_finiquito:%d/%m/%Y}" if e.fecha_finiquito else ""
            return [Paragraph(f"Saldo pendiente · <font color='#2f6320'>Liquidado{fecha}</font>", s["valor_fuerte"]),
                    Paragraph(moneda(0), s["cifra_fuerte"])]
        return [Paragraph("Saldo pendiente", s["valor_fuerte"]), Paragraph(moneda(e.saldo), s["cifra_saldo"])]

    def _tabla_pagos(self):
        s = self._estilos
        if not self.pagos:
            return Paragraph("Aún no hay pagos registrados.", s["suave"])
        filas = [[Paragraph(t, s["cabecera"]) for t in ("Fecha", "Forma de pago", "Referencia")]
                 + [Paragraph("Monto", s["cabecera_derecha"])]]
        for pago in self.pagos:
            filas.append([
                Paragraph(f"{pago.fecha_pago:%d/%m/%Y %H:%M}", s["valor"]),
                Paragraph(escape(pago.tipo_legible), s["valor"]),
                Paragraph(escape(pago.referencia or "—"), s["valor"]),
                Paragraph(moneda(pago.monto), s["cifra"]),
            ])
        filas.append([Paragraph(f"{len(self.pagos)} {'abono' if len(self.pagos) == 1 else 'abonos'}", s["suave"]),
                      "", Paragraph("Total pagado", s["valor_fuerte"]),
                      Paragraph(moneda(self.evento.total_pagado), s["cifra_fuerte"])])
        tabla = Table(filas, colWidths=[36 * mm, 36 * mm, None, 34 * mm], repeatRows=1)
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), _AZUL_CLARO),
            ("LINEBELOW", (0, 1), (-1, -2), 0.4, _BORDE),
            ("LINEABOVE", (0, -1), (-1, -1), 1, _MARINO),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return tabla

    def _menu(self) -> list:
        if not self.paquete or not self.paquete.platillos:
            return []
        s = self._estilos
        filas = [[Paragraph(escape(lista[0].categoria_legible), s["etiqueta"]),
                  Paragraph(escape(", ".join(p.nombre for p in lista)), s["valor"])]
                 for lista in self.paquete.menu().values()]
        tabla = Table(filas, colWidths=[30 * mm, None])
        tabla.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        titulo = "Menú cotizado" if self.evento.estado == ESTADO_COTIZACION else "Menú contratado"
        precio = Paragraph(f"{moneda(self.paquete.precio_persona)} por persona", s["suave"])
        return [KeepTogether([self._titulo_seccion(f"{titulo} · {self.paquete.nombre}"), tabla,
                              Spacer(1, 1.5 * mm), precio]), Spacer(1, 5 * mm)]

    def _notas(self, e: Evento) -> list:
        s = self._estilos
        notas = []
        if e.estado == ESTADO_COTIZACION:
            notas.append("Tu evento está en cotización: la fecha todavía no está apartada. "
                         "Se aparta cuando das tu anticipo y el salón confirma el evento.")
        elif e.estado != ESTADO_CANCELADO and not e.esta_finiquitado and e.saldo > 0:
            if e.fecha_limite_pago >= self.emitido.date():
                notas.append(f"Fecha límite para liquidar: {fecha_larga(e.fecha_limite_pago)} "
                             "(21 días antes del evento).")
            else:
                notas.append(f"La fecha límite para liquidar fue el {fecha_larga(e.fecha_limite_pago)} "
                             "(21 días antes del evento). Comunícate con el salón para cubrir tu saldo.")
        return [Paragraph(escape(n), s["nota"]) for n in notas]

    # --------------------------- apoyo ---------------------------
    def _titulo_seccion(self, texto: str) -> Paragraph:
        return Paragraph(escape(texto), self._estilos["seccion"])

    def _pie(self, lienzo, documento) -> None:
        lienzo.saveState()
        lienzo.setStrokeColor(_BORDE)
        lienzo.line(documento.leftMargin, 14 * mm, LETTER[0] - documento.rightMargin, 14 * mm)
        lienzo.setFont("Helvetica", 7.5)
        lienzo.setFillColor(_TINTA_SUAVE)
        lienzo.drawString(documento.leftMargin, 10 * mm, LEYENDA_NO_FISCAL)
        lienzo.drawRightString(LETTER[0] - documento.rightMargin, 10 * mm,
                               f"{self.evento.clave_proyecto} · página {lienzo.getPageNumber()}")
        lienzo.restoreState()

    @staticmethod
    def _crear_estilos() -> dict[str, ParagraphStyle]:
        base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=12.5, textColor=_TINTA)
        derecha = ParagraphStyle("derecha", parent=base, alignment=TA_RIGHT)
        return {
            "negocio": ParagraphStyle("negocio", parent=base, fontName="Helvetica-Bold", fontSize=15,
                                      leading=19, textColor=_MARINO),
            "titulo": ParagraphStyle("titulo", parent=derecha, fontName="Helvetica-Bold", fontSize=13,
                                     leading=17, textColor=_MARINO),
            "derecha": derecha,
            "derecha_suave": ParagraphStyle("derecha_suave", parent=derecha, fontSize=8.5, textColor=_TINTA_SUAVE),
            "seccion": ParagraphStyle("seccion", parent=base, fontName="Helvetica-Bold", fontSize=11,
                                      leading=15, textColor=_MARINO, spaceAfter=4),
            "etiqueta": ParagraphStyle("etiqueta", parent=base, fontSize=8.5, textColor=_TINTA_SUAVE),
            "valor": base,
            "valor_fuerte": ParagraphStyle("valor_fuerte", parent=base, fontName="Helvetica-Bold"),
            "suave": ParagraphStyle("suave", parent=base, fontSize=8.5, textColor=_TINTA_SUAVE),
            "cabecera": ParagraphStyle("cabecera", parent=base, fontName="Helvetica-Bold", fontSize=8.5,
                                       textColor=_MARINO),
            "cabecera_derecha": ParagraphStyle("cabecera_derecha", parent=derecha, fontName="Helvetica-Bold",
                                               fontSize=8.5, textColor=_MARINO),
            "cifra": derecha,
            "cifra_fuerte": ParagraphStyle("cifra_fuerte", parent=derecha, fontName="Helvetica-Bold"),
            "cifra_saldo": ParagraphStyle("cifra_saldo", parent=derecha, fontName="Helvetica-Bold",
                                          fontSize=11, textColor=_AMBAR),
            "nota": ParagraphStyle("nota", parent=base, fontSize=9, textColor=_TINTA_SUAVE,
                                   borderPadding=6, backColor=_PANEL, spaceBefore=2),
        }
