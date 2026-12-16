#!/usr/bin/env python3
"""IMPORTADOR de clipes e imagens do Flow — um comando faz a entrada inteira.

Os ficheiros saem do Flow para a pasta Downloads do PC. Depois de copiados para a máquina de trabalho (pasta de origem),
este programa: confere cada ficheiro (abre? duração, resolução, repetido?), dá-lhe o nome da biblioteca, guarda uma cópia
conferida na pasta partilhada (.gz + LEIA.txt com sha256), manda-os para o Release do mês (ramo entrada-*) e acrescenta as
entradas no catalogo.json (canal_origem, conta, ep_origem, duração, resolução, formato, data, sha256), com PR e merge.
Não mexe no site do Flow, não gera nada e não troca de conta: só importa o que já foi baixado.

  python3 scripts/importar.py listar <pasta_origem> [--horas 24]
        mostra os mp4/jpg/png recentes da pasta (duração, resolução, tamanho, hora) para escrever o mapa
  python3 scripts/importar.py importar <CANAL> <pasta_origem> --mapa mapa.json [--destino /mnt/project-files/<pasta>]
        [--simular] [--sem-pr] [--sem-esperar]

mapa.json:
{"padrao": {"ep": "EP43", "conta": "nome-da-conta-flow", "pais": "PL", "epoca": "anos 2020", "contexto": "caso, lugar, ano",
            "rostos": "sem rosto", "uso": "AM EP43"},
 "itens": [{"arquivo": "nome exato ou parte do nome do ficheiro baixado", "id": "am_ep43_sala_sadowa",
            "descricao": "o que se vê | QC: sem rosto/texto", "prompt": "prompt usado", "tags": ["sala", "sad"], "uso": "AM EP43 abertura"}]}
Obrigatório por item: arquivo, id, descricao. Obrigatório (item ou padrao): ep, conta. `uso` (opcional) já reserva o item (usado_em).
Regras conferidas: id = <canal>_… em minúsculas (imagem: <canal>_img_… ou <canal>_nb_…), único no catálogo e no lote; mesmo ficheiro
(sha256) nunca entra duas vezes; vídeo de 2–20 s com ≥ 720 px no lado menor; imagem ≥ 1280 px de largura.
Pode ser repetido: o que já entrou é saltado (estado em <destino>/importado.json).
Saída: 0 feito · 2 falta só esperar (anexo ainda não apareceu no Release) → repetir o mesmo comando · 1 erro.
"""
import datetime as dt
import glob
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VID, IMG = (".mp4", ".mov", ".webm"), (".jpg", ".jpeg", ".png", ".webp")


