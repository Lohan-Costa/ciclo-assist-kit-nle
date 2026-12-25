"""O Media Composer 2021 (sem a API gRPC) com a CARA do `MediaComposer` — para o relink rodar sem mudar uma linha.

O relink (`relink_avb.aplicar`, `trazer_video`, `Acoes`) pede ao MC: criar bin, `LinkFile`, abrir e fechar bin, salvar
e pôr a timeline no Record. No 2021 não há a API; o Ciclo Assist faz cada uma por DENTRO do MC (o ARO, a biblioteca
dele injetada) — e só ele fala com o MC: esta classe manda cada operação ao núcleo (`POST /nucleo/avid/aro/fazer`).
O que o relink pedir e o 2021 não tiver levanta `McApiNaoImplementado` com o nome — nunca um resultado inventado.

Medidas e receitas: banco `plugins/avid-panel-sdk/aro-windows.md` §"O LINK SEM COORDENADA DE FOTO" (2026-12-01).
"""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

from .acoes import CMD_SAVE
from .mcapi import McApiError, McApiIndisponivel, McApiNaoImplementado, MediaComposer

log = logging.getLogger("delapraca.avid.mc2021")

#: o que este adaptador atende (o `tem()` do relink pergunta por nome de RPC)
RPCS_2021 = frozenset({"GetAppInfo", "GetOpenProjectInfo", "DoCommand", "CreateBin", "LinkFile", "OpenBin", "CloseBin",
                       "GetBinFromMob", "LoadMobsIntoViewer", "MakeViewerActive"})

#: o link pelo Source Browser leva ~0,5–3 s por arquivo; o prazo cobre bin grande ao salvar/fechar
PRAZO_S = 180.0


def para_urn(mob_id: str) -> str:
    """Qualquer forma de MobID (a da API, 26-6-16-12-4, ou a URN) → a URN do pyavb, a chave do lado do Assist."""
    s = (mob_id or "").strip()
    if s.lower().startswith("urn:smpte:umid:"):
        return s
    from avb.mobid import MobID

    from .mcapi import mob_id_para_pyavb

    return str(MobID(bytes_le=bytes.fromhex(mob_id_para_pyavb(s))))


def para_api(urn: str) -> str:
    """URN do pyavb → a forma da API (os mesmos 64 dígitos, outro agrupamento — `sessao_export.mob_id_da_api`)."""
    from aaf.masters import chave_mob

    h = chave_mob(urn)
    return f"{h[:26]}-{h[26:32]}-{h[32:48]}-{h[48:60]}-{h[60:]}"



def _nome_da_bin(caminho) -> str:
    """O nome da bin (sem pasta nem `.avb`) de um caminho do Windows OU do Mac: `Path` no Mac não separa a `\\`
    (o `D:\\P\\LAB\\REL\\REL_SEQ` virava o nome inteiro, medido no teste rodado no Mac em 2026-12-10)."""
    from pathlib import PureWindowsPath
    return PureWindowsPath(str(caminho)).stem

