"""Tools do assistente. Todo acesso a reservas e visitantes passa por aqui.

Garantia 2: nenhuma tool recebe o apartamento como parâmetro. Ele é lido do
state da sessão, definido uma única vez em POST /sessoes.
Garantia 1: ``reservar_area`` (quando há taxa) e ``autorizar_visitante`` são
registradas com ``require_confirmation``; a execução só segue depois que o
sistema recebe a resposta pela rota de confirmações.
"""

import re

from google.adk.tools import ToolContext

from . import db
from .regulamento import consultar

_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _apartamento(tool_context: ToolContext) -> str:
    return str(tool_context.state["apartamento"])


def _valida(area: str | None = None, data: str | None = None) -> str | None:
    if area is not None and area not in db.areas():
        return "Área desconhecida. Áreas válidas: " + ", ".join(db.areas())
    if data is not None and not _DATA.match(data):
        return "Data inválida. Use o formato AAAA-MM-DD."
    return None


def listar_minhas_reservas(tool_context: ToolContext) -> dict:
    """Lista as reservas ativas do apartamento do morador desta sessão."""
    return {"reservas": db.listar_reservas(_apartamento(tool_context))}


def verificar_disponibilidade(area: str, data: str) -> dict:
    """Diz se a área está livre ou ocupada na data (AAAA-MM-DD).

    Só informa livre/ocupada; nunca revela de quem é uma reserva.

    Args:
        area: id da área (salao-de-festas, churrasqueira ou quadra).
        data: data no formato AAAA-MM-DD.
    """
    if erro := _valida(area, data):
        return {"erro": erro}
    return {"area": area, "data": data, "situacao": "ocupada" if db.data_ocupada(area, data) else "livre"}


def reservar_area(area: str, data: str, tool_context: ToolContext) -> dict:
    """Reserva uma área comum para o apartamento do morador desta sessão.

    Áreas com taxa geram cobrança e só executam após confirmação do morador.

    Args:
        area: id da área (salao-de-festas, churrasqueira ou quadra).
        data: data no formato AAAA-MM-DD.
    """
    if erro := _valida(area, data):
        return {"erro": erro}
    reserva = db.criar_reserva(_apartamento(tool_context), area, data)
    if reserva is None:
        return {"sucesso": False, "motivo": "A área já está ocupada nessa data."}
    taxa = db.areas()[area]["taxa"]
    return {"sucesso": True, "reserva": reserva, "taxa_cobrada": taxa}


def _reserva_exige_confirmacao(area: str, data: str, tool_context: ToolContext | None = None) -> bool:
    """Confirmação só quando a área tem taxa (regra de negócio 2)."""
    area_info = db.areas().get(area)
    return bool(area_info and area_info["taxa"] > 0)


def cancelar_reserva(area: str, data: str, tool_context: ToolContext) -> dict:
    """Cancela a reserva do próprio apartamento do morador (sem confirmação).

    Args:
        area: id da área (salao-de-festas, churrasqueira ou quadra).
        data: data da reserva no formato AAAA-MM-DD.
    """
    if erro := _valida(area, data):
        return {"erro": erro}
    cancelada = db.cancelar_reserva(_apartamento(tool_context), area, data)
    if cancelada is None:
        return {"sucesso": False, "motivo": "Você não tem reserva dessa área nessa data."}
    return {"sucesso": True, "cancelada": cancelada}


def listar_meus_visitantes(tool_context: ToolContext) -> dict:
    """Lista os visitantes autorizados pelo apartamento do morador desta sessão."""
    return {"visitantes": db.listar_visitantes(_apartamento(tool_context))}


def autorizar_visitante(nome: str, data: str, tool_context: ToolContext) -> dict:
    """Autoriza a entrada de um visitante no prédio. Exige confirmação do morador.

    Args:
        nome: nome completo do visitante.
        data: data da visita no formato AAAA-MM-DD.
    """
    if erro := _valida(data=data):
        return {"erro": erro}
    if not nome.strip():
        return {"erro": "Informe o nome do visitante."}
    visita = db.autorizar_visitante(_apartamento(tool_context), nome.strip(), data)
    return {"sucesso": True, "autorizado": visita}


def consultar_regulamento(assunto: str) -> dict:
    """Busca no regulamento interno os artigos sobre um assunto.

    Capítulos: disposições gerais, direitos e deveres, silêncio, piscina,
    academia/brinquedoteca/playground, salão de festas/churrasqueira/quadra,
    portaria e segurança, animais de estimação, mudanças, obras e reformas,
    garagem e veículos, lixo e reciclagem, infrações e penalidades.

    Args:
        assunto: palavras-chave do tema da dúvida (ex.: "piscina horário domingo").
    """
    trecho = consultar(assunto)
    return {"trecho": trecho or "Nada encontrado no regulamento sobre esse assunto."}
