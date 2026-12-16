#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""biblioteca.py — consulta e reserva de itens da flow-biblioteca sem ler o catálogo inteiro.

Só biblioteca padrão do Python 3. Saída sempre curta, em texto simples.

  buscar         --tags "floresta,noite" --formato 16:9 --nao-usado-desde 3
  reservar       --id X --uso FZ-DE07            (grava em usado_em do catalogo.json)
  checar-shorts  --ids a,b,c                     (Shorts nunca repetem item entre si)
  stats
  resumo                                         (regenera catalogo_resumo.json)

Não muda o formato do catalogo.json: só acrescenta textos "<CANAL> <EP>" em usado_em.
"""
import argparse
import datetime
import json
import os
import re
import sys
import unicodedata

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOGO = os.path.join(RAIZ, "catalogo.json")
RESUMO = os.path.join(RAIZ, "catalogo_resumo.json")
DERIVADOS = os.path.join(RAIZ, "docs", "derivados.json")
LISTAS = (("clipes", "c"), ("imagens", "i"))  # lista no catálogo -> letra do tipo
META_CLIPES, META_DIAS = 150, 30

_USO = re.compile(r"^\s*([A-Za-z]{2,5})[\s\-_]+([A-Za-z]{0,4}\d+)\b[\s\-_:]*(.*)$", re.S)


# ---------- leitura / escrita ----------

def carregar(caminho=None):
    with open(caminho or CATALOGO, encoding="utf-8") as f:
        return json.load(f)


def gravar(cat, caminho=None):
    """Grava no mesmo formato em que os canais já gravam (indent=1, UTF-8, sem \\n final)."""
    caminho = caminho or CATALOGO
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(cat, indent=1, ensure_ascii=False))
    os.replace(tmp, caminho)


def derivados():
    try:
        with open(DERIVADOS, encoding="utf-8") as f:
            return json.load(f).get("itens", {})
    except (OSError, ValueError):
        return {}


def itens(cat):
    """Devolve (tipo, item) de todas as listas conhecidas."""
    for lista, tipo in LISTAS:
        for it in cat.get(lista, []):
            yield tipo, it


# ---------- normalização (só na leitura) ----------

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return s.lower().strip()


def canal_cod(canal_origem):
    """"FZ (Fallzeichen)" -> "FZ"; "AM" -> "AM"; nomes longos ficam como estão."""
    return str(canal_origem or "").split("(")[0].strip() or "?"


def canal_padrao(a):
    """Canal de quem consulta: --canal, senão variável BIBLIOTECA_CANAL (AM, FZ...)."""
    return (getattr(a, "canal", None) or os.environ.get("BIBLIOTECA_CANAL") or "").strip().upper()


def canal_cruzado(it, canal):
    """Regra do dono (16/12/2026): cada canal só usa o que ele próprio gerou (canal_origem).
    Devolve o canal de origem do item quando é de OUTRO canal; senão None."""
    orig = canal_cod(it.get("canal_origem"))
    return None if orig.upper() == canal.upper() else orig


def uso_parse(texto):
    """"FZ DE05 Short S1 (abertura)" -> dict(canal, ep, num, short, sid, abertura)."""
    m = _USO.match(str(texto))
    if not m:
        return None
    canal, ep, resto = m.group(1).upper(), m.group(2).upper(), m.group(3)
    ms = re.match(r"(?:shorts?\b[\s\-_]*)?(S\d+)\b", resto, re.I)
    short = bool(re.search(r"\bshorts?\b", resto, re.I)) or bool(re.match(r"S\d+\b", resto, re.I))
    return {
        "canal": canal,
        "ep": ep,
        "num": int(re.search(r"\d+", ep).group()),
        "short": short,
        "sid": ms.group(1).upper() if (short and ms) else "",
        "abertura": "abertura" in norm(resto),
    }


def uso_cod(u):
    """Código curto usado no resumo: FZ-DE05, FZ-DE05:S1, AM-EP36:ab."""
    c = "%s-%s" % (u["canal"], u["ep"])
    if u["short"]:
        c += ":" + (u["sid"] or "S")
    if u["abertura"]:
        c += ":ab"
    return c


def usos(it):
    return [u for u in (uso_parse(x) for x in (it.get("usado_em") or [])) if u]


def usos_cod(it):
    vistos = []
    for u in usos(it):
        c = uso_cod(u)
        if c not in vistos:
            vistos.append(c)
    return vistos


def ultimos_eps(cat, n):
    """Últimos n episódios de CADA canal (pelo número do episódio): {"FZ": ["DE06", ...]}."""
    eps = {}
    for _, it in itens(cat):
        for u in usos(it):
            eps.setdefault(u["canal"], {})[u["ep"]] = u["num"]
    return {c: [e for e, _ in sorted(d.items(), key=lambda kv: -kv[1])[:n]] for c, d in eps.items()}


def recente(it, ult):
    """Usos do item que caem nos últimos episódios de qualquer canal."""
    return sorted({"%s-%s" % (u["canal"], u["ep"]) for u in usos(it) if u["ep"] in ult.get(u["canal"], [])})


def cor_de(it, der):
    c = norm(it.get("cor") or der.get(it.get("id"), {}).get("cor") or "")
    if c in ("pb", "p&b", "preto e branco", "bw"):
        return "pb"
    return "cor" if c == "cor" else "?"


def data_de(it, der):
    return str(it.get("data") or der.get(it.get("id"), {}).get("data") or "")[:10]


def aviso(it):
    return "!" if it.get("NAO_USAR") else ("?" if it.get("obs") else "")


def lista_arg(s):
    return [x.strip() for x in str(s or "").split(",") if x.strip()]


# ---------- resumo ----------

CAMPOS = ["id", "tipo", "formato", "cor", "dur", "tags", "usado", "aviso"]


def linha_resumo(tipo, it, der):
    return [it.get("id", ""), tipo, it.get("formato", ""), cor_de(it, der), it.get("dur") or 0,
            ",".join(it.get("tags") or []), " ".join(usos_cod(it)), aviso(it)]


def texto_resumo(cat, der):
    cab = {
        "v": 1,
        "nota": "Gerado por scripts/biblioteca.py resumo. Nao editar a mao.",
        "campos": CAMPOS,
        "legenda": {
            "tipo": "c=clipe i=imagem",
            "cor": "cor | pb | ?",
            "dur": "segundos (0 em imagem)",
            "usado": "CANAL-EP; :S ou :S1 = Short; :ab = abertura",
            "aviso": "! = NAO_USAR, ? = tem obs no catalogo",
        },
        "ultimos3": ultimos_eps(cat, 3),
    }
    linhas = [json.dumps(linha_resumo(t, it, der), ensure_ascii=False, separators=(",", ":"))
              for t, it in itens(cat)]
    cabtxt = json.dumps(cab, ensure_ascii=False, separators=(",", ":"))
    return cabtxt[:-1] + ',"itens":[\n' + ",\n".join(linhas) + "\n]}\n"


def cmd_resumo(a):
    cat = carregar(a.catalogo)
    txt = texto_resumo(cat, derivados())
    destino = a.saida or RESUMO
    antigo = None
    try:
        with open(destino, encoding="utf-8") as f:
            antigo = f.read()
    except OSError:
        pass
    if antigo == txt:
        print("resumo: sem mudança")
        return 0
    with open(destino, "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    print("resumo: %d itens, %.1f KB (catálogo: %.1f KB)" % (
        txt.count("\n") - 2, len(txt.encode()) / 1024, os.path.getsize(a.catalogo or CATALOGO) / 1024))
    return 0


# ---------- buscar ----------

def cmd_buscar(a):
    cat = carregar(a.catalogo)
    der = derivados()
    ult = ultimos_eps(cat, a.nao_usado_desde) if a.nao_usado_desde else {}
    tags = [norm(t) for t in lista_arg(a.tags)]
    texto = norm(a.texto)
    canal = canal_padrao(a)
    if not canal and not a.todos_canais:
        print("ERRO: informe --canal AM|FZ (ou BIBLIOTECA_CANAL). Regra 16/12/2026: cada canal "
              "só usa clipes/imagens com o seu próprio canal_origem. --todos-canais = só consulta.")
        return 2
    achados = []
    for tipo, it in itens(cat):
        if a.tipo and tipo != a.tipo[0]:
            continue
        if a.formato and it.get("formato") != a.formato:
            continue
        if a.cor and cor_de(it, der) != a.cor:
            continue
        if canal and not a.todos_canais and canal_cruzado(it, canal):
            continue
        if aviso(it) == "!" and not a.incluir_nao_usar:
            continue
        ntags = [norm(t) for t in (it.get("tags") or [])]
        if tags:
            bate = [t in ntags for t in tags]
            if not (any(bate) if a.qualquer else all(bate)):
                continue
        if texto and texto not in norm(" ".join([it.get("descricao", ""), it.get("prompt", ""),
                                                 it.get("contexto", ""), " ".join(ntags)])):
            continue
        if a.nunca_usado and it.get("usado_em"):
            continue
        if a.nao_usado_desde and recente(it, ult):
            continue
        if a.livre_para_short and any(u["short"] for u in usos(it)):
            continue
        achados.append((len(it.get("usado_em") or []), tipo, it))
    achados.sort(key=lambda x: x[0])  # menos usados primeiro
    total = len(achados)
    for _, tipo, it in achados[:a.limite]:
        if a.so_ids:
            print(it["id"])
            continue
        partes = [it["id"], "%s %s %s%s" % (tipo, it.get("formato", "?"), cor_de(it, der),
                                            (" %ss" % it["dur"]) if it.get("dur") else "")]
        partes.append("usado: " + (" ".join(usos_cod(it)) or "nunca"))
        if aviso(it):
            partes.append("AVISO" if aviso(it) == "?" else "NAO_USAR")
        if a.todos_canais:
            orig = canal_cod(it.get("canal_origem"))
            partes.append("canal " + orig + ("" if canal and orig.upper() == canal else " (NAO USAR: outro canal)"))
        if a.desc:
            partes.append((it.get("descricao") or "")[:70])
        print(" | ".join(partes))
    if total > a.limite:
        print("... +%d (use --limite)" % (total - a.limite))
    if not total:
        print("nenhum item")
    return 0


# ---------- reservar ----------

def uso_texto(uso, nota=""):
    """"FZ-DE07" -> "FZ DE07"; "FZ-DE07-S1" -> "FZ DE07 Short S1" (formato que os canais já usam)."""
    u = uso_parse(uso)
    if not u:
        return None, None
    txt = "%s %s" % (u["canal"], u["ep"])
    if u["short"]:
        txt += " Short" + ((" " + u["sid"]) if u["sid"] else "")
    if nota:
        txt += " " + nota.strip()
    return txt, uso_parse(txt)


def conflitos_short(it, novo):
    """Usos em OUTRO Short (um Short diferente do 'novo', se informado)."""
    fora = []
    for u in usos(it):
        if not u["short"]:
            continue
        if novo and (u["canal"], u["ep"], u["sid"]) == (novo["canal"], novo["ep"], novo["sid"]) and u["sid"]:
            continue
        fora.append(uso_cod(u))
    return sorted(set(fora))


def cmd_reservar(a):
    cat = carregar(a.catalogo)
    txt, novo = uso_texto(a.uso, a.nota)
    if not txt:
        print("ERRO: --uso inválido (ex.: FZ-DE07, AM-EP38, FZ-DE07-S1)")
        return 2
    por_id = {it.get("id"): it for _, it in itens(cat)}
    ids = lista_arg(a.id)
    faltam = [i for i in ids if i not in por_id]
    if faltam:
        print("ERRO: id não existe: " + ", ".join(faltam))
        return 2
    ult = ultimos_eps(cat, 3)
    # checagens antes de gravar qualquer coisa
    bloqueio = []
    cruzado = []
    for i in ids:
        it = por_id[i]
        orig = canal_cruzado(it, novo["canal"])
        if orig:
            cruzado.append("%s: é do canal %s, não do %s" % (i, orig, novo["canal"]))
        if it.get("NAO_USAR"):
            bloqueio.append("%s: NAO_USAR" % i)
        if novo["short"]:
            c = conflitos_short(it, novo)
            if c:
                bloqueio.append("%s: já usado em outro Short (%s)" % (i, " ".join(c)))
        if novo["abertura"] and any(u["abertura"] for u in usos(it)):
            bloqueio.append("%s: já foi abertura" % i)
    if cruzado:
        for b in cruzado:
            print("PROIBIDO " + b)
        print("nada gravado: regra 16/12/2026, um canal nunca usa clipe/imagem de outro (--forcar não vale aqui)")
        return 1
    if bloqueio and not a.forcar:
        for b in bloqueio:
            print("BLOQUEADO " + b)
        print("nada gravado (use --forcar para gravar mesmo assim)")
        return 1
    mudou = 0
    for i in ids:
        it = por_id[i]
        lista = it.get("usado_em")
        if not isinstance(lista, list):
            lista = it["usado_em"] = []
        if txt in lista:
            print("JA %s: \"%s\"" % (i, txt))
            continue
        rec = [r for r in recente(it, ult) if r != "%s-%s" % (novo["canal"], novo["ep"])]
        lista.append(txt)
        mudou += 1
        print("OK %s += \"%s\"%s" % (i, txt, ("  (atenção: usado há pouco em %s)" % " ".join(rec)) if rec else ""))
    if mudou and not a.simular:
        gravar(cat, a.catalogo)
    elif a.simular:
        print("simulação: nada gravado")
    return 0


# ---------- checar-shorts ----------

def cmd_checar_shorts(a):
    cat = carregar(a.catalogo)
    por_id = {it.get("id"): it for _, it in itens(cat)}
    novo = None
    if a.uso:
        _, novo = uso_texto(a.uso if uso_parse(a.uso) and uso_parse(a.uso)["short"] else a.uso + "-short")
    canal_chk = novo["canal"] if novo else os.environ.get("BIBLIOTECA_CANAL", "").strip().upper()
    ruins = 0
    ids = lista_arg(a.ids)
    for i in ids:
        if i not in por_id:
            print("ERRO %s: id não existe" % i)
            ruins += 1
            continue
        orig = canal_cruzado(por_id[i], canal_chk) if canal_chk else None
        if orig:
            print("PROIBIDO %s: é do canal %s, não do %s" % (i, orig, canal_chk))
            ruins += 1
        c = conflitos_short(por_id[i], novo)
        if c:
            print("REPETIDO %s: já em %s" % (i, " ".join(c)))
            ruins += 1
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        print("REPETIDO na própria lista: " + ", ".join(dup))
        ruins += 1
    if not ruins:
        print("OK: %d itens livres para Short" % len(ids))
    return 1 if ruins else 0


# ---------- stats ----------

def cmd_stats(a):
    cat = carregar(a.catalogo)
    der = derivados()
    hoje = datetime.date.today()
    n = {"c": 0, "i": 0}
    nunca = {"c": 0, "i": 0}
    semana = em_shorts = avisos = 0
    datas = []
    por_canal = {}
    for tipo, it in itens(cat):
        n[tipo] += 1
        if not it.get("usado_em"):
            nunca[tipo] += 1
        if any(u["short"] for u in usos(it)):
            em_shorts += 1
        if aviso(it):
            avisos += 1
        k = canal_cod(it.get("canal_origem"))
        por_canal[k] = por_canal.get(k, 0) + 1
        d = data_de(it, der)
        if d:
            try:
                dd = datetime.date.fromisoformat(d)
            except ValueError:
                continue
            if (hoje - dd).days < 7:
                semana += 1
            if tipo == "c":
                datas.append(dd)
    print("clipes %d | imagens %d | novos em 7 dias %d" % (n["c"], n["i"], semana))
    print("nunca usados: %d clipes, %d imagens | já em Shorts: %d | com aviso: %d" % (
        nunca["c"], nunca["i"], em_shorts, avisos))
    if datas:
        ini = min(datas)
        dia = (hoje - ini).days + 1
        print("meta %d clipes em %d dias: %d (%d%%), dia %d desde %s" % (
            META_CLIPES, META_DIAS, n["c"], round(100 * n["c"] / META_CLIPES), dia, ini.isoformat()))
    else:
        print("meta %d clipes: %d (%d%%)" % (META_CLIPES, n["c"], round(100 * n["c"] / META_CLIPES)))
    print("origem: " + ", ".join("%s %d" % kv for kv in sorted(por_canal.items(), key=lambda kv: -kv[1])))
    ult = ultimos_eps(cat, 3)
    print("últimos 3 eps: " + " | ".join("%s %s" % (c, " ".join(e)) for c, e in sorted(ult.items())))
    return 0


# ---------- linha de comando ----------

def main(argv=None):
    p = argparse.ArgumentParser(prog="biblioteca.py", description="Consulta curta da flow-biblioteca.")
    p.add_argument("--catalogo", help="caminho do catalogo.json (padrão: raiz do repositório)")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("buscar", help="lista curta de ids")
    b.add_argument("--tags", help="separadas por vírgula; todas têm de bater (sem acento/maiúscula)")
    b.add_argument("--qualquer", action="store_true", help="basta uma das tags")
    b.add_argument("--texto", help="trecho na descrição/prompt/contexto/tags")
    b.add_argument("--tipo", choices=["clipe", "imagem"])
    b.add_argument("--formato", choices=["16:9", "9:16"])
    b.add_argument("--cor", choices=["cor", "pb"])
    b.add_argument("--canal", help="seu canal (AM, FZ): só mostra itens com esse canal_origem; "
                   "padrão: variável BIBLIOTECA_CANAL; obrigatório")
    b.add_argument("--todos-canais", action="store_true",
                   help="só consulta: lista todos os canais e marca os de outro canal como NAO USAR")
    b.add_argument("--nao-usado-desde", type=int, metavar="N",
                   help="fora dos últimos N episódios de qualquer canal")
    b.add_argument("--nunca-usado", action="store_true")
    b.add_argument("--livre-para-short", action="store_true", help="nunca usado em Short")
    b.add_argument("--incluir-nao-usar", action="store_true")
    b.add_argument("--limite", type=int, default=20)
    b.add_argument("--so-ids", action="store_true")
    b.add_argument("--desc", action="store_true", help="mostra início da descrição")
    b.set_defaults(f=cmd_buscar)

    r = sub.add_parser("reservar", help="grava uso em usado_em")
    r.add_argument("--id", required=True, help="um id ou vários separados por vírgula")
    r.add_argument("--uso", required=True, help="FZ-DE07 | AM-EP38 | FZ-DE07-S1 (Short)")
    r.add_argument("--nota", default="", help='texto extra, ex.: "abertura"')
    r.add_argument("--forcar", action="store_true")
    r.add_argument("--simular", action="store_true", help="não grava")
    r.set_defaults(f=cmd_reservar)

    c = sub.add_parser("checar-shorts", help="avisa se algum item já esteve em outro Short")
    c.add_argument("--ids", required=True)
    c.add_argument("--uso", help="Short que está sendo montado (ex.: FZ-DE07-S2), para ignorar ele mesmo")
    c.set_defaults(f=cmd_checar_shorts)

    s = sub.add_parser("stats", help="resumo em poucas linhas")
    s.set_defaults(f=cmd_stats)

    m = sub.add_parser("resumo", help="regenera catalogo_resumo.json")
    m.add_argument("--saida")
    m.set_defaults(f=cmd_resumo)

    a = p.parse_args(argv)
    try:
        return a.f(a)
    except (OSError, ValueError) as e:
        print("ERRO: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
