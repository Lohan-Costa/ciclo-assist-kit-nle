#!/usr/bin/env python3
"""media_bin.py — media-bin builder GENÉRICO (vendorizado do eng-rev `build_media_generic.py`).

Substitui o `build_from_relinked` (study-only, que extraía da bin relinkada do projeto de teste).
Para cada arquivo original: escolhe um TEMPLATE por formato -> clona (clone_generic, byte-surgery:
mob_id fresco + path + data + duração + geometria de vídeo) -> mescla tudo numa bin. Emite
media_map {arquivo: {name, mob_id}} — a ponte que o tradutor (build_avb) consome. NADA depende do
projeto de teste: os templates são cadeias de estrutura (toda identidade é reescrita no clone).

VÍDEO: template H.264 + geometry byte-patch por clipe (resolução contínua).
ÁUDIO: template do FORMATO EXATO (coding+bits+canais) -> clona só a cadeia (kind='audio', sem geometria).

API:
    templates = load_bundled_templates()               # {fmt_key: (bin, clip, kind)} dos .avb bundlados
    media_map = build_media_bin(files, out_bin)        # usa os bundlados por default
"""
import os, sys, json, random, tempfile, subprocess

from . import reader as avb_read
from . import clone_generic as CG
from .merge import serialize, materialize
from media import fftools  # noqa: E402 — binários embarcados (versao-instalada-embarca-tudo)

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
MANIFEST = os.path.join(TEMPLATE_DIR, "manifest.json")


def load_bundled_templates(template_dir=None):
    """{fmt_key(tuple): (template_bin_path, clip_name, kind)} a partir de templates/manifest.json.
    fmt_key = tuple de _probe_key (ex.: ('video','h264') ou ('audio',1,24,3)). O áudio pode levar a VARIANTE no fim
    (('audio',1,24,1,'semcena')): o molde de um WAV com ou sem cena/take — ver `avb_bin/audio.autorar_masters`."""
    tdir = template_dir or TEMPLATE_DIR
    man = json.load(open(os.path.join(tdir, "manifest.json"), encoding="utf-8"))["templates"]
    out = {}
    for k, v in man.items():
        parts = k.split("|")
        key = (tuple([parts[0]] + [int(p) if p.isdigit() else p for p in parts[1:]]) if parts[0] == "audio"
               else tuple(parts))
        out[key] = (os.path.join(tdir, v["file"]), v["clip"], v["kind"])
    return out


def _probe_key(path):
    """chave de formato p/ selecionar template. Vídeo: ('video', codec) — geometria é patchada.
    Áudio: ('audio', coding, bits, channels) — precisa de template do FORMATO EXATO (sem patch).
    coding_format do AMA depende do CONTAINER: 1=WAV PCM int LE, 7=AIFF PCM BE, 10=WAV PCM float."""
    o = json.loads(subprocess.check_output([fftools.ffprobe_exe(), "-v", "error", "-show_entries",
        "format=format_name:stream=codec_type,codec_name,channels,bits_per_sample,sample_fmt",
        "-of", "json", path]).decode())
    streams = o.get("streams", [])
    fmt_name = (o.get("format", {}) or {}).get("format_name", "") or ""
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    if v is not None:
        return ("video", v.get("codec_name") or "h264")
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if a is not None:
        codec = a.get("codec_name", ""); fmt = a.get("sample_fmt", "")
        is_aiff = "aiff" in fmt_name.lower() or path.lower().endswith((".aif", ".aiff"))
        if is_aiff:
            coding = 7                                              # AIFF PCM (big-endian)
        elif codec.startswith("pcm_f") or fmt.startswith(("flt", "dbl")):
            coding = 10                                             # WAV PCM float
        else:
            coding = 1                                              # WAV PCM int LE
        bits = int(a.get("bits_per_sample") or 0) or {"s16": 16, "s32": 32, "flt": 32}.get(fmt.rstrip("p"), 16)
        return ("audio", coding, bits, int(a.get("channels") or 1))
    return ("video", "h264")