class MediaComposer2021(MediaComposer):
    """O MC 21.12 (Windows) pelo núcleo do Ciclo Assist. Use como context manager, igual ao `MediaComposer`."""

    def __init__(self, timeout: float = PRAZO_S) -> None:
        super().__init__(timeout=timeout)
        self._ultima_bin: str | None = None
        self._linkou = False
        self._nomes: dict[str, str] = {}  # mob_id da API → nome lido ao vivo (o Record)

    def __enter__(self) -> "MediaComposer2021":
        return self

    def __exit__(self, *exc) -> None:
        # o Source Browser que o link abriu sai no fim da operação (o que o editor tinha aberto, o núcleo deixa)
        if self._linkou:
            self._linkou = False
            try:
                self._fazer("fechar_source_browser")
            except McApiError as e:
                log.info("o Source Browser ficou aberto: %s", e)
        return None

    # ── o fio até o núcleo ──────────────────────────────────────────────────

    def _fazer(self, op: str, **args):
        from .canal_do_nucleo import ASSIST_FORA, HEADER, NAO_PROVOU, PORTA_DO_NUCLEO, nucleo_provado, pasta_do_ciclo

        try:
            tok = (pasta_do_ciclo() / "plugin-token").read_text(encoding="utf-8").strip()
        except OSError:
            raise McApiIndisponivel(ASSIST_FORA) from None
        if not nucleo_provado(tok, PORTA_DO_NUCLEO):
            raise McApiIndisponivel(NAO_PROVOU.format(porta=PORTA_DO_NUCLEO))
        req = urllib.request.Request(
            f"http://127.0.0.1:{PORTA_DO_NUCLEO}/nucleo/avid/aro/fazer",
            data=json.dumps({"op": op, "args": args}).encode(), method="POST",
            headers={"Content-Type": "application/json", HEADER: tok})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                resp = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                erro = json.loads(e.read() or b"{}").get("erro")
            except ValueError:
                erro = None
            raise McApiError(erro or f"o Ciclo Assist recusou {op} ({e.code})") from None
        except (OSError, ValueError):
            raise McApiIndisponivel(ASSIST_FORA) from None
        if not resp.get("ok"):
            raise McApiError(resp.get("erro") or f"{op} falhou no Media Composer 2021")
        return resp.get("r")

    # ── o que o relink chama direto ─────────────────────────────────────────

    def esta_vivo(self) -> bool:
        try:
            return bool(self._fazer("versao"))
        except McApiError:
            return False

    def rpcs(self) -> frozenset[str] | None:
        return RPCS_2021

    def tem(self, metodo: str) -> bool:
        return metodo in RPCS_2021

    def info(self) -> dict:
        v = self._fazer("versao") or [0, 0]
        return {"app": "Avid Media Composer", "version": f"{v[0]}.{v[1]}", "sdk": "ARO", "license": ""}

    def projeto(self, recarregar: bool = False) -> dict:
        if self._projeto is None or recarregar:
            p = self._fazer("projeto")
            self._projeto = {"path": p["path"], "type": "", "width": 0, "height": 0}
        return self._projeto

    def abrir_bin(self, caminho: str) -> None:
        self._fazer("abrir_bin", caminho=str(caminho))
        self._ultima_bin = _nome_da_bin(caminho)

    def fechar_bin(self, caminho: str) -> None:
        self._fazer("fechar_bin", caminho=str(caminho))

    def bin_do_mob(self, mob_id_api: str) -> str | None:
        try:
            return self._fazer("bin_do_mob", urn=para_urn(mob_id_api))
        except (McApiError, ValueError):
            return None

    def sequencia_no_record(self) -> dict | None:
        """A timeline do monitor Record (o botão "Carregar a sequência aberta"): o núcleo lê o `MonPane.GetMob` por
        dentro. Sem quadro nem TC (o 2021 não os dá por aqui); o nome vem junto e fica guardado para o
        `colunas_do_master` — a sequência recém-importada ainda não está em bin salva."""
        r = self._fazer("sequencia_no_record")
        if not r:
            return None
        mob_id = para_api(r["urn"])
        if r.get("nome"):
            self._nomes[mob_id] = r["nome"]
        return {"mob_id": mob_id, "quadro": None, "tc": None}

    def colunas_do_master(self, mob_id_api: str) -> dict[str, str]:
        """Só o `Name`, pelas bins do disco (o núcleo, `nome_do_mob`): o 2021 não tem o `GetMobInfo`. É o que dá nome à
        timeline ARRASTADA (`/mc/mob`, 2026-12-01); vazio = o mob não está em bin salva nenhuma do projeto."""
        if mob_id_api in self._nomes:
            return {"Name": self._nomes[mob_id_api]}
        try:
            nome = self._fazer("nome_do_mob", urn=para_urn(mob_id_api))
        except ValueError:
            return {}
        return {"Name": nome} if nome else {}

    def itens_da_bin(self, bin_relativo: str, flags=("masterClips",), apenas_selecionados: bool = False) -> list:
        """O que a bin MOSTRA, ao vivo (o núcleo, `mobs_da_bin`) — masters e sequências JUNTOS: o 2021 não separa por
        tipo sem custo, e quem chama aqui (a montagem) procura pelo MobID que espera. Sem seleção."""
        if apenas_selecionados:
            raise McApiNaoImplementado("a seleção da bin não existe no Media Composer 2021 por este caminho")
        from .mcapi import BinItem

        r = self._fazer("mobs_da_bin", bin_nome=_nome_da_bin(bin_relativo)) or []
        return [BinItem(name=x["nome"], mob_id=para_api(x["urn"]), selected=False) for x in r]

    def importar(self, caminhos: list[str], bin_relativo: str, prazo: float = 120.0) -> dict:
        """Importa arquivos (o AAF de masters) na bin pelo "Import Media…" por dentro (o `aro.importar`). A bin tem de
        estar ABERTA; não ativou → recusa (nunca importa noutra bin)."""
        r = self._fazer("importar", caminhos=[str(c) for c in caminhos], bin_nome=_nome_da_bin(bin_relativo),
                        prazo=prazo) or {}
        if not r.get("ok"):
            raise McApiError(r.get("erro") or "a importação não aconteceu no Media Composer 2021")
        return r

    def carregar_no_monitor(self, mob_ids: list[str], destino: str = "Record") -> None:
        """Só o Record (o que o relink usa para mostrar a timeline entregue), e só da última bin aberta."""
        if destino != "Record" or not mob_ids or not self._ultima_bin:
            raise McApiNaoImplementado(f"carregar no {destino} não existe no Media Composer 2021 por este caminho")
        self._fazer("carregar_no_record", urn=para_urn(mob_ids[0]), bin_nome=self._ultima_bin)

    # ── o que o `Acoes` chama pelo nome do RPC ─────────────────────────────

    def _chamar(self, metodo: str, _timeout: float | None = None, **campos):
        if metodo == "DoCommand":
            cid = int(campos.get("commandId") or 0)
            # o "Save" do relink quer o DISCO igual ao MC: o "Save All Bins" (o 1004 age só na bin ativa)
            self._fazer("salvar") if cid == CMD_SAVE else self._fazer("comando", id_do_comando=cid)
            return SimpleNamespace(body=SimpleNamespace())
        if metodo == "CreateBin":
            self._fazer("criar_bin", nome=str(campos.get("bin_name") or ""),
                        subpasta=str(campos.get("folder_path") or ""))
            return SimpleNamespace(body=SimpleNamespace())
        if metodo == "LinkFile":
            destino = _nome_da_bin(campos.get("destination_bin") or "")
            self._linkou = True
            r = self._fazer("linkar", caminho=str(campos.get("file_path") or ""), bin_nome=destino)
            return SimpleNamespace(body=SimpleNamespace(mob_id=para_api(r["mob_id"])))
        if metodo == "OpenBin":
            self.abrir_bin(str(campos.get("bin_path") or ""))
            return SimpleNamespace(body=SimpleNamespace())
        if metodo == "CloseBin":
            self.fechar_bin(str(campos.get("bin_path") or ""))
            return SimpleNamespace(body=SimpleNamespace())
        if metodo == "GetAppInfo":
            i = self.info()
            return SimpleNamespace(body=SimpleNamespace(app_name=i["app"], app_version=i["version"],
                                                        sdk_version=i["sdk"], license_type=i["license"]))
        raise McApiNaoImplementado(f"{metodo} não existe no Media Composer 2021 (sem a API gRPC)")
