"""O Media Composer 2021 (sem a API gRPC) com a CARA do `MediaComposer` — para o Sincronizar rodar igual.

O `mcapi.MediaComposer()` entrega esta classe sozinho quando o MC aberto é o 21.x (a versão vem do EXECUTÁVEL). O desenho:
- a LEITURA sai do DISCO — o MC salva as bins (pedido ao núcleo) e as `.avb` são lidas pelo `leitura.abrir` (o mesmo
  leitor do Órbita, com o conserto do áudio de música): itens das bins, as colunas que o Órbita usa (`Name`, `Tracks`,
  `Frame Count Duration`, `Drive`, `Source Path`/`Source File`), a bin de um mob;
- as AÇÕES vão ao núcleo do Ciclo Assist (`POST /nucleo/avid/aro/fazer`) — só o Assist fala com o MC: salvar, abrir e
  fechar bin, carregar no Record.
O que o 2021 não tiver levanta `McApiError` com o nome — nunca um resultado inventado.

Banco: `plugins/avid-panel-sdk/aro-windows.md` (2026-12-01).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

from .mcapi import BinItem, McApiError, MediaComposer

_CACHE: dict[str, tuple[float, bool]] = {}
#: as colunas de master, como o MC as mostra (o Órbita lê estas)
_TIPOS_DE_ESSENCIA = {"picture": "V", "sound": "A"}


def e_o_2021() -> bool:
    """O MC aberto é anterior ao 2023 (sem a API gRPC)? Pela versão do executável; guardado por 15 s."""
    if sys.platform != "win32":
        return False
    quando, valor = _CACHE.get("v", (0.0, False))
    if time.monotonic() - quando < 15.0:
        return valor
    valor = False
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-Process AvidMediaComposer -ErrorAction SilentlyContinue | Select-Object -First 1)"
                            ".MainModule.FileVersionInfo.FileMajorPart"],
                           capture_output=True, text=True, timeout=15, creationflags=0x08000000)
        v = (r.stdout or "").strip()
        valor = v.isdigit() and int(v) < 23
    except (OSError, subprocess.SubprocessError):
        valor = False
    _CACHE["v"] = (time.monotonic(), valor)
    return valor


def para_api(urn: str) -> str:
    """URN do pyavb → a forma da API (26-6-16-12-4; os mesmos 64 dígitos, agrupados)."""
    h = str(urn).lower().replace("urn:smpte:umid:", "").replace(".", "")
    return f"{h[:26]}-{h[26:32]}-{h[32:48]}-{h[48:60]}-{h[60:]}"


def _chave(mob_id: str) -> str:
    """Qualquer forma de MobID → os 64 dígitos (a mesma ordem na URN e na forma da API)."""
    return "".join(c for c in str(mob_id).lower().replace("urn:smpte:umid:", "") if c in "0123456789abcdef")


class MediaComposer2021(MediaComposer):
    """O MC 21.12 (Windows) para o Sincronizar. Use como context manager, igual ao `MediaComposer`."""

    def __init__(self, *a, **k) -> None:
        super().__init__(*a, **k)
        self._salvo_em = 0.0

    def __enter__(self) -> "MediaComposer2021":
        return self

    def __exit__(self, *exc) -> None:
        return None

    # ── o fio até o núcleo ──────────────────────────────────────────────────

    def _fazer(self, op: str, prazo: float = 180.0, **args):
        from .canal_do_nucleo import ASSIST_FORA, HEADER, NAO_PROVOU, PORTA_DO_NUCLEO, nucleo_provado, pasta_do_ciclo

        try:
            tok = (pasta_do_ciclo() / "plugin-token").read_text(encoding="utf-8").strip()
        except OSError:
            raise McApiError(ASSIST_FORA) from None
        if not nucleo_provado(tok, PORTA_DO_NUCLEO):
            raise McApiError(NAO_PROVOU.format(porta=PORTA_DO_NUCLEO))
        req = urllib.request.Request(f"http://127.0.0.1:{PORTA_DO_NUCLEO}/nucleo/avid/aro/fazer",
                                     data=json.dumps({"op": op, "args": args}).encode(), method="POST",
                                     headers={"Content-Type": "application/json", HEADER: tok})
        try:
            with urllib.request.urlopen(req, timeout=prazo) as r:
                resp = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                erro = json.loads(e.read() or b"{}").get("erro")
            except ValueError:
                erro = None
            raise McApiError(erro or f"o Ciclo Assist recusou {op} ({e.code})") from None
        except (OSError, ValueError):
            raise McApiError(ASSIST_FORA) from None
        if not resp.get("ok"):
            raise McApiError(resp.get("erro") or f"{op} falhou no Media Composer 2021")
        return resp.get("r")

    def _salvar_antes_de_ler(self) -> None:
        """O disco igual ao MC antes de ler (uma vez a cada 3 s: uma leitura de várias bins salva uma vez só)."""
        if time.monotonic() - self._salvo_em > 3.0:
            self._fazer("salvar")
            self._salvo_em = time.monotonic()

    # ── as perguntas ─────────────────────────────────────────────────────────

    def esta_vivo(self) -> bool:
        try:
            return bool(self._fazer("versao", prazo=20))
        except McApiError:
            return False

    def info(self) -> dict:
        v = self._fazer("versao", prazo=20) or [21, 0]
        return {"app": "Avid Media Composer", "version": f"{v[0]}.{v[1]}", "sdk": "ARO", "license": ""}

    def projeto(self, recarregar: bool = False) -> dict:
        if self._projeto is None or recarregar:
            p = self._fazer("projeto", prazo=30)
            self._projeto = {"path": p["path"], "type": "", "width": 0, "height": 0}
        return self._projeto

    def bins(self, flags=("AllTypes",), incluir_lixeira: bool = False) -> list[str]:
        raiz = Path(self.projeto()["path"])
        caminhos = [str(p) for p in sorted(raiz.rglob("*.avb"))]
        return caminhos if incluir_lixeira else [c for c in caminhos if not self.esta_na_lixeira(c)]

    def _absoluto(self, bin_relativo: str) -> Path:
        p = Path(bin_relativo)
        p = p if p.is_absolute() else Path(self.projeto()["path"]) / p
        return p if p.suffix.lower() == ".avb" else p.with_name(p.name + ".avb")

    def itens_da_bin(self, bin_relativo: str, flags=("masterClips",),
                     apenas_selecionados: bool = False) -> list[BinItem]:
        if apenas_selecionados:
            raise McApiError("a seleção da bin não existe no Media Composer 2021 por este caminho")
        from .leitura import abrir

        self._salvar_antes_de_ler()
        caminho = self._absoluto(bin_relativo)
        if not caminho.is_file():
            raise McApiError(f"Bin is not open: {bin_relativo}")
        quer = {f if isinstance(f, str) else "" for f in flags}
        tipos = set()
        if not quer or "AllTypes" in quer:
            tipos = {"MasterMob", "CompositionMob"}
        if "masterClips" in quer:
            tipos.add("MasterMob")
        if "sequences" in quer:
            tipos.add("CompositionMob")
        itens = []
        with abrir(str(caminho)) as f:
            for it in f.content.items:
                mob = it.mob
                if not getattr(it, "user_placed", True) or getattr(mob, "mob_type", "") not in tipos:
                    continue
                itens.append(BinItem(name=str(mob.name or ""), mob_id=para_api(str(mob.mob_id))))
        return itens

    def _master_no_disco(self, mob_id: str):
        """(arquivo da bin, colunas) do master pelo disco — a bin em que ele está VISÍVEL, de preferência."""
        from .leitura import abrir

        self._salvar_antes_de_ler()
        alvo = _chave(mob_id)
        reserva = None
        for b in self.bins():
            try:
                with abrir(b) as f:
                    por_id = {_chave(str(m.mob_id)): m for m in f.content.mobs}
                    for it in f.content.items:
                        mob = it.mob
                        if _chave(str(mob.mob_id)) != alvo:
                            continue
                        colunas = self._colunas(mob, por_id)
                        if getattr(it, "user_placed", True):
                            return b, colunas
                        reserva = reserva or (b, colunas)
            except Exception:  # noqa: BLE001 — bin estragada não derruba a busca nas outras
                continue
        return reserva or (None, {})

    def _colunas(self, mob, por_id: dict) -> dict[str, str]:
        contagem: dict[str, list[int]] = {"V": [], "A": []}
        duracao = None
        arquivo = None
        for t in mob.tracks:
            letra = _TIPOS_DE_ESSENCIA.get(getattr(t.component, "media_kind", ""))
            if not letra:
                continue
            contagem[letra].append(int(getattr(t, "index", 0) or len(contagem[letra]) + 1))
            if duracao is None or letra == "V":
                try:
                    duracao = int(t.component.length)
                except Exception:  # noqa: BLE001
                    pass
            arquivo = arquivo or self._locator(t.component, por_id)
        partes = []
        for letra in ("V", "A"):
            idx = sorted(contagem[letra])
            if idx:
                partes.append(f"{letra}{idx[0]}" if len(idx) == 1 else f"{letra}{idx[0]}-{idx[-1]}")
        col = {"Name": str(mob.name or ""), "Tracks": " ".join(partes),
               "Frame Count Duration": str(duracao) if duracao is not None else "", "Drive": self._drive()}
        if arquivo and "avid mediafiles" not in arquivo.lower():
            # ⭐ só mídia LINKADA tem arquivo de origem; a gerenciada (OP-Atom) segue pelo plano B do Órbita (o UMID)
            col["Source Path"], col["Source File"] = os.path.dirname(arquivo), os.path.basename(arquivo)
        return col

    @staticmethod
    def _locator(componente, por_id: dict) -> str | None:
        """O caminho que o mob de arquivo guarda (`locator`), descendo o SourceClip do master."""
        try:
            fonte = por_id.get(_chave(str(componente.mob_id)))
            d = getattr(fonte, "descriptor", None)
            for loc in (getattr(d, "locator", None) or []):
                p = getattr(loc, "path_utf8", None) or getattr(loc, "path", None)
                if p:
                    return str(p)
        except Exception:  # noqa: BLE001
            return None
        return None

    @staticmethod
    def _drive() -> str:
        """A coluna `Drive` como o MC a escreve no Windows (`RÓTULO (D:)`): o volume com `Avid MediaFiles`.
        ⚠️ Um volume só (o primeiro achado): com mídia gerenciada em DOIS volumes, o plano B varre só um."""
        from .masters import unidades_por_rotulo

        for rotulo, raiz in unidades_por_rotulo().items():
            if (Path(raiz) / "Avid MediaFiles").is_dir():
                return f"{rotulo.upper()} ({str(raiz)[:2]})"
        return ""

    def colunas_do_master(self, mob_id_api: str, todas: bool = False) -> dict[str, str]:
        return self._master_no_disco(mob_id_api)[1]

    def duracao_do_master(self, mob_id_api: str) -> int | None:
        v = self.colunas_do_master(mob_id_api).get("Frame Count Duration") or ""
        return int(v) if v.isdigit() else None

    def bin_do_mob(self, mob_id_api: str) -> str | None:
        return self._master_no_disco(mob_id_api)[0]

    # ── as ações (pelo núcleo) ───────────────────────────────────────────────

    def abrir_bin(self, caminho: str) -> None:
        self._fazer("abrir_bin", caminho=str(self._absoluto(caminho)))

    def gravar_bin_fechando(self, caminho_absoluto: str) -> None:
        """⛔ No 2021 fechar NÃO grava a bin escrita por fora (ela abre "limpa"): o núcleo a deixa modificada e salva
        (`aro.gravar_bin`, medido 7 KB → 158 KB)."""
        r = self._fazer("gravar_bin", caminho=str(caminho_absoluto))
        self._salvo_em = time.monotonic()
        if r and r.get("antes") == r.get("depois"):
            raise McApiError(f"o Media Composer não gravou {Path(caminho_absoluto).name}")

    def salvar_bin_ativa(self) -> bool:
        """`False` de propósito: no 2021 não há "a bin ativa" pela API, e o Save All não grava a bin escrita por fora
        — quem chama cai no `gravar_bin_fechando(bin)`, que grava AQUELA bin."""
        self._fazer("salvar")
        self._salvo_em = time.monotonic()
        return False

    def carregar_no_monitor(self, mob_ids: list[str], destino: str = "Record") -> None:
        if destino != "Record" or not mob_ids:
            raise McApiError(f"carregar no {destino} não existe no Media Composer 2021 por este caminho")
        b = self.bin_do_mob(mob_ids[0])
        if not b:
            raise McApiError("a sequência não está em nenhuma bin salva do projeto")
        self._fazer("carregar_no_record", urn=mob_ids[0] if mob_ids[0].startswith("urn:") else
                    _urn_de(mob_ids[0]), bin_nome=Path(b).stem)

    def _chamar(self, metodo: str, **campos):
        if metodo == "GetAppInfo":
            i = self.info()
            return SimpleNamespace(body=SimpleNamespace(app_name=i["app"], app_version=i["version"],
                                                        sdk_version=i["sdk"], license_type=""))
        if metodo == "DoCommand":
            cid = int(campos.get("commandId") or 0)
            self._fazer("salvar") if cid in (1004, self._SALVAR_BIN) else self._fazer("comando", id_do_comando=cid)
            return SimpleNamespace(body=SimpleNamespace())
        raise McApiError(f"{metodo} não existe no Media Composer 2021 (sem a API gRPC)")

    def _fluxo(self, metodo: str, **campos):
        raise McApiError(f"{metodo} não existe no Media Composer 2021 (sem a API gRPC)")


def _urn_de(mob_id: str) -> str:
    h = _chave(mob_id)
    return "urn:smpte:umid:" + ".".join(h[i:i + 8] for i in range(0, 64, 8))