def extract_template_bin(src_bin, clip_name, out_bin):
    """extrai a cadeia single-clip (partindo do MASTER mob_type_id==2) de `clip_name` -> template.
    Utilitário de MANUTENÇÃO de templates (dev); não roda no fluxo de export."""
    def pd(o): return getattr(o, "property_data", {}) or {}
    def iter_c(c, d=0):
        if c is None or d > 6: return
        yield c
        for x in pd(c).get("components", []): yield from iter_c(x, d + 1)
        for t in pd(c).get("tracks", []): yield from iter_c(pd(t).get("component"), d + 1)
    with avb_read.topen(src_bin) as f:
        by_id = {m.mob_id: m for m in f.content.mobs}
        start = next((m for m in f.content.mobs if (pd(m).get("name") or "") == clip_name
                      and pd(m).get("mob_type_id") == 2), None)
        if start is None:
            raise SystemExit("master %r nao encontrado" % clip_name)
        seen = set(); stack = [start.mob_id]
        while stack:
            mid = stack.pop()
            if mid in seen or mid not in by_id: continue
            seen.add(mid)
            for t in pd(by_id[mid]).get("tracks", []):
                for sub in iter_c(pd(t).get("component")):
                    r = getattr(sub, "mob_id", None)
                    if r is not None and r != mid: stack.append(r)
        items = f.content.property_data["items"]
        f.content.property_data["items"] = [bi for bi in items if bi.mob.mob_id in seen]
        f.content.uid = random.getrandbits(63)
        f.write(out_bin)
    return out_bin


def _master_of(bin_path):
    """(name, mob_id_hex) do MasterMob (mob_type_id==2) da bin de 1 clipe."""
    with avb_read.topen(bin_path) as f:
        for m in f.content.mobs:
            if m.property_data.get("mob_type_id") == 2:
                return m.property_data.get("name"), m.mob_id.bytes_le.hex()
    return None, None


def build_media_bin(files, out_bin, templates=None, media_map_out=None, extra_clones=None):
    """Monta a bin de mídia AMA-online a partir de `files` (originais). Retorna (media_map, info).
      extra_clones : bins de clone JÁ prontos (ex.: masters OFFLINE) a mesclar junto (escrita única).
      templates : {fmt_key: (template_bin, clip_name, kind)}; default = load_bundled_templates().
      media_map : {arquivo: {name, mob_id_hex}} — a ponte p/ o remap do tradutor."""
    if templates is None:
        templates = load_bundled_templates()
    tmpdir = tempfile.mkdtemp(prefix="mediabin_")
    clones = []
    media_map = {}
    skipped = []
    for i, path in enumerate(files):
        key = _probe_key(path)
        tpl = templates.get(key) or (templates.get(("video", "h264")) if key[0] == "video" else None)
        if tpl is None:
            skipped.append((os.path.basename(path), key)); continue     # sem template desse formato
        tbin, tclip, kind = tpl
        cbin = os.path.join(tmpdir, "clone_%d.avb" % i)
        try:
            r = CG.clone_generic(tbin, tclip, path, cbin, kind=kind)
        except Exception as e:
            skipped.append((os.path.basename(path), str(e)[:60])); continue
        name, mid = _master_of(cbin)
        media_map[path] = {"name": name, "mob_id": mid}
        clones.append(cbin)
        print("  clonado %-30s -> mob %s… (%d geo)" % ((name or "")[:30], (mid or "")[:16], r["geometry_patches"]))
    if skipped:
        print("  SKIP (%d):" % len(skipped), skipped[:8])
    if not clones and extra_clones:
        # só masters OFFLINE (o .prproj: a mídia é casada depois, pelo relink) — o 1º deles é a base
        clones, extra_clones = [extra_clones[0]], list(extra_clones[1:])
    if not clones:
        raise RuntimeError("nenhum arquivo clonado (sem template compatível?) — %d skipped" % len(skipped))
    # merge: base = 1º clone; deep-copy (materialize) dos demais + os extra_clones (masters OFFLINE).
    # TUDO numa passada só (escrita única) — reabrir+reescrever o out_bin depois estoura no pyavb-write.
    added = 0
    with avb_read.topen(clones[0]) as fa:
        have = {m.mob_id for m in fa.content.mobs}
        for cb in clones[1:] + list(extra_clones or []):
            with avb_read.topen(cb) as fb:
                for m in fb.content.mobs:
                    if m.mob_id in have:
                        continue
                    nm = materialize(fa, serialize(m))
                    fa.content.add_mob(nm); have.add(m.mob_id); added += 1
        # BinItems user_placed=True só nos masters (mesmo fix do build_from_relinked)
        for bi in fa.content.property_data["items"]:
            bi.property_data["user_placed"] = (getattr(bi.mob, "mob_type_id", None) == 2)
        fa.content.uid = random.getrandbits(63)
        fa.write(out_bin)
    info = {"output": out_bin, "clips": len(clones), "merged": added, "skipped": skipped}
    if media_map_out:
        json.dump(media_map, open(media_map_out, "w", encoding="utf-8"), indent=1)
    print("MEDIA BIN: %d clipes -> %s (%d merged)" % (len(clones), out_bin, added))
    return media_map, info


