#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""miniaturas.py — gera docs/thumbs/<id>.jpg (~20 KB) só para itens que ainda não têm,
e anota cor/P&B e data de entrada em docs/derivados.json.

Precisa de ffmpeg. Usado pelo workflow "painel"; também roda no PC.
Não baixa o vídeo inteiro: o ffmpeg lê só o trecho necessário direto do Release.
Nunca apaga nada.
"""
import json
import os
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import biblioteca as B  # noqa: E402

REPO = os.environ.get("GITHUB_REPOSITORY") or "mkvinis1985-byte/flow-biblioteca"
THUMBS = os.path.join(B.RAIZ, "docs", "thumbs")
LADO = 480          # lado maior da miniatura
ALVO = 24 * 1024    # tamanho máximo desejado
LIMIAR_PB = 0.04    # saturação média abaixo disto = P&B (cor dessaturada fica ~0.07+)


def url_anexo(it):
    return "https://github.com/%s/releases/download/%s/%s" % (REPO, it["release"], it["arquivo"])


def ff(args, **kw):
    return subprocess.run(["ffmpeg", "-nostdin", "-v", "error"] + args, timeout=180, **kw)


def gerar(tipo, it, destino):
    vert = it.get("formato") == "9:16"
    escala = "scale=-2:%d" % LADO if vert else "scale=%d:-2" % LADO
    entrada = ["-i", url_anexo(it)]
    if tipo == "c":
        t = min(3.0, max(0.5, float(it.get("dur") or 6) / 3))
        entrada = ["-ss", "%.1f" % t] + entrada
    for q in (5, 8, 12, 18, 26):
        r = ff(entrada + ["-frames:v", "1", "-vf", escala, "-q:v", str(q), "-y", destino],
               stderr=subprocess.PIPE)
        if r.returncode != 0 or not os.path.exists(destino) or os.path.getsize(destino) == 0:
            if os.path.exists(destino):
                os.remove(destino)
            return r.stderr.decode(errors="replace").strip().splitlines()[-1:] or ["falhou"]
        if os.path.getsize(destino) <= ALVO:
            break
    return None


def saturacao(jpg):
    """Saturação média (0–1) da miniatura, lida como 32x18 pixels RGB."""
    r = ff(["-i", jpg, "-vf", "scale=32:18", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    px = r.stdout
    if r.returncode != 0 or len(px) < 3:
        return None
    soma = n = 0
    for i in range(0, len(px) - 2, 3):
        mx, mn = max(px[i:i + 3]), min(px[i:i + 3])
        if mx > 24:  # ignora pixels quase pretos
            soma += (mx - mn) / mx
            n += 1
    return round(soma / n, 3) if n else 0.0


def datas_release(tag):
    """{arquivo: 'AAAA-MM-DD'} com a data em que cada anexo entrou no Release."""
    saida, pag = {}, 1
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    try:
        rel = _api("https://api.github.com/repos/%s/releases/tags/%s" % (REPO, tag), tok)
        while True:
            lote = _api("https://api.github.com/repos/%s/releases/%s/assets?per_page=100&page=%d"
                        % (REPO, rel["id"], pag), tok)
            for a in lote:
                saida[a["name"]] = a["created_at"][:10]
            if len(lote) < 100:
                break
            pag += 1
    except Exception as e:  # sem rede/limite: segue sem datas
        print("aviso: sem datas de %s (%s)" % (tag, e))
    return saida


def _api(url, tok):
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
        if tok:
            req.add_header("Authorization", "Bearer " + tok)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except Exception:
        caminho = url.split("api.github.com/")[1]
        out = subprocess.run(["gh", "api", caminho], stdout=subprocess.PIPE, timeout=60, check=True).stdout
        return json.loads(out)


def main():
    cat = B.carregar()
    os.makedirs(THUMBS, exist_ok=True)
    try:
        with open(B.DERIVADOS, encoding="utf-8") as f:
            der = json.load(f).get("itens", {})
    except (OSError, ValueError):
        der = {}
    antes = json.dumps(der, sort_keys=True)
    todos = list(B.itens(cat))
    novas = falhas = 0
    for tipo, it in todos:
        destino = os.path.join(THUMBS, it["id"] + ".jpg")
        d = der.setdefault(it["id"], {})
        if not os.path.exists(destino):
            erro = gerar(tipo, it, destino)
            if erro:
                falhas += 1
                print("FALHA %s: %s" % (it["id"], erro[0][:120]))
                continue
            novas += 1
        if "sat" not in d and os.path.exists(destino):
            s = saturacao(destino)
            if s is not None:
                d["sat"] = s
        if "sat" in d:
            d["cor"] = "pb" if d["sat"] < LIMIAR_PB else "cor"
    faltam_data = {it["release"] for _, it in todos if not der.get(it["id"], {}).get("data")}
    for tag in sorted(faltam_data):
        mapa = datas_release(tag)
        for _, it in todos:
            if it["release"] == tag and it["arquivo"] in mapa:
                der[it["id"]].setdefault("data", mapa[it["arquivo"]])
    der = {k: v for k, v in der.items() if v}
    if json.dumps(der, sort_keys=True) != antes:
        linhas = ['%s:%s' % (json.dumps(k), json.dumps(der[k], sort_keys=True, separators=(",", ":")))
                  for k in sorted(der)]
        with open(B.DERIVADOS, "w", encoding="utf-8", newline="\n") as f:
            f.write('{"nota":"Gerado por scripts/miniaturas.py. Nao editar a mao.","itens":{\n'
                    + ",\n".join(linhas) + "\n}}\n")
    print("miniaturas: %d novas, %d falhas, %d itens no catálogo" % (novas, falhas, len(todos)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
