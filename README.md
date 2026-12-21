# Residencial Aurora: assistente virtual com Google ADK

API em Python (FastAPI + Google ADK 2.17.1) que deixa o morador reservar o salão de festas, a churrasqueira e a quadra, cancelar as próprias reservas, autorizar visitantes e tirar dúvidas do regulamento. O modelo conduz a conversa; as regras ficam no código.

## Arquitetura

Um agente principal e três especialistas, ligados por transferência (`sub_agents`) em `aurora/agents.py`.

- **`aurora` (principal):** só conversa e roteia. Não tem tools de negócio e não recebe o regulamento nas instruções. Acionado pelo Runner a cada nova mensagem.
- **`especialista_reservas`:** reservar, cancelar, listar e checar disponibilidade. Tools: `listar_minhas_reservas`, `verificar_disponibilidade`, `reservar_area`, `cancelar_reserva`. Acionado por transferência do principal.
- **`especialista_visitantes`:** autorizar e listar visitantes. Tools: `listar_meus_visitantes`, `autorizar_visitante`. Acionado por transferência.
- **`especialista_regulamento`:** responde dúvidas com a tool `consultar_regulamento`. Acionado por transferência.

Por que assim: cada especialista enxerga só as tools do seu assunto (prompt menor, menos chance de o modelo errar de tool), e a confirmação de ações fica em quem as executa. A transferência (e não `AgentTool`) mantém a retomada da confirmação simples: o Runner devolve a resposta ao agente que pediu (`_find_agent_to_run`).

Outras peças: `aurora/db.py` (SQLite do condomínio), `aurora/regulamento.py` (busca por artigos), `aurora/api.py` (rotas, Runner, sessões).

## Garantias

1. **Cobrança ou acesso só com confirmação.** `aurora/agents.py`: `FunctionTool(tools.reservar_area, require_confirmation=tools._reserva_exige_confirmacao)` (só áreas com taxa > 0) e `FunctionTool(tools.autorizar_visitante, require_confirmation=True)`. O ADK não executa a tool até receber um `FunctionResponse` `adk_request_confirmation`. Em `aurora/api.py`, `_pendentes()` lê as pendências dos eventos da sessão e `responder_confirmacao()` devolve `409` se o `id` não estiver pendente (inclusive um já respondido); só então monta o `FunctionResponse` e retoma o Runner. "Já confirmei aqui" na conversa não chega a esse caminho.
2. **Cada sessão pertence a um apartamento.** `POST /sessoes` grava `state={"apartamento": ...}` (`aurora/api.py`, `criar_sessao`). Em `aurora/tools.py`, `_apartamento(tool_context)` lê o state; nenhuma tool tem parâmetro de apartamento. `verificar_disponibilidade` devolve só `livre`/`ocupada`, e `cancelar_reserva` filtra por apartamento da sessão e não revela reservas alheias.
3. **Nada se perde no reinício.** Sessões em `DatabaseSessionService` sobre SQLite (`aurora/api.py`), dados do condomínio em `estado/condominio.db` (`aurora/db.py`). A carga inicial só acontece com o banco vazio; reiniciar não restaura nada.
4. **Regulamento consultado, não carregado.** `aurora/regulamento.py: consultar()` escolhe o capítulo mais relevante e devolve até 3 artigos dele. Só esse trecho vira evento (resultado da tool); o texto inteiro nunca entra no histórico nem nas instruções.
5. **Dois moradores, uma reserva.** `aurora/db.py`: índice único parcial `ux_reserva_ativa` em `(area, data) WHERE status='ativa'`. `criar_reserva()` faz o INSERT numa transação `BEGIN IMMEDIATE`; se outra reserva entrou antes, o banco levanta `IntegrityError` e a tool devolve uma recusa normal. Cancelar marca `status='cancelada'` (não apaga), então os códigos (sequência `sequencia`) nunca se repetem.

## Como rodar

Pré-requisitos: [uv](https://docs.astral.sh/uv/), Python 3.12+ e uma chave do Google AI Studio.

```bash
cp .env.example .env     # preencha GOOGLE_API_KEY (AURORA_MODEL é opcional)
uv sync
uv run python -m aurora.restaurar   # restaura reservas, visitantes e apaga sessões
uv run python -m aurora             # sobe a API em http://localhost:8000
```

Variáveis do `.env`: `GOOGLE_API_KEY`, `GOOGLE_GENAI_USE_VERTEXAI=FALSE`, `AURORA_MODEL` (padrão `gemini-3.5-flash-lite`). Não há serviço externo: o armazenamento é SQLite em `estado/`.

Roteiro de verificação do avaliador (passos 1 a 14): `uv run python scripts/fluxo.py` com a API no ar.
