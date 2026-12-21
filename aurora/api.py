"""API HTTP do assistente (FastAPI + Runner do ADK)."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from google.adk.apps import App
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService
from google.genai import types
from pydantic import BaseModel

from . import db
from .agents import principal
from .config import APP_NAME, DB_SESSOES

CONFIRMACAO = "adk_request_confirmation"

session_service = DatabaseSessionService(db_url=f"sqlite+aiosqlite:///{DB_SESSOES}")
app_adk = App(name=APP_NAME, root_agent=principal)
runner = Runner(app=app_adk, session_service=session_service)

# Uma execução por vez em cada sessão (mensagens e confirmações não se cruzam).
_travas: dict[str, asyncio.Lock] = {}


def _trava(session_id: str) -> asyncio.Lock:
    return _travas.setdefault(session_id, asyncio.Lock())


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.inicializar()
    yield


api = FastAPI(title="Residencial Aurora", lifespan=lifespan)


class NovaSessao(BaseModel):
    apartamento: str


class NovaMensagem(BaseModel):
    texto: str


class RespostaConfirmacao(BaseModel):
    id: str
    confirmado: bool


def _user_id(apartamento: str) -> str:
    return f"apto-{apartamento}"


async def _obter_sessao(session_id: str):
    """A sessão é achada pelo id; o user_id vem do state gravado na criação."""
    # O DatabaseSessionService exige user_id; ele é derivado do apartamento da sessão,
    # então guardamos o mapeamento procurando nas sessões do app.
    resposta = await session_service.list_sessions(app_name=APP_NAME)
    for s in resposta.sessions:
        if s.id == session_id:
            return await session_service.get_session(
                app_name=APP_NAME, user_id=s.user_id, session_id=session_id
            )
    raise HTTPException(status_code=404, detail="Sessão não encontrada")


def _pendentes(session) -> list[dict]:
    """Confirmações pedidas nos eventos da sessão e ainda não respondidas."""
    respondidas = {
        fr.id
        for ev in session.events
        if ev.author == "user"
        for fr in ev.get_function_responses()
        if fr.name == CONFIRMACAO
    }
    pendentes = []
    for ev in session.events:
        for fc in ev.get_function_calls():
            if fc.name != CONFIRMACAO or fc.id in respondidas:
                continue
            original = (fc.args or {}).get("originalFunctionCall") or {}
            pendentes.append(
                {
                    "id": fc.id,
                    "acao": original.get("name", ""),
                    "detalhes": original.get("args") or {},
                }
            )
    return pendentes


async def _executar(session, content: types.Content) -> dict:
    texto: list[str] = []
    async with _trava(session.id):
        try:
            async for ev in runner.run_async(
                user_id=session.user_id, session_id=session.id, new_message=content
            ):
                if ev.content and ev.content.parts and not ev.get_function_calls():
                    if ev.is_final_response():
                        texto.extend(p.text for p in ev.content.parts if p.text)
        except Exception as exc:  # falha do modelo depois de todas as tentativas
            raise HTTPException(status_code=503, detail=f"Modelo indisponível: {exc}") from exc
        atual = await session_service.get_session(
            app_name=APP_NAME, user_id=session.user_id, session_id=session.id
        )
    return {"resposta": "\n".join(texto).strip(), "confirmacoes_pendentes": _pendentes(atual)}


@api.post("/sessoes", status_code=201)
async def criar_sessao(corpo: NovaSessao):
    sessao = await session_service.create_session(
        app_name=APP_NAME,
        user_id=_user_id(corpo.apartamento),
        state={"apartamento": corpo.apartamento},
    )
    return {"session_id": sessao.id}


@api.post("/sessoes/{session_id}/mensagens")
async def enviar_mensagem(session_id: str, corpo: NovaMensagem):
    sessao = await _obter_sessao(session_id)
    content = types.Content(role="user", parts=[types.Part(text=corpo.texto)])
    return await _executar(sessao, content)


@api.post("/sessoes/{session_id}/confirmacoes")
async def responder_confirmacao(session_id: str, corpo: RespostaConfirmacao):
    sessao = await _obter_sessao(session_id)
    async with _trava(session_id):
        sessao = await session_service.get_session(
            app_name=APP_NAME, user_id=sessao.user_id, session_id=session_id
        )
        if corpo.id not in {p["id"] for p in _pendentes(sessao)}:
            raise HTTPException(status_code=409, detail="Não há confirmação pendente com esse id")
    content = types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=corpo.id, name=CONFIRMACAO, response={"confirmed": corpo.confirmado}
                )
            )
        ],
    )
    return await _executar(sessao, content)


@api.get("/sessoes/{session_id}/eventos")
async def eventos(session_id: str):
    sessao = await _obter_sessao(session_id)
    return [ev.model_dump(mode="json", exclude_none=True, by_alias=True) for ev in sessao.events]


@api.get("/apartamentos/{apartamento}/reservas")
async def reservas(apartamento: str):
    return db.listar_reservas(apartamento)


@api.get("/apartamentos/{apartamento}/visitantes")
async def visitantes(apartamento: str):
    return db.listar_visitantes(apartamento)