def _matched_paths(match_results):
    """paths dos originais casados (primário + alternates de group clip), sem duplicar, na ordem."""
    seen, out = set(), []
    for r in match_results or []:
        if not r:
            continue
        for p in [r.get("matched_path")] + [a.get("matched_path") for a in r.get("alternate_matches", [])]:
            if p and p not in seen:
                seen.add(p); out.append(p)
    return out


def build_remap(segments, match_results, media_map, aaf_path):
    """Ponte {AAF_master_hex -> media_hex} p/ o tradutor (build_avb/_R). Para cada match: casa o mob_id
    MASTER do AAF (via URN->hex) com o mob_id do master clonado na media bin (via path do original).
    Só masters entram na ponte; subclip/grupo caem no fallback por NOME (name2h do media_map)."""
    from .translate import _urn2hex_from_aaf
    m2h = _urn2hex_from_aaf(aaf_path) if aaf_path else {}
    path2hex = {}
    for p, v in (media_map or {}).items():
        if v.get("mob_id"):
            path2hex[p] = v["mob_id"]
            path2hex[os.path.abspath(p)] = v["mob_id"]
    remap = {}
    for r in match_results or []:
        if not r or r.get("matched_path") is None:
            continue
        media_hex = path2hex.get(r["matched_path"]) or path2hex.get(os.path.abspath(r["matched_path"]))
        if not media_hex:
            continue
        idx = r.get("segment_index")
        seg = segments[idx] if (idx is not None and 0 <= idx < len(segments)) else None
        aaf_hex = m2h.get(seg.get("mob_id")) if seg else None
        if aaf_hex:
            remap[aaf_hex] = media_hex
    return remap


def _offline_specs(segments, match_results, handle=0):
    """{mob_id_urn: {name, master_len, kind}} p/ segmentos NÃO-resolvidos (sem mídia casada) que têm
    mob_id. Autoramos um master OFFLINE p/ cada -> a edição é preservada (o Avid mostra offline) em vez
    de sumir com o clipe. master_len = max(source_start+dur) + 2*handle: os clipes offline são
    deslocados +handle (translate._OFFLINE_H) p/ deixar `handle` frames de folga em CADA lado ->
    transições adjacentes têm o handle que precisam (ver translate.offline_handle_frames)."""
    matched = {r.get("segment_index") for r in (match_results or []) if r and r.get("matched_path")}
    specs = {}
    for i, s in enumerate(segments):
        if i in matched:
            continue
        if s.get("is_gap") or s.get("is_transition") or s.get("is_effect") or s.get("disabled"):
            continue
        mob = s.get("mob_id")
        if not mob:
            continue
        end = int(s.get("source_start_frames", 0) or 0) + int(s.get("duration_frames", 0) or 0)
        d = specs.setdefault(mob, {"name": s.get("clip_name") or "OFFLINE",
                                   "master_len": 0, "kind": "audio" if s.get("is_audio") else "video"})
        d["master_len"] = max(d["master_len"], end)
    for d in specs.values():
        d["master_len"] += 2 * int(handle or 0)      # folga p/ handle de transição nos dois lados
    return specs