def sh(cmd, cwd=None, check=False):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and p.returncode:
        raise SystemExit(f"falhou: {' '.join(cmd)}\n{(p.stdout + p.stderr)[-600:]}")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def sha256(f):
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sonda(f):
    """→ dict(tipo, w, h, dur) ou None se o ficheiro não abre."""
    rc, out = sh(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", f])
    try:
        j = json.loads(out[out.index("{"):]); st = j["streams"][0]
        e = os.path.splitext(f)[1].lower()
        return {"tipo": "video" if e in VID else "imagem", "w": int(st["width"]), "h": int(st["height"]), "dur": float(j.get("format", {}).get("duration") or 0)}
    except (ValueError, KeyError, IndexError):
        return None


def formato(w, h):
    r = w / h
    return "16:9" if abs(r - 16 / 9) < 0.03 else "9:16" if abs(r - 9 / 16) < 0.03 else "1:1" if abs(r - 1) < 0.03 else f"{w}:{h}"


def listar(pasta, horas):
    agora, linhas = time.time(), []
    for f in sorted(glob.glob(os.path.join(pasta, "**", "*"), recursive=True), key=os.path.getmtime, reverse=True):
        if os.path.splitext(f)[1].lower() not in VID + IMG or agora - os.path.getmtime(f) > horas * 3600:
            continue
        s = sonda(f)
        linhas.append(f"{time.strftime('%d/%m %H:%M', time.localtime(os.path.getmtime(f)))}  {os.path.getsize(f) / 1e6:6.1f} MB  "
                      + (f"{s['w']}x{s['h']} {formato(s['w'], s['h'])}" + (f" {s['dur']:.1f}s" if s["tipo"] == "video" else " imagem") if s else "NÃO ABRE")
                      + f"  {os.path.relpath(f, pasta)}")
    print("\n".join(linhas) if linhas else f"nenhum mp4/jpg/png das últimas {horas} h em {pasta}")
    return 0


def acha(pasta, nome):
    exato = os.path.join(pasta, nome)
    if os.path.isfile(exato):
        return [exato]
    return [f for f in glob.glob(os.path.join(pasta, "**", "*"), recursive=True)
            if os.path.isfile(f) and nome.lower() in os.path.basename(f).lower() and os.path.splitext(f)[1].lower() in VID + IMG]


def prepara(canal, pasta, mapa, cat):
    """Valida tudo antes de mexer em qualquer coisa. → (itens prontos, erros)."""
    pad, erros, prontos = mapa.get("padrao", {}), [], []
    ids_cat = {x.get("id") for x in cat["clipes"] + cat["imagens"]}
    shas_cat = {x.get("sha256"): x.get("id") for x in cat["clipes"] + cat["imagens"] if x.get("sha256")}
    vistos_id, vistos_sha, pre = set(), {}, canal.lower() + "_"
    for n, it in enumerate(mapa.get("itens", []), 1):
        g = lambda k: it.get(k, pad.get(k))
        iid, quem = str(it.get("id", "")), f"item {n} ({it.get('id') or it.get('arquivo')})"
        for k in ("arquivo", "id", "descricao"):
            if not it.get(k): erros.append(f"{quem}: falta `{k}`")
        for k in ("ep", "conta"):
            if not g(k): erros.append(f"{quem}: falta `{k}` (no item ou em padrao)")
        if iid and not re.fullmatch(re.escape(pre) + r"[a-z0-9_]{3,60}", iid):
            erros.append(f"{quem}: id tem de ser „{pre}…” só com minúsculas, números e _")
        if iid in vistos_id: erros.append(f"{quem}: id repetido no mapa")
        vistos_id.add(iid)
        if not it.get("arquivo"):
            continue
        fs = acha(pasta, it["arquivo"])
        if len(fs) != 1:
            erros.append(f"{quem}: " + ("ficheiro não encontrado" if not fs else f"{len(fs)} ficheiros batem com „{it['arquivo']}” — escrever o nome exato") + f" em {pasta}"); continue
        f = fs[0]; s = sonda(f)
        if not s:
            erros.append(f"{quem}: o ficheiro não abre (download incompleto?)"); continue
        h = sha256(f)
        if h in vistos_sha: erros.append(f"{quem}: é o MESMO ficheiro de {vistos_sha[h]} (sha256 igual)")
        vistos_sha[h] = iid
        ja = iid in ids_cat
        if h in shas_cat and shas_cat[h] != iid: erros.append(f"{quem}: este ficheiro já está na biblioteca como {shas_cat[h]}")
        if ja and shas_cat.get(h) != iid:
            antiga = iid not in shas_cat.values()
            erros.append(f"{quem}: o id já existe no catálogo" + (" (entrada antiga, sem sha256: se é o mesmo ficheiro, tirar do mapa)" if antiga else " com outro ficheiro") + " — escolher outro nome")
        img = s["tipo"] == "imagem"
        if img and not re.match(re.escape(pre) + r"(img|nb)_", iid): erros.append(f"{quem}: imagem tem de se chamar {pre}img_… (ou {pre}nb_…)")
        if not img and re.match(re.escape(pre) + r"(img|nb)_", iid): erros.append(f"{quem}: vídeo com nome de imagem")
        if not img and not 2 <= s["dur"] <= 20: erros.append(f"{quem}: duração {s['dur']:.1f} s fora de 2–20 s (é mesmo um clipe do Flow?)")
        if not img and min(s["w"], s["h"]) < 720: erros.append(f"{quem}: {s['w']}x{s['h']} — baixar em 720p ou mais")
        if img and s["w"] < 1280: erros.append(f"{quem}: imagem com {s['w']} px de largura (< 1280)")
        ext = os.path.splitext(f)[1].lower(); ext = ".jpg" if ext == ".jpeg" else ext
        e = {"id": iid, "arquivo": iid + ext, "release": "clipes-" + dt.datetime.now(dt.timezone.utc).strftime("%Y-%m"), "canal_origem": canal.upper(),
             "ep_origem": g("ep"), "gerador": g("gerador") or ("Google Flow · Nano Banana 3 (imagem)" if img else "Google Flow · Veo 3.1 Lite")}
        if img:
            e.update(tipo="imagem", res=f"{s['w']}x{s['h']}")
        else:
            e.update(dur=round(s["dur"]), res=f"{s['w']}x{s['h']}")
        e.update(formato=formato(s["w"], s["h"]), pais=g("pais") or "PL", epoca=g("epoca") or "", contexto=g("contexto") or "", descricao=it.get("descricao", ""),
                 prompt=it.get("prompt", ""), tags=it.get("tags") or [t for t in iid[len(pre):].split("_") if len(t) > 2 and not re.fullmatch(r"ep\d+|img|nb|v", t)],
                 rostos=g("rostos") or "sem rosto", rotulo_obrigatorio=g("rotulo_obrigatorio") or "REKONSTRUKCJA / ilustracja AI",
                 usado_em=[g("uso")] if g("uso") else [], conta=g("conta"), data=dt.date.today().isoformat(), sha256=h)
        if g("obs"): e["obs"] = g("obs")
        prontos.append({"origem": f, "entrada": e, "ja_no_catalogo": ja, "img": img})
    if not mapa.get("itens"): erros.append("mapa sem `itens`")
    return prontos, erros


def guarda_copia(prontos, destino):
    """Cópia conferida na pasta partilhada: <arquivo>.gz + LEIA.txt (sha256 do ficheiro descomprimido)."""
    os.makedirs(destino, exist_ok=True)
    for p in prontos:
        d = os.path.join(destino, p["entrada"]["arquivo"] + ".gz")
        if not os.path.exists(d):
            with open(p["origem"], "rb") as a, gzip.open(d, "wb", compresslevel=1) as b:
                shutil.copyfileobj(a, b)
    leia = os.path.join(destino, "LEIA.txt"); ant = open(leia, encoding="utf-8").read() if os.path.exists(leia) else \
        "Clipes/imagens do Flow importados (scripts/importar.py da flow-biblioteca). Ficheiros em .gz; sha256 do ficheiro DESCOMPRIMIDO:\n"
    with open(leia, "w", encoding="utf-8") as fh:
        fh.write(ant + "".join(f"{p['entrada']['sha256']}  {p['entrada']['arquivo']}\n" for p in prontos if p["entrada"]["sha256"] not in ant))
    time.sleep(float(os.environ.get("IMPORTAR_ESPERA_PASTA", "10")))   # pasta em rede: reler depois de escrever
    ruins = []
    for p in prontos:
        h = hashlib.sha256()
        with gzip.open(os.path.join(destino, p["entrada"]["arquivo"] + ".gz"), "rb") as fh:
            for b in iter(lambda: fh.read(1 << 20), b""):
                h.update(b)
        if h.hexdigest() != p["entrada"]["sha256"]: ruins.append(p["entrada"]["arquivo"])
    return ruins


def origem_url():
    return sh(["git", "-C", RAIZ, "remote", "get-url", "origin"])[1].strip()


def envia_entrada(canal, novos):
    """Ramo entrada-AAAAMMDD<canal><letra> só com os ficheiros novos → o workflow „arquivar clipes” anexa-os ao Release e apaga o ramo."""
    url, W = origem_url(), tempfile.mkdtemp()
    sh(["git", "clone", "-q", "--depth", "1", "-b", "main", url, W], check=True)
    rc, refs = sh(["git", "ls-remote", "--heads", url, "entrada-*"])
    base = "entrada-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d") + canal.lower()
    usados = set(re.findall(re.escape(base) + r"([a-z])\b", refs))
    letra = next(c for c in "abcdefghijklmnopqrstuvwxyz" if c not in usados); ramo = base + letra
    sh(["git", "-C", W, "checkout", "-q", "-b", ramo], check=True)
    ent = os.path.join(W, "entrada")
    if os.path.isdir(ent):     # nada antigo vai de boleia (o workflow reenviaria tudo o que estiver em entrada/)
        sh(["git", "-C", W, "rm", "-q", "-r", "--ignore-unmatch", "entrada"])
    os.makedirs(ent, exist_ok=True)
    for p in novos:
        shutil.copy(p["origem"], os.path.join(ent, p["entrada"]["arquivo"]))
    sh(["git", "-C", W, "add", "entrada"], check=True)
    sh(["git", "-C", W, "-c", "user.name=biblioteca-bot", "-c", "user.email=biblioteca-bot@users.noreply.github.com", "commit", "-qm",
        "entrada: " + ", ".join(p["entrada"]["id"] for p in novos)[:180]], check=True)
    for t in range(4):
        if sh(["git", "-C", W, "push", "-q", "origin", ramo])[0] == 0:
            shutil.rmtree(W, ignore_errors=True); return ramo
        time.sleep(4 * 2 ** t)
    raise SystemExit(f"não consegui enviar o ramo {ramo} (push recusado)")


