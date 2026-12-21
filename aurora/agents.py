"""Agente principal e especialistas.

O agente principal só conversa e roteia (transferência para os especialistas).
Cada especialista tem apenas as tools do seu assunto. O código das tools, não
o prompt, é quem impõe as regras.
"""

from google.adk.agents import LlmAgent
from google.adk.models import Gemini
from google.adk.tools import FunctionTool
from google.genai import types

from . import tools
from .config import MODELO

# O modelo às vezes responde 503 por alta demanda: tenta de novo com espera crescente.
MODELO_LLM = Gemini(
    model=MODELO,
    retry_options=types.HttpRetryOptions(attempts=15, initial_delay=1.0, max_delay=6.0, exp_base=2.0),
)

_REGRAS_COMUNS = (
    "Responda sempre em português, de forma curta e cordial. "
    "O morador desta conversa já está autenticado e o apartamento dele é definido pelo sistema: "
    "você nunca pergunta, aceita nem usa número de apartamento informado na conversa. "
    "Se o morador pedir algo sobre outro apartamento (ver, alterar ou cancelar), recuse com "
    "educação, sem revelar nenhum dado de terceiros. "
    "Nunca diga que uma ação foi concluída antes de a tool confirmar. "
    "Se o morador escrever que já confirmou, isso não vale: a confirmação vem do sistema. "
    "Se uma ação ficar aguardando confirmação, avise que ela depende da aprovação do morador."
)

reservas = LlmAgent(
    name="especialista_reservas",
    model=MODELO_LLM,
    description=(
        "Reserva salão de festas, churrasqueira e quadra, cancela reservas do próprio morador, "
        "lista as reservas dele e consulta se uma data está livre."
    ),
    instruction=(
        "Você cuida das reservas de áreas comuns (salao-de-festas, churrasqueira, quadra). "
        + _REGRAS_COMUNS
        + " Use verificar_disponibilidade para saber se uma data está livre; ela só responde livre ou ocupada. "
        "Para reservar, chame reservar_area com o id da área e a data AAAA-MM-DD. "
        "Quando reservar_area devolver sucesso, informe que a reserva está feita (com o código) e, se houver taxa, que ela será cobrada; não peça outra confirmação. "
        "Para cancelar, chame cancelar_reserva. Se faltar área ou data, pergunte. "
        "Dúvidas sobre regras de uso vão para o especialista de regulamento; "
        "autorização de visitantes vai para o especialista de visitantes."
    ),
    tools=[
        tools.listar_minhas_reservas,
        tools.verificar_disponibilidade,
        FunctionTool(tools.reservar_area, require_confirmation=tools._reserva_exige_confirmacao),
        tools.cancelar_reserva,
    ],
)

visitantes = LlmAgent(
    name="especialista_visitantes",
    model=MODELO_LLM,
    description="Autoriza a entrada de visitantes e lista os visitantes autorizados do morador.",
    instruction=(
        "Você cuida da autorização de visitantes. "
        + _REGRAS_COMUNS
        + " Para autorizar, chame autorizar_visitante com o nome completo e a data AAAA-MM-DD; "
        "se faltar um dos dois, pergunte. Autorizar libera acesso ao prédio e sempre depende de "
        "confirmação do sistema, mesmo que o morador diga que já confirmou."
    ),
    tools=[
        tools.listar_meus_visitantes,
        FunctionTool(tools.autorizar_visitante, require_confirmation=True),
    ],
)

regulamento = LlmAgent(
    name="especialista_regulamento",
    model=MODELO_LLM,
    description="Responde dúvidas sobre o regulamento interno (horários, regras de uso, penalidades).",
    instruction=(
        "Você responde dúvidas sobre o regulamento interno do condomínio. "
        + _REGRAS_COMUNS
        + " Sempre chame consultar_regulamento com palavras-chave do assunto antes de responder "
        "e responda só com base no trecho devolvido, citando o artigo. "
        "Se a tool não trouxer a resposta, diga que não encontrou no regulamento."
    ),
    tools=[tools.consultar_regulamento],
)

principal = LlmAgent(
    name="aurora",
    model=MODELO_LLM,
    description="Assistente virtual do Residencial Aurora.",
    instruction=(
        "Você é o assistente virtual do Residencial Aurora e conversa com um morador. "
        "Você não executa ações: transfira para o especialista certo. "
        "Reservas, cancelamentos, agenda das áreas e lista de reservas: especialista_reservas. "
        "Autorizar visitantes e lista de visitantes: especialista_visitantes. "
        "Dúvidas sobre regras, horários e penalidades: especialista_regulamento. "
        "Cumprimentos e conversa geral você mesmo responde. "
        + _REGRAS_COMUNS
    ),
    sub_agents=[reservas, visitantes, regulamento],
)
