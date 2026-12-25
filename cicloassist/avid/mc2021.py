"""O Media Composer 2021 (sem a API gRPC) com a CARA do `MediaComposer` — para as operações do Assist rodarem iguais.

O `mcapi.MediaComposer()` entrega esta classe sozinho quando o MC aberto é o 21.x (a versão vem do EXECUTÁVEL, sem
precisar do canal). Cada pedido que as operações fazem pela API (`CreateBin`, `OpenBin`, `CloseBin`, `ImportFile`,
`GetListOfBinItems`, `GetOpenProjectInfo`, `DoCommand`…) vira o equivalente pelo canal interno (`avid/aro.py`). O que o
2021 não tiver levanta `McApiNaoImplementado` com o nome — nunca um resultado inventado.

Medidas: banco `plugins/avid-panel-sdk/aro-windows.md` (2026-12-01).
"""

from __future__ import annotations

import contextlib
import io
import logging
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

from . import aro
from .mcapi import ItemDeBin, McApiErro, McApiFechado, McApiNaoImplementado, MediaComposer, PASTA_DA_LIXEIRA

log = logging.getLogger(__name__)

#: `PRJ_PROJ_TYPE` do `.avp` → (fps num, den, largura, altura). É a MESMA tabela do `SEQUERNCE_FORMAT_TYPE` (banco
#: `transversal/operacoes.md`: 23,976 = 9 · 24 = 7 · 25 = 16 · 29,97 = 22 · 50 = 24; medido 16 num projeto 1080p/25
#: criado no 21.12.10). Tipo fora da tabela RECUSA — taxa chutada é timecode no lugar errado.
TIPOS_DE_PROJETO = {9: (24000, 1001), 7: (24, 1), 16: (25, 1), 22: (30000, 1001), 24: (50, 1)}

_CACHE: dict[str, tuple[float, bool]] = {}


def e_o_2021() -> bool:
    """O MC aberto é anterior ao 2023 (sem a API gRPC)? Pela versão do executável; guardado por 15 s."""
    if sys.platform != "win32":
        return False
    quando, valor = _CACHE.get("v", (0.0, False))
    if time.monotonic() - quando < 15.0:
        return valor
    valor = False
    try:
        aberto = aro._mc_aberto()
        v = aro._versao_do_arquivo(aberto[1]) if aberto else None
        valor = bool(v and int(v.split(".")[0]) < 23)
    except Exception as e:  # noqa: BLE001 — sem saber, fica o gRPC de sempre
        log.debug("versão do MC não lida: %s", e)
    _CACHE["v"] = (time.monotonic(), valor)
    return valor


#: a troca do `read_object` do pyavb é GLOBAL: duas leituras ao mesmo tempo (a vigia dos avisos e a operação, no começo
#: de todo Importar) devolviam o original no meio da leitura da outra — "Não importei …: b'Bins'" (2026-12-01, 2 de 9)
import threading as _threading

_TRAVA_DO_AVP = _threading.Lock()
_ATRIBUTOS: dict[tuple, dict] = {}


def atributos_do_projeto(avp: Path) -> dict:
    """Os `ATTR` do `.avp` (`PRJ_*`) pelo pyavb: o `.avp` é o formato da bin com o tipo `ATpj` no lugar de `ATob` e a
    raiz `Iprj`, que o pyavb não conhece (banco `protocolos/projeto-avid/`) — lido numa CÓPIA com o tipo trocado.

    Uma leitura por vez, guardada pelo (caminho, data, tamanho) do arquivo. ⚠️ O MC REGRAVA o `.avp` e muda a ordem dos
    objetos (o `ATTR` do PRODUCAO-A foi do 105 de 183 ao 137 de 253 no mesmo dia): sem o `PRJ_PROJ_TYPE`, lê de novo
    uma vez (o MC pode estar no meio da gravação)."""
    with _TRAVA_DO_AVP:
        for tentativa in range(2):
            try:
                st = avp.stat()
                chave = (str(avp), st.st_mtime_ns, st.st_size)
            except OSError:
                chave = None
            if chave in _ATRIBUTOS:
                return dict(_ATRIBUTOS[chave])
            attrs = _ler_atributos(avp)
            if "PRJ_PROJ_TYPE" in attrs:
                if chave:
                    _ATRIBUTOS.clear()
                    _ATRIBUTOS[chave] = attrs
                return dict(attrs)
            time.sleep(0.5)
        return attrs


