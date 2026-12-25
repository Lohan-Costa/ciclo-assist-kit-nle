"""A FORMA do que se lê da pasta da Carta: o que não tem a forma certa fica de fora, sem derrubar o resto
(2026-12-24, vermelho × azul, a frente "arquivos e Carta hostis").

⛔ A pasta da Carta é escrita por outras ilhas (e por quem tiver a pasta). Dois jeitos de ela atacar quem a abre:

- **um texto que vira caminho:** o `arquivo` de uma entrada, o `id` da bin e o `bloco` dos vetores eram colados num
  `Path`. Com `\\\\host\\share`, só OLHAR a bin já procurava o host (no Windows isso abre sessão SMB e entrega o hash do
  editor); com `../..`, a cópia da versão era gravada fora da Carta. `rede.py` cobre o caminho da MÍDIA; estes são nomes, e
  nome não tem barra.
- **um valor do tipo errado:** UMA linha do diário com `ts` numérico, ou uma entrada com `id` em lista, levantava exceção
  no meio da leitura e a Carta inteira deixava de abrir, para todo mundo.

Aqui só se responde sim ou não; quem lê decide o que faz com o que ficou de fora (a bin guarda em `ilegiveis`: nada se perde).
"""

from __future__ import annotations

_TEXTO = ("id", "fato", "midia", "vinculo", "item", "ts", "forma", "maquina", "camada")


def nome_simples(s: object) -> bool:
    """`s` é o nome de UM arquivo ou pasta: não sobe, não desce, não escolhe disco nem rede. Pela forma, sem tocar em nada."""
    return (isinstance(s, str) and 0 < len(s) <= 255 and not any(c in "/\\:" or ord(c) < 32 for c in s)
            and s == s.rstrip(" .") and bool(s.strip()))


def fato(f: object) -> bool:
    """Uma linha de diário (o das formas ou o da análise) que se pode ordenar e indexar."""
    if not isinstance(f, dict) or not isinstance(f.get("fato"), str) or not f["fato"]:
        return False
    if any(f.get(k) is not None and not isinstance(f[k], str) for k in _TEXTO):
        return False
    if f.get("arquivo") is not None and not isinstance(f["arquivo"], str):
        return False
    if not _angulos(f):
        return False
    a = f.get("arquivos")
    return a is None or (isinstance(a, list) and all(isinstance(x, str) for x in a))


def _angulos(d: dict) -> bool:
    return not any(isinstance(d.get(k), (dict, list)) for k in ("angulo", "angulo_do_som"))


def _dicio(v: object, textos: tuple = (), numeros: tuple = ()) -> bool:
    return v is None or (isinstance(v, dict) and all(v.get(k) is None or isinstance(v[k], str) for k in textos)
                         and all(v.get(k) is None or isinstance(v[k], (int, float)) for k in numeros))


def _numeros(d: dict) -> bool:
    """Todo campo em quadros (`…_q`) é número, ou não está."""
    return all(v is None or (isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e15)
               for k, v in d.items() if isinstance(k, str) and k.endswith("_q"))


def _lugar(v: object) -> bool:
    """Um pedaço de item: aponta uma mídia ou outro item, pelo id."""
    return (isinstance(v, dict) and all(v.get(k) is None or isinstance(v[k], str) for k in ("midia", "item", "nome"))
            and _numeros(v) and _angulos(v))


def _listas(v: object) -> bool:
    return isinstance(v, list) and all(isinstance(x, dict) for x in v)


def dados(d: object) -> bool:
    """O `.ref.json`/`.item.json` guardado numa entrada. Sem `nome` serve: a bin lhe dá o do arquivo."""
    if not (isinstance(d, dict) and nome_simples(d.get("id")) and isinstance(d.get("nome", ""), str)):
        return False
    if not (_dicio(d.get("identidade"), ("tipo",), ("quadros",)) and _dicio(d.get("entrou_por"), ("nle",))
            and _numeros(d) and _angulos(d)):
        return False
    tipo = d.get("tipo")
    if tipo is not None and not isinstance(tipo, str):
        return False
    if tipo == "recorte":
        return _lugar(d)
    if tipo == "sincronizado":
        return _lugar(d.get("imagem")) and _lugar(d.get("som"))
    if tipo == "grupo":
        return _listas(d.get("fontes")) and all(map(_lugar, d["fontes"]))
    if tipo == "sequencia":
        trilhas = d.get("trilhas", [])
        return _listas(trilhas) and all(_listas(t.get("clipes", [])) and all(map(_lugar, t.get("clipes", []))) for t in trilhas)
    return True


def entrada(e: object) -> bool:
    """Uma entrada da bin: `{"arquivo", "oculta", "dados"}`."""
    return isinstance(e, dict) and nome_simples(e.get("arquivo")) and dados(e.get("dados"))