def _molde_de_som(templates, canais):
    """O molde de som offline com trilhas para `canais` canais: o menor de 24 bits com canais suficientes (sem um assim,
    o maior). ⛔ Sem isto todo som offline era o molde de 2 canais, e a sequência que usa o canal 3+ de um som ausente
    apontava para trilha que o master não tem — "Sequence refers to non-existent track in clip" no MC (medido
    2026-11-25, MC 25.12 Mac: um MOV de 5 canais usado como som, Premiere → Avid). `canais` None: o molde de sempre."""
    if not canais:
        return None
    so = {k[3]: v for k, v in templates.items() if k[0] == "audio" and len(k) == 4 and k[1] == 1 and k[2] == 24}
    if not so:
        return None
    cabem = [c for c in so if c >= int(canais)]
    return so[min(cabem)] if cabem else so[max(so)]


def nome_para_bin(nome: str) -> str:
    """O nome que a BIN aceita (o pyavb grava em MacRoman). ⛔ Antes, nome com caractere fora do MacRoman fazia o master
    offline ser PULADO e o plano virar VAZIO na timeline, calado (PRODA_CORTE pela Carta, 2026-11-28: 4 mídias — o
    "PATÃ\x83O DRONE" e o "DopplerCarâ\x80¦…", nomes em UTF-8 lidos como Latin-1 antes de chegar aqui). (1) desfaz essa
    dupla leitura quando a volta é exata; (2) o que ainda não cabe no MacRoman vira "_" — o master sempre entra."""
    s = str(nome or "")
    try:
        conserto = s.encode("latin-1").decode("utf-8")
        if conserto != s:
            s = conserto
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return "".join(ch if _cabe_no_macroman(ch) else "_" for ch in s)


def _cabe_no_macroman(ch: str) -> bool:
    try:
        ch.encode("mac_roman")
        return True
    except UnicodeEncodeError:
        return False


#: {bin do offline clonado: a taxa da mídia} — o master offline que nasce na taxa da MÍDIA (`build_offline_masters`); a taxa
#: se aplica na CÓPIA que vai à bin de mídia (`spec_do_offline`): mexer no objeto do pyavb aberto não pega (leitura
#: preguiçosa: o objeto editado era uma cópia, e o arquivo regravado saía igual — medido 2026-11-28)
TAXA_DO_OFFLINE: dict = {}


def _taxa_no_spec(spec, fps: float) -> int:
    """Toda `edit_rate` de QUADRO do mob serializado vira `fps` (o descriptor de som fica na taxa de amostragem). É como
    o MC grava um som a 24 (MOTO_68 na PRODA: master, arquivo e fita a 24; o PCMA em amostras)."""
    n = 0
    if isinstance(spec, dict):
        props = spec.get("__props__")
        if isinstance(props, dict) and not str(spec.get("__class__", "")).endswith("Descriptor"):
            er = props.get("edit_rate")
            if isinstance(er, (int, float)) and 0 < float(er) < 1000:
                props["edit_rate"] = float(fps)
                n += 1
        for v in spec.values():
            n += _taxa_no_spec(v, fps)
    elif isinstance(spec, (list, tuple)):
        for v in spec:
            n += _taxa_no_spec(v, fps)
    return n


def spec_do_offline(cbin: str, mob):
    """O mob do offline clonado em `cbin`, serializado para ir à bin de mídia — na taxa da mídia, quando é o caso."""
    spec = serialize(mob)
    fps = TAXA_DO_OFFLINE.get(str(cbin))
    if fps:
        _taxa_no_spec(spec, fps)
    return spec


