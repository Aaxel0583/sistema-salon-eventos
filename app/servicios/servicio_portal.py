"""
Portal del cliente.

C-07 Portal del cliente · HU-008 · CU-10 · RF-39, RF-40 · RNF-06
Escenario 7 (Figura 10) · IU-09 e IU-10

El identificador del titular llega SIEMPRE desde la sesión (C-01), nunca
desde la petición: es lo que impide que un cliente consulte el evento de
otro escribiendo su clave en la dirección. El filtro por titular se
aplica en la consulta, de modo que un evento ajeno y uno inexistente
producen exactamente la misma respuesta.

El portal es de solo lectura: no ofrece ninguna operación de cambio.
"""
import re
from dataclasses import dataclass
from datetime import date

from app.datos.conexion import BaseDatos
from app.datos.errores import ErrorNoEncontrado
from app.datos.repositorio_catalogos import RepositorioPaquetes
from app.datos.repositorio_bitacora import RepositorioBitacora
from app.datos.repositorio_eventos import RepositorioEventos
from app.dominio.modelos import ESTADO_CANCELADO, Evento, Pago, Paquete
from app.servicios.comprobante_pdf import ComprobantePDF, DatosNegocio

_PATRON_CLAVE = re.compile(r"EVT-\d{4}-\d{4}")       # RN-08
_NO_ES_TUYO = "No encontramos ese evento entre los tuyos."
_SIN_PAGOS = "Tu evento aún no tiene pagos registrados, así que todavía no hay comprobante que descargar."


@dataclass
class EventosDelCliente:
    """Contenido de IU-09."""
    eventos: list[Evento]
    hoy: date

    @property
    def proximos(self) -> list[Evento]:
        return [e for e in self.eventos if not self._cancelado(e) and e.fecha_evento >= self.hoy]

    @property
    def anteriores(self) -> list[Evento]:
        return [e for e in self.eventos if not self._cancelado(e) and e.fecha_evento < self.hoy]

    @property
    def cancelados(self) -> list[Evento]:
        """Van aparte: un evento cancelado ya no se va a realizar, aunque su fecha no haya llegado."""
        return [e for e in self.eventos if self._cancelado(e)]

    @staticmethod
    def _cancelado(evento: Evento) -> bool:
        return evento.estado == ESTADO_CANCELADO


@dataclass
class DetalleDelCliente:
    """Contenido de IU-10: resumen del evento, menú, pagos y saldo (RF-40)."""
    evento: Evento
    paquete: Paquete | None
    pagos: list[Pago]
    hoy: date

    @property
    def tiene_comprobante(self) -> bool:
        """D-39 · El comprobante PDF existe en cuanto hay al menos un abono."""
        return bool(self.pagos)


class SinComprobante(ErrorNoEncontrado):
    """El evento es del cliente, pero aún no tiene abonos: no hay qué comprobar."""


@dataclass
class ComprobanteGenerado:
    nombre_archivo: str
    contenido: bytes


class ServicioPortal:

    def mis_eventos(self, id_titular: int) -> EventosDelCliente:
        """RF-39 · Solo los eventos de los que el cliente autenticado es titular."""
        with BaseDatos.transaccion() as cur:
            eventos = RepositorioEventos(cur)
            return EventosDelCliente(eventos.de_cliente(id_titular), eventos.hoy())

    def detalle(self, id_titular: int, clave_proyecto: str) -> DetalleDelCliente:
        """
        RF-40 · Detalle de un evento propio. Si la clave no existe o es de
        otro cliente se responde lo mismo, sin revelar cuál de las dos cosas
        ocurrió (RNF-06).
        """
        with BaseDatos.transaccion() as cur:
            return self._detalle_en(cur, id_titular, clave_proyecto)

    def comprobante(self, id_titular: int, clave_proyecto: str, negocio: DatosNegocio) -> ComprobanteGenerado:
        """
        D-39 · Comprobante de pagos en PDF de un evento propio. Mismo filtro
        por titular que el detalle: un evento ajeno o inexistente responde
        igual (RNF-06). La descarga queda en bitácora, como la de los
        reportes (D-36), porque saca del sistema datos personales.
        """
        with BaseDatos.transaccion() as cur:
            contenido = self._detalle_en(cur, id_titular, clave_proyecto)
            if not contenido.tiene_comprobante:
                raise SinComprobante(_SIN_PAGOS)
            cur.execute("SELECT LOCALTIMESTAMP(0) AS ahora")
            emitido = cur.fetchone()["ahora"]
            pdf = ComprobantePDF(negocio, contenido.evento, contenido.paquete, contenido.pagos, emitido)
            archivo = ComprobanteGenerado(pdf.nombre_archivo, pdf.generar())
            RepositorioBitacora(cur).registrar(id_titular, "DESCARGA_COMPROBANTE",
                                               f"evento:{contenido.evento.id_evento}")
            return archivo

    @staticmethod
    def _detalle_en(cur, id_titular: int, clave_proyecto: str) -> DetalleDelCliente:
        clave = (clave_proyecto or "").strip().upper()
        if not _PATRON_CLAVE.fullmatch(clave):
            raise ErrorNoEncontrado(_NO_ES_TUYO)
        eventos = RepositorioEventos(cur)
        evento = eventos.por_clave_de_cliente(clave, id_titular)
        if evento is None:
            raise ErrorNoEncontrado(_NO_ES_TUYO)
        paquete = RepositorioPaquetes(cur).por_id(evento.id_paquete) if evento.id_paquete else None
        return DetalleDelCliente(evento, paquete, eventos.pagos(evento.id_evento), eventos.hoy())
