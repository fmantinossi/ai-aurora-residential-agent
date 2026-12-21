"""Consulta ao regulamento sob demanda (Garantia 4).

O texto nunca entra nas instruções nem no histórico inteiro: a tool abaixo
devolve só os poucos artigos mais relevantes do capítulo mais relevante.
"""

import re
import unicodedata
from functools import lru_cache

from .config import DADOS

_STOP = {
    "a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "em", "no", "na", "nos", "nas",
    "um", "uma", "que", "para", "por", "com", "se", "ao", "aos", "qual", "quais", "como",
    "posso", "pode", "podem", "eu", "meu", "minha", "ate", "sao", "ser", "tem", "tenho",
}


def _norm(txt: str) -> list[str]:
    txt = unicodedata.normalize("NFKD", txt.lower())
    txt = "".join(c for c in txt if not unicodedata.combining(c))
    palavras = re.findall(r"[a-z0-9]+", txt)
    # radical simples: tira plural para casar "domingos" com "domingo".
    return [p[:-1] if len(p) > 4 and p.endswith("s") else p for p in palavras if p not in _STOP]


@lru_cache(maxsize=1)
def _carregar() -> list[dict]:
    texto = (DADOS / "regulamento.md").read_text(encoding="utf-8")
    capitulos = re.split(r"(?m)^## ", texto)[1:]
    saida = []
    for cap in capitulos:
        titulo, _, corpo = cap.partition("\n")
        artigos = re.split(r"(?m)^(?=\*\*Art\. )", corpo.strip())
        itens = [a.strip() for a in artigos if a.strip().startswith("**Art.")]
        saida.append({"titulo": titulo.strip(), "artigos": itens})
    return saida


def _pontuar(consulta: set[str], texto: str) -> int:
    return len(consulta & set(_norm(texto)))


def consultar(assunto: str, max_artigos: int = 3) -> str:
    """Devolve os artigos mais relevantes ao assunto, de um único capítulo."""
    consulta = set(_norm(assunto))
    if not consulta:
        return ""
    capitulos = _carregar()
    # Título pesa mais: pergunta sobre "piscina" aponta para o capítulo da piscina.
    melhor, melhor_pontos = None, 0
    for cap in capitulos:
        pontos = 3 * _pontuar(consulta, cap["titulo"]) + sum(
            _pontuar(consulta, a) for a in cap["artigos"]
        )
        if pontos > melhor_pontos:
            melhor, melhor_pontos = cap, pontos
    if melhor is None:
        return ""
    ranque = sorted(melhor["artigos"], key=lambda a: _pontuar(consulta, a), reverse=True)
    escolhidos = [a for a in ranque[:max_artigos] if _pontuar(consulta, a) > 0]
    return f"{melhor['titulo']}\n\n" + "\n\n".join(escolhidos)