def build_offline_masters(specs, out_dir, templates=None, fps=None):
    """clona um master OFFLINE (mídia ausente) por spec, com um template genérico por media-kind.
    `fps` = edit_rate da timeline (p/ o descriptor de ÁUDIO ficar coerente com master_len — ver
    clone_offline). Retorna {mob_id_urn: (clone_bin, name, offline_hex)}."""
    if templates is None:
        templates = load_bundled_templates()
    vid = templates.get(("video", "h264"))
    aud = templates.get(("audio", 1, 24, 2)) or next((v for k, v in templates.items() if k[0] == "audio"), None)
    out = {}
    for i, (mob, d) in enumerate(specs.items()):
        tpl = vid if d["kind"] == "video" else (_molde_de_som(templates, d.get("canais")) or aud)
        if tpl is None:
            continue
        cbin = os.path.join(out_dir, "offline_%d.avb" % i)
        try:
            # ⭐ o som usado só com o CONFORM nasce na taxa da MÍDIA (`do_prproj.specs_offline` → `fps`): o escritor o liga
            #   pelo adaptador de taxa mista, como o MC; religado à mídia de verdade, cai no mesmo quadro (2026-11-28)
            CG.clone_offline(tpl[0], tpl[1], cbin, nome_para_bin(d["name"]), d["master_len"], kind=d["kind"],
                             fps=d.get("fps") or fps)
            if d.get("fps"):
                TAXA_DO_OFFLINE[str(cbin)] = float(d["fps"])
        except Exception as e:
            print("  offline SKIP %r: %s" % (str(d["name"])[:30], str(e)[:50])); continue
        name, mid = _master_of(cbin)
        out[mob] = (cbin, name, mid)
    return out


def build_media_bin_and_remap(segments, match_results, out_bin, aaf_path,
                              templates=None, media_map_out=None, offline=True, timeline_fps=None):
    """Orquestra o media-bin builder p/ o sidecar: monta a bin dos originais CASADOS + (offline=True)
    autora masters OFFLINE p/ os não-resolvidos (preserva a edição) + emite a ponte.
    Retorna (media_bin_path, media_map, remap, info)."""
    paths = _matched_paths(match_results)
    if not paths:
        raise RuntimeError("nenhum original casado (match_results sem matched_path)")
    # 1) autora os masters OFFLINE (não-resolvidos) ANTES do merge -> entram como extra_clones.
    # `handle` = folga p/ transições adjacentes (os clipes offline são deslocados +handle no translate).
    from .translate import offline_handle_frames
    handle = offline_handle_frames(segments)
    om = {}
    if offline:
        specs = _offline_specs(segments, match_results, handle=handle)
        if specs:
            odir = tempfile.mkdtemp(prefix="offline_")
            om = build_offline_masters(specs, odir, templates=templates, fps=timeline_fps)
    extra = [v[0] for v in om.values()]
    # 2) bin dos casados + offline numa passada só
    media_map, info = build_media_bin(paths, out_bin, templates=templates,
                                      media_map_out=media_map_out, extra_clones=extra)
    # 3) ponte: casados (por path) + offline (por mob_id e por nome)
    remap = build_remap(segments, match_results, media_map, aaf_path)
    if om:
        from .translate import _urn2hex_from_aaf
        m2h = _urn2hex_from_aaf(aaf_path) if aaf_path else {}
        for mob, (_cb, name, hexid) in om.items():
            if not hexid:
                continue
            aaf_hex = m2h.get(mob)
            if aaf_hex:
                remap[aaf_hex] = hexid                          # ponte por mob_id
            media_map["offline:" + str(mob)] = {"name": name, "mob_id": hexid}   # fallback por nome
        print("OFFLINE: %d masters (não-resolvidos preservados na bin)" % len(om))
    info["offline_masters"] = len(om)
    info["remap_entries"] = len(remap)
    return out_bin, media_map, remap, info


if __name__ == "__main__":
    # CLI: media_bin.py OUT.avb ARQ1 [ARQ2 ...]   (usa templates bundlados)
    out = sys.argv[1]
    mm, info = build_media_bin(sys.argv[2:], out)
    print(json.dumps({"media_map_n": len(mm), **info}, indent=1, default=str))