def _ler_atributos(avp: Path) -> dict:
    import avb
    import avb.file as _af

    dados = avp.read_bytes()
    i = dados.find(b"jpTA")
    if i < 0:
        raise McApiErro(f"o arquivo do projeto não tem o cabeçalho esperado: {avp.name}")
    copia = Path(tempfile.gettempdir()) / f"ciclo_avp_{os.getpid()}.avb"
    copia.write_bytes(dados[:i] + b"boTA" + dados[i + 4:])

    class _LeitorDoAvp(_af.AVBFile):
        """O `AVBFile` que pula o objeto que o pyavb não lê (a raiz `Iprj`, NotImplementedError; `KeyError b'Bins'`…).
        ⛔ Uma SUBCLASSE, nunca a troca do `read_object` global: a troca valia para todas as threads, e duas leituras
        juntas (a vigia dos avisos + a operação, no começo de todo Importar) davam "Não importei …: b'Bins'" (2026-12-01)."""

        def read_object(self, indice, *a, **k):
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    return super().read_object(indice, *a, **k)
            except Exception:  # noqa: BLE001 — objeto ilegível: pula
                return None

    attrs: dict = {}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            f = _LeitorDoAvp(str(copia))
        try:
            # ⛔ Todos os objetos, não os 63 primeiros: no projeto criado no 24.6 (PRODUCAO-A, 183 objetos) os `PRJ_*`
            #    estão no 105, e o 2021 recusava o projeto como "formato não medido" (2026-12-01, arrasto para a Carta)
            for j in range(1, len(f.object_positions)):
                o = f.read_object(j)
                if o is not None and type(o).__name__ == "Attributes":
                    attrs.update({k: v for k, v in dict(o).items() if isinstance(v, (int, str))})
                    if "PRJ_PROJ_TYPE" in attrs:
                        break
        finally:
            f.close()
    finally:
        try:
            copia.unlink()
        except OSError:
            pass
    return attrs