def grava_catalogo(canal, novos, ramo_trabalho, fazer_pr):
    """Entradas no catalogo.json, a partir do main mais recente, no ramo de trabalho; PR + merge (squash)."""
    url, W = origem_url(), tempfile.mkdtemp()
    sh(["git", "clone", "-q", "--depth", "1", "-b", "main", url, W], check=True)
    cf = os.path.join(W, "catalogo.json"); cat = json.load(open(cf, encoding="utf-8"))
    ids = {x.get("id") for x in cat["clipes"] + cat["imagens"]}
    acres = [p for p in novos if p["entrada"]["id"] not in ids]
    if not acres:
        shutil.rmtree(W, ignore_errors=True); return "catálogo já tinha tudo"
    for p in acres:
        cat["imagens" if p["img"] else "clipes"].append(p["entrada"])
    txt = open(cf, encoding="utf-8").read()
    with open(cf, "w", encoding="utf-8") as fh:     # mesmo formato do ficheiro (indent 1, sem linha final) → diff só com as entradas novas
        fh.write(json.dumps(cat, ensure_ascii=False, indent=1) + ("\n" if txt.endswith("\n") else ""))
    rc, rem = sh(["git", "ls-remote", "--heads", url, ramo_trabalho])
    if rem.strip():
        sh(["git", "-C", W, "fetch", "-q", "--depth", "50", "origin", ramo_trabalho])
        rc, adiante = sh(["git", "-C", W, "rev-list", "--count", "main..FETCH_HEAD"])
        rc2, base = sh(["git", "-C", W, "merge-base", "--is-ancestor", "FETCH_HEAD", "main"])
        if rc2 != 0 and adiante.strip() not in ("", "0"):
            raise SystemExit(f"o ramo {ramo_trabalho} tem trabalho por juntar ao main — juntar (ou usar --ramo outro) e repetir")
    sh(["git", "-C", W, "checkout", "-q", "-B", ramo_trabalho], check=True)
    sh(["git", "-C", W, "add", "catalogo.json"], check=True)
    msg = f"entrada {canal.upper()}: " + ", ".join(p["entrada"]["id"] for p in acres)[:160]
    sh(["git", "-C", W, "-c", "user.name=biblioteca-bot", "-c", "user.email=biblioteca-bot@users.noreply.github.com", "commit", "-qm", msg], check=True)
    sh(["git", "-C", W, "push", "-q", "--force", "origin", ramo_trabalho], check=True)
    shutil.rmtree(W, ignore_errors=True)
    if not fazer_pr:
        return f"catálogo no ramo {ramo_trabalho} (falta PR + merge)"
    m = re.search(r"github\.com[:/]([^/]+)/([^/.\s]+)", url)
    if not m:
        return f"catálogo no ramo {ramo_trabalho} (origem não é o GitHub: PR à mão)"
    rep = f"repos/{m.group(1)}/{m.group(2)}"
    rc, out = sh(["gh", "api", "-X", "POST", rep + "/pulls", "-f", "title=" + msg, "-f", "head=" + ramo_trabalho, "-f", "base=main",
                  "-f", "body=Entradas novas no catálogo (scripts/importar.py). Ficheiros no Release do mês.", "--jq", ".number"])
    num = out.strip().splitlines()[-1] if rc == 0 and out.strip() else ""
    if not num.isdigit():
        return f"catálogo no ramo {ramo_trabalho}; PR não abriu ({out.strip()[-160:]}) → abrir e juntar à mão"
    for t in range(4):
        rc, out = sh(["gh", "api", "-X", "PUT", f"{rep}/pulls/{num}/merge", "-f", "merge_method=squash", "--jq", ".merged"])
        if rc == 0 and "true" in out:
            return f"catálogo no main (PR {num})"
        time.sleep(5)
    return f"PR {num} aberto mas não juntou ({out.strip()[-120:]}) → juntar à mão"


