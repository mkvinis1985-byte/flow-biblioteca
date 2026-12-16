#!/usr/bin/env python3
"""Teste do importador (scripts/importar.py) contra uma biblioteca de mentira (repositório local) e clipes sintéticos (ffmpeg).
Nada toca na biblioteca verdadeira. Uso: python3 scripts/teste_importar.py"""
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
FALHAS = []


def sh(cmd, cwd=None, check=True):
    return subprocess.run(cmd, shell=True, cwd=cwd, text=True, capture_output=True, check=check)


def confere(nome, cond, extra=""):
    print(("  ok   " if cond else "  FALHA ") + nome + ("" if cond else f" — {str(extra)[-700:]}"))
    if not cond:
        FALHAS.append(nome)


def clipe(path, w, h, seg, semente=1):
    sh(f"ffmpeg -y -loglevel error -f lavfi -i testsrc2=s={w}x{h}:r=24:d={seg} -vf hue=h={semente * 40} -pix_fmt yuv420p '{path}'")


def imagem(path, w, h):
    sh(f"ffmpeg -y -loglevel error -f lavfi -i testsrc2=s={w}x{h}:d=1 -frames:v 1 '{path}'")


def main():
    T = tempfile.mkdtemp(prefix="ti_"); orig, w = f"{T}/origem.git", f"{T}/repo"
    sh(f"git init -q --bare {orig} && git clone -q {orig} {w} 2>/dev/null")
    os.makedirs(f"{w}/scripts"); os.makedirs(f"{w}/entrada"); shutil.copy(os.path.join(AQUI, "importar.py"), f"{w}/scripts/importar.py")
    cat = {"clipes": [{"id": "am_antigo", "arquivo": "am_antigo.mp4", "canal_origem": "AM", "usado_em": []}], "imagens": []}
    open(f"{w}/catalogo.json", "w", encoding="utf-8").write(json.dumps(cat, ensure_ascii=False, indent=1))
    open(f"{w}/entrada/esquecido.mp4", "w").write("ficheiro antigo esquecido no main")
    sh("git config user.name t; git config user.email t@t; git checkout -q -b main; git add -A; git commit -qm ini; git push -q origin main;"
       " git checkout -q -b claude/trabalho", cwd=w)
    D = f"{T}/Downloads"; os.makedirs(D)
    clipe(f"{D}/Cinematic_shot_empty_courtroom_abc123.mp4", 1280, 720, 8, 1); clipe(f"{D}/Vertical_hotel_corridor_xyz.mp4", 720, 1280, 8, 2)
    imagem(f"{D}/Generated_image_notebook.jpeg", 2720, 1530); clipe(f"{D}/filme_longo.mp4", 1280, 720, 40, 3); clipe(f"{D}/pequeno.mp4", 640, 360, 6, 4)
    open(f"{D}/partido.mp4", "wb").write(b"\x00\x00\x00\x18ftypmp42 isto nao e um video")
    shutil.copy(f"{D}/Cinematic_shot_empty_courtroom_abc123.mp4", f"{D}/copia_do_tribunal.mp4")
    imp = lambda *a: subprocess.run([sys.executable, f"{w}/scripts/importar.py", *a], text=True, capture_output=True, env=dict(os.environ, IMPORTAR_ESPERA_PASTA="0"))
    ramos = lambda: sorted(x.split("refs/heads/")[1] for x in sh(f"git --git-dir {orig} show-ref --heads").stdout.split("\n") if "refs/heads/" in x)
    pad = {"ep": "EP99", "conta": "conta-teste", "pais": "PL", "epoca": "anos 2020", "contexto": "caso de teste", "uso": "AM EP99"}

    def mapa(itens, padrao=pad):
        f = f"{T}/mapa.json"; json.dump({"padrao": padrao, "itens": itens}, open(f, "w"), ensure_ascii=False); return f
    bons = [{"arquivo": "courtroom_abc123", "id": "am_ep99_sala_sadowa", "descricao": "Sala de tribunal vazia | sem rosto", "prompt": "Empty courtroom", "uso": "AM EP99 abertura"},
            {"arquivo": "Vertical_hotel_corridor_xyz.mp4", "id": "am_ep99_korytarz_v", "descricao": "Corredor de hotel | sem pessoas"},
            {"arquivo": "Generated_image_notebook", "id": "am_img_ep99_zeszyt", "descricao": "Caderno aberto | sem texto legível", "tags": ["zeszyt"]}]

    r = imp("listar", D)
    confere("listar mostra os ficheiros com duração/resolução e o que não abre", "1280x720 16:9 8.0s" in r.stdout and "720x1280 9:16" in r.stdout and "2720x1530" in r.stdout and "NÃO ABRE" in r.stdout, r.stdout)

    dest = f"{T}/partilhada"
    r = imp("importar", "AM", D, "--mapa", mapa(bons), "--destino", dest, "--simular")
    confere("simulação: sai 0 e não altera nada", r.returncode == 0 and "SIMULAÇÃO: 3" in r.stdout and not os.path.exists(dest) and ramos() == ["main"], r.stdout + r.stderr)

    ruins = [({"arquivo": "courtroom_abc123", "id": "fz_ep99_sala", "descricao": "x"}, "id tem de ser"),
             ({"arquivo": "courtroom_abc123", "id": "am_EP99 Sala", "descricao": "x"}, "id tem de ser"),
             ({"arquivo": "nao_existe", "id": "am_ep99_x1", "descricao": "x"}, "não encontrado"),
             ({"arquivo": ".mp4", "id": "am_ep99_x2", "descricao": "x"}, "ficheiros batem"),
             ({"arquivo": "partido.mp4", "id": "am_ep99_x3", "descricao": "x"}, "não abre"),
             ({"arquivo": "filme_longo.mp4", "id": "am_ep99_x4", "descricao": "x"}, "fora de 2–20 s"),
             ({"arquivo": "pequeno.mp4", "id": "am_ep99_x5", "descricao": "x"}, "720p"),
             ({"arquivo": "Generated_image_notebook", "id": "am_ep99_zeszyt", "descricao": "x"}, "imagem tem de se chamar"),
             ({"arquivo": "courtroom_abc123", "id": "am_antigo", "descricao": "x"}, "já existe no catálogo"),
             ({"arquivo": "courtroom_abc123", "id": "am_ep99_semdesc"}, "falta `descricao`")]
    for it, esperado in ruins:
        r = imp("importar", "AM", D, "--mapa", mapa([it]), "--destino", dest)
        confere(f"recusa: {esperado}", r.returncode == 1 and esperado in r.stdout and not os.path.exists(dest) and ramos() == ["main"], r.stdout + r.stderr)
    r = imp("importar", "AM", D, "--mapa", mapa([bons[0], {"arquivo": "copia_do_tribunal.mp4", "id": "am_ep99_sala_b", "descricao": "x"}]), "--destino", dest)
    confere("recusa: mesmo ficheiro duas vezes no lote", r.returncode == 1 and "MESMO ficheiro" in r.stdout, r.stdout)
    r = imp("importar", "AM", D, "--mapa", mapa(bons, {k: v for k, v in pad.items() if k != "conta"}), "--destino", dest)
    confere("recusa: sem a conta do Flow", r.returncode == 1 and "falta `conta`" in r.stdout and ramos() == ["main"], r.stdout)

    r = imp("importar", "AM", D, "--mapa", mapa(bons), "--destino", dest, "--sem-pr", "--sem-esperar")
    rs = ramos(); ent = [x for x in rs if x.startswith("entrada-")]
    confere("importar: sai 2 (falta só juntar o catálogo), 1 ramo entrada-…ama e o ramo de trabalho", r.returncode == 2 and len(ent) == 1 and ent[0].endswith("ama") and "claude/trabalho" in rs, r.stdout + r.stderr + str(rs))
    arqs = sh(f"git --git-dir {orig} ls-tree --name-only {ent[0]} entrada/").stdout.split() if ent else []
    confere("ramo de entrada leva SÓ os 3 ficheiros novos, já com o nome da biblioteca", arqs == ["entrada/am_ep99_korytarz_v.mp4", "entrada/am_ep99_sala_sadowa.mp4", "entrada/am_img_ep99_zeszyt.jpg"], arqs)
    ok = True
    for nome, src in (("am_ep99_sala_sadowa.mp4", "Cinematic_shot_empty_courtroom_abc123.mp4"), ("am_img_ep99_zeszyt.jpg", "Generated_image_notebook.jpeg")):
        h = hashlib.sha256(open(f"{D}/{src}", "rb").read()).hexdigest()
        ok = ok and hashlib.sha256(gzip.open(f"{dest}/{nome}.gz").read()).hexdigest() == h and h in open(f"{dest}/LEIA.txt").read()
    confere("cópia na pasta partilhada: .gz igual ao original e sha256 no LEIA.txt", ok)
    c = json.loads(sh(f"git --git-dir {orig} show claude/trabalho:catalogo.json").stdout); txt = sh(f"git --git-dir {orig} show claude/trabalho:catalogo.json").stdout
    cl = {x["id"]: x for x in c["clipes"]}; im = {x["id"]: x for x in c["imagens"]}
    a = cl.get("am_ep99_sala_sadowa", {}); v = cl.get("am_ep99_korytarz_v", {}); z = im.get("am_img_ep99_zeszyt", {})
    confere("catálogo: 2 clipes + 1 imagem nas listas certas, antigo mantido", len(c["clipes"]) == 3 and len(c["imagens"]) == 1 and "am_antigo" in cl, (list(cl), list(im)))
    confere("catálogo: campos do clipe (canal, conta, ep, duração, resolução, formato, uso, sha256)", a.get("canal_origem") == "AM" and a.get("conta") == "conta-teste"
            and a.get("ep_origem") == "EP99" and a.get("dur") == 8 and a.get("res") == "1280x720" and a.get("formato") == "16:9" and a.get("usado_em") == ["AM EP99 abertura"]
            and len(a.get("sha256", "")) == 64 and a.get("release", "").startswith("clipes-") and a.get("rotulo_obrigatorio"), a)
    confere("catálogo: vertical 9:16 e imagem com tipo/res/tags", v.get("formato") == "9:16" and v.get("usado_em") == ["AM EP99"] and z.get("tipo") == "imagem"
            and z.get("res") == "2720x1530" and z.get("tags") == ["zeszyt"] and "Nano Banana" in z.get("gerador", ""), (v, z))
    confere("catálogo: mesmo formato do ficheiro (indent 1, sem linha final)", txt.rstrip("\n") == json.dumps(c, ensure_ascii=False, indent=1))

    sh(f"git --git-dir {orig} update-ref refs/heads/main refs/heads/claude/trabalho; git --git-dir {orig} update-ref -d refs/heads/{ent[0]}")   # „merge” + workflow apagou o ramo
    r = imp("importar", "AM", D, "--mapa", mapa(bons), "--destino", dest, "--sem-pr", "--sem-esperar")
    confere("repetir depois do merge: sai 0, nenhum ramo de entrada novo, catálogo sem duplicados", r.returncode == 0 and not [x for x in ramos() if x.startswith("entrada-")]
            and len(json.loads(sh(f"git --git-dir {orig} show main:catalogo.json").stdout)["clipes"]) == 3, r.stdout + r.stderr)
    r = imp("importar", "AM", D, "--mapa", mapa([{"arquivo": "copia_do_tribunal.mp4", "id": "am_ep99_sala_outra", "descricao": "x"}]), "--destino", dest, "--sem-pr", "--sem-esperar")
    confere("recusa: ficheiro que já está na biblioteca com outro id (sha256)", r.returncode == 1 and "já está na biblioteca como am_ep99_sala_sadowa" in r.stdout, r.stdout)
    clipe(f"{D}/novo_clipe.mp4", 1280, 720, 8, 5)
    sh(f"git --git-dir {orig} update-ref refs/heads/entrada-$(date -u +%Y%m%d)ama refs/heads/main")   # já há um ramo „a” hoje
    r = imp("importar", "AM", D, "--mapa", mapa([{"arquivo": "novo_clipe.mp4", "id": "am_ep99_novo", "descricao": "x"}]), "--destino", dest, "--sem-pr", "--sem-esperar")
    confere("2.º lote do dia usa a letra seguinte (…amb)", any(x.endswith("amb") for x in ramos()), ramos())

    shutil.rmtree(T, ignore_errors=True)
    print(f"\n{'TUDO OK' if not FALHAS else str(len(FALHAS)) + ' FALHA(S): ' + str(FALHAS)}")
    return 1 if FALHAS else 0


if __name__ == "__main__":
    sys.exit(main())