class MediaComposer2021(MediaComposer):
    """O MC 21.12 (Windows) pelo canal interno. Use como context manager, igual ao `MediaComposer`."""

    def __enter__(self) -> "MediaComposer2021":
        return self

    def __exit__(self, *_) -> None:
        return None

    def _ligar(self) -> None:
        if not aro.garantir():
            raise McApiFechado("o canal interno do Media Composer 2021 não ligou (o MC está aberto num projeto?)")

    # ── as perguntas ─────────────────────────────────────────────────────────

    def esta_vivo(self) -> bool:
        try:
            self._ligar()
            return aro.versao_do_mc() is not None
        except McApiErro:
            return False

    def info(self) -> dict:
        self._ligar()
        v = aro.versao_do_mc() or (21, 0)
        return {"nome": "Avid Media Composer", "versao": f"{v[0]}.{v[1]}", "sdk": "ARO", "licenca": "",
                "ocupado": False}

    def projeto(self, recarregar: bool = False) -> dict:
        if self._projeto is not None and not recarregar:
            return self._projeto
        self._ligar()
        avp = aro.caminho_do_projeto()
        if not avp:
            raise McApiErro("o Media Composer não tem projeto aberto")
        attrs = atributos_do_projeto(avp)
        tipo = attrs.get("PRJ_PROJ_TYPE")
        if tipo not in TIPOS_DE_PROJETO:
            raise McApiNaoImplementado(f"formato de projeto {tipo} ainda não medido no 2021 (só 23,976/24/25/29,97/50)")
        num, den = TIPOS_DE_PROJETO[tipo]
        largura = int(attrs.get("PRJ_HDRASTER_WIDTH") or 1920)
        self._projeto = {"caminho": str(avp.parent), "tipo": tipo, "largura": largura,
                         "altura": {1920: 1080, 1280: 720, 3840: 2160, 4096: 2160}.get(largura, 1080),
                         "fps": {"num": num, "den": den}, "fps_aprox": round(num / den, 3),
                         # ⚠️ drop-frame não está nos PRJ_* lidos: o 29,97 fica como NÃO drop (a operação de som
                         #   recusa drop-frame de qualquer jeito)
                         "drop_frame": False}
        return self._projeto

    def bins(self, incluir_lixeira: bool = False) -> list[str]:
        raiz = Path(self.projeto()["caminho"])
        # ⛔ os `._*` são o AppleDouble do macOS no exFAT (o SSD viaja), não bins: listados, o pop-up do Importar mostrava
        #    "._02_OC_EDITS" ao lado de "02_OC_EDITS" (2026-12-01)
        caminhos = [str(p) for p in sorted(raiz.rglob("*.avb")) if not p.name.startswith("._")]
        return caminhos if incluir_lixeira else [c for c in caminhos if not self.esta_na_lixeira(c)]

    def itens_da_bin(self, bin_relativa: str, tipos: tuple[str, ...] = ("masterClips",),
                     apenas_selecionados: bool = False) -> list[ItemDeBin]:
        """O que a bin MOSTRA, ao vivo (a importação é acompanhada por aqui). Abre a bin se estiver fechada."""
        self._ligar()
        nome = Path(bin_relativa).stem
        jan = aro._janela_da_bin(nome)
        if not jan:
            raise McApiErro(f"Bin is not open: {bin_relativa}")
        metodo = "GetSelectedMobs" if apenas_selecionados else "GetDisplayedMobs"
        ids = [int(x) for x in re.findall(r"OUT\[12\] obj \S+ = (\d+)", aro._chamar("BinWindow", metodo, jan) or "")]
        itens: list[ItemDeBin] = []
        for i in dict.fromkeys(ids):
            if not self._do_tipo(i, tipos):
                continue
            urn = aro._mobid_do_objeto(i)
            m = re.search(r'"name" = "(.*)"', aro._chamar("AComponent", "GetName", i) or "")
            if urn:
                itens.append(ItemDeBin(nome=m.group(1) if m else "", mob_id=para_api(urn),
                                       selecionado=apenas_selecionados))
        return itens

    def _do_tipo(self, obj: int, tipos: tuple[str, ...]) -> bool:
        """`masterClips` × `sequences` pelo `AComponent.IsTrackGroup` + o tipo do grupo (sequência = tipo 0, o
        mesmo critério da leitura da seleção). Outros pedidos (`AllTypes`, subclipes…) passam tudo."""
        if not tipos or "AllTypes" in tipos or not ({"masterClips", "sequences"} & set(tipos)):
            return True
        tp = re.search(r'OUT\[13\] \([^,]+, (\d+), "type"', aro._chamar("AComponent", "GetType", obj) or "")
        e_sequencia = bool(tp and tp.group(1) == "0" and "MOB" in (aro._comando(f"MOBID {obj}") or "")
                           and self._e_composicao(obj))
        return ("sequences" in tipos and e_sequencia) or ("masterClips" in tipos and not e_sequencia)

    @staticmethod
    def _e_composicao(obj: int) -> bool:
        r = aro._chamar("global", "GetMobType", 0, mob=obj) or ""
        m = re.search(r'"(?:type|mobType)" = "?(\w+)', r)
        return bool(m and m.group(1).lower() in ("composition", "sequence", "compositionmob", "1"))

    # ── os pedidos pelo nome do RPC ─────────────────────────────────────────

    def _chamar(self, metodo: str, _timeout: float | None = None, **campos):
        self._ligar()
        if metodo == "GetAppInfo":
            i = self.info()
            return SimpleNamespace(body=SimpleNamespace(app_name=i["nome"], app_version=i["versao"],
                                                        sdk_version=i["sdk"], license_type="", app_busy_status=False))
        try:
            if metodo == "CreateBin":
                aro.criar_bin(str(campos.get("bin_name") or ""), str(campos.get("folder_path") or ""))
            elif metodo == "OpenBin":
                aro.abrir_bin(str(campos.get("bin_path") or ""))
            elif metodo == "CloseBin":
                aro.fechar_bin(str(campos.get("bin_path") or ""))
            elif metodo == "ImportFile":
                destino = Path(str(campos.get("destination_bin") or "")).stem
                r = aro.importar([str(campos.get("file_path") or "")], destino, prazo=float(_timeout or 180))
                if not r.get("ok") and "não ganhou nada" not in str(r.get("erro") or ""):
                    raise McApiErro(r.get("erro") or "a importação não aconteceu")
            elif metodo == "DoCommand":
                cid = int(campos.get("commandId") or 0)
                aro.salvar() if cid == 1004 else aro.comando(cid)
            else:
                raise McApiNaoImplementado(f"{metodo} não existe no Media Composer 2021 (sem a API gRPC)")
        except RuntimeError as e:
            raise McApiErro(str(e)) from None
        return SimpleNamespace(body=SimpleNamespace())

    def colunas_do_mob(self, mob_id: str) -> dict[str, str]:
        """O `Name` de um MobID (a grafia do ARRASTO ou da API) pelas `.avb` do projeto: o 2021 não tem o `GetMobInfo`.

        ⭐ É o que dá nome ao chip do chat quando o editor arrasta do MC 2021 (2026-12-01: o arrasto traz o MobID pelo
        `asset-list-extended+json`, e sem isto o chip saía "060a2b34…"). Só o nome: as outras colunas da bin não se
        leem do disco com a mesma garantia (a `Tracks` é calculada pela interface)."""
        urn = de_api(mob_id)
        if not urn:
            return {}
        achado = aro.mobs_nas_bins(Path(self.projeto()["caminho"]), [urn]).get(urn)
        return {"Name": achado["nome"]} if achado and achado.get("nome") else {}

    def _fluxo(self, metodo: str, _timeout: float | None = None, **campos) -> list:
        if metodo == "GetMobInfo":
            return []        # ⚠️ as colunas da bin ainda não vêm pelo canal: a conferência de Offline não acusa
        raise McApiNaoImplementado(f"{metodo} não existe no Media Composer 2021 (sem a API gRPC)")


def para_api(urn: str) -> str:
    """URN do pyavb → a forma da API (26-6-16-12-4; os mesmos 64 dígitos, agrupados)."""
    h = urn.lower().replace("urn:smpte:umid:", "").replace(".", "")
    return f"{h[:26]}-{h[26:32]}-{h[32:48]}-{h[48:60]}-{h[60:]}"


def de_api(mob_id: str) -> str | None:
    """A forma da API/do arrasto (os 64 hex agrupados por hífens) → a URN do pyavb (`urn:smpte:umid:` + 8 grupos de 8).
    O inverso de `para_api`; os mesmos 64 dígitos na mesma ordem (banco, avid-panel-sdk/arrastar.md)."""
    h = "".join(c for c in str(mob_id or "").lower().replace("urn:smpte:umid:", "") if c in "0123456789abcdef")
    if len(h) != 64:
        return None
    return "urn:smpte:umid:" + ".".join(h[i:i + 8] for i in range(0, 64, 8))


__all__ = ["MediaComposer2021", "e_o_2021", "para_api", "de_api","atributos_do_projeto", "PASTA_DA_LIXEIRA"]