def espera_release(novos, minutos=4):
    m = re.search(r"github\.com[:/]([^/]+)/([^/.\s]+)", origem_url())
    if not m:
        return [p["entrada"]["arquivo"] for p in novos]
    tag, falta, t0 = novos[0]["entrada"]["release"], [], time.time()
    rep = f"repos/{m.group(1)}/{m.group(2)}"
    while True:
        tem = {}
        rid = sh(["gh", "api", f"{rep}/releases/tags/{tag}", "--jq", ".id"])[1].strip()
        for pg in range(1, 30):   # o Release do mês tem centenas de anexos: paginar
            if not rid.isdigit(): break
            rc, out = sh(["gh", "api", f"{rep}/releases/{rid}/assets?per_page=100&page={pg}", "--jq", ".[]|[.name,.size]|@tsv"])
            linhas = [x for x in out.splitlines() if "\t" in x]
            tem.update({a: int(b) for a, b in (x.split("\t") for x in linhas)})
            if len(linhas) < 100: break
        falta = [p["entrada"]["arquivo"] for p in novos if tem.get(p["entrada"]["arquivo"]) != os.path.getsize(p["origem"])]
        if not falta or time.time() - t0 > minutos * 60:
            return falta
        time.sleep(20)


def importar(canal, pasta, mapa_f, destino, simular, fazer_pr, esperar, ramo):
    mapa = json.load(open(mapa_f, encoding="utf-8"))
    sh(["git", "-C", RAIZ, "fetch", "-q", "origin", "main"])
    rc, txt = sh(["git", "-C", RAIZ, "show", "origin/main:catalogo.json"])
    cat = json.loads(txt) if rc == 0 else json.load(open(os.path.join(RAIZ, "catalogo.json"), encoding="utf-8"))
    prontos, erros = prepara(canal, pasta, mapa, cat)
    if erros:
        print("IMPORTAÇÃO RECUSADA (nada foi alterado):"); [print("  -", e) for e in erros]; return 1
    destino = destino or f"/mnt/project-files/{canal.lower()}_{str(mapa.get('padrao', {}).get('ep', 'flow')).lower()}_flow"
    est_f = os.path.join(destino, "importado.json")
    est = json.load(open(est_f)) if os.path.exists(est_f) else {}
    for p in prontos:
        e = p["entrada"]
        print(f"  {e['id']:<44} {e['res']:>9} {e['formato']:>5} " + (f"{e.get('dur', 0):>2}s" if not p["img"] else "img") + f"  conta {e['conta']}  ← {os.path.basename(p['origem'])[:50]}")
    if simular:
        print(f"SIMULAÇÃO: {len(prontos)} ficheiro(s) válidos. Faria: cópia em {destino}, ramo entrada-*, {len(prontos)} entrada(s) no catálogo. Nada foi alterado."); return 0
    ruins = guarda_copia(prontos, destino)
    if ruins:
        print("ERRO: cópia na pasta partilhada não confere (sha256):", ruins, "→ apagar esses .gz e repetir"); return 1
    print(f"cópia conferida em {destino} ({len(prontos)} ficheiro(s) .gz + LEIA.txt)")
    por_enviar = [p for p in prontos if not p["ja_no_catalogo"] and est.get(p["entrada"]["id"], {}).get("ramo") is None]
    if por_enviar:
        r = envia_entrada(canal, por_enviar)
        for p in por_enviar: est.setdefault(p["entrada"]["id"], {})["ramo"] = r
        json.dump(est, open(est_f, "w"), indent=1); print("enviado ao Release pelo ramo", r)
    novos = [p for p in prontos if not p["ja_no_catalogo"]]
    if novos and not all(est.get(p["entrada"]["id"], {}).get("catalogo") for p in novos):
        res = grava_catalogo(canal, novos, ramo, fazer_pr); print(res)
        if "no main" in res or "já tinha" in res:
            for p in novos: est.setdefault(p["entrada"]["id"], {})["catalogo"] = True
            json.dump(est, open(est_f, "w"), indent=1)
    falta = espera_release(prontos) if esperar else []
    if falta:
        print(f"FALTA (repetir o mesmo comando daqui a uns minutos): anexo ainda não está no Release: {falta}"); return 2
    pend = [p["entrada"]["id"] for p in novos if not est.get(p["entrada"]["id"], {}).get("catalogo")]
    if pend:
        print("FALTA juntar o catálogo ao main para:", pend); return 2
    print(f"IMPORTAÇÃO FEITA: {len(prontos)} item(ns). Usar no episódio: biblioteca.py reservar --id <id> --uso <CANAL>-EPxx (se ainda não reservado).")
    return 0


def main(av):
    def opt(nome, padrao=None):
        if nome in av:
            i = av.index(nome); v = av[i + 1]; del av[i:i + 2]; return v
        return padrao
    flag = lambda x: (av.remove(x) or True) if x in av else False
    horas, mapa, destino, ramo = float(opt("--horas", "24")), opt("--mapa"), opt("--destino"), opt("--ramo")
    sim, sem_pr, sem_esp = flag("--simular"), flag("--sem-pr"), flag("--sem-esperar")
    if len(av) >= 2 and av[0] == "listar":
        return listar(av[1], horas)
    if len(av) >= 3 and av[0] == "importar" and mapa:
        ramo = ramo or sh(["git", "-C", RAIZ, "rev-parse", "--abbrev-ref", "HEAD"])[1].strip()
        if ramo in ("main", "HEAD", ""):
            ramo = "claude/importar-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
        return importar(av[1], av[2], mapa, destino, sim, not sem_pr, not sem_esp, ramo)
    print(__doc__); return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
