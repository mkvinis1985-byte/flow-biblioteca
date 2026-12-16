# Como os canais usam a biblioteca (FZ e AM)

Objetivo: gastar menos tokens e menos créditos do Flow. **Não leia o `catalogo.json` inteiro.**
Use o script ou, se precisar ler algo, só o `catalogo_resumo.json` (cerca de 8 vezes menor).

Painel para ver tudo: https://mkvinis1985-byte.github.io/flow-biblioteca/

> **REGRA DO DONO (16/12/2026): sem troca entre canais.** O AM só usa clipes/imagens com
> `canal_origem` "AM"; o FZ só usa os com "FZ". Nada de itens de outro canal (nem genéricos de
> outros canais, como BP/SCS). O `buscar` exige `--canal` (ou `BIBLIOTECA_CANAL`), o `reservar`
> recusa item de outro canal (o `--forcar` não vale para isso) e o `checar-shorts` marca `PROIBIDO`.

## 1. Antes de gerar clipe novo no Flow, procure o que já existe

```
python3 scripts/biblioteca.py buscar --canal AM --tags "floresta,noite" --formato 16:9 --nao-usado-desde 5
```

Resposta, uma linha por item: `id | tipo formato cor duração | usado: ...`

Opções úteis:
- `--tags a,b` todas as tags têm de bater (sem acento nem maiúscula); `--qualquer` = basta uma
- `--texto "palavra"` procura na descrição, prompt e contexto
- `--tipo clipe|imagem`, `--formato 16:9|9:16`, `--cor cor|pb`
- `--canal AM|FZ` obrigatório (ou `export BIBLIOTECA_CANAL=AM`): só itens do seu canal; `--todos-canais` = só consulta, marca os de outro canal como NAO USAR
- `--nao-usado-desde 3` fora dos últimos 3 episódios de qualquer canal
- `--nunca-usado`, `--livre-para-short`
- `--so-ids` só os ids; `--desc` mostra o início da descrição; `--limite 20`

Itens com `NAO_USAR` ficam de fora. `AVISO` na linha = o item tem `obs` de auditoria; veja no painel antes de usar.

## 2. Ao decidir usar, reserve

```
python3 scripts/biblioteca.py reservar --id fz_kiste_wald --uso FZ-DE07
python3 scripts/biblioteca.py reservar --id a,b,c --uso AM-EP38
python3 scripts/biblioteca.py reservar --id x --uso FZ-DE07 --nota abertura
python3 scripts/biblioteca.py reservar --id x --uso FZ-DE07-S1        (Short 1 do DE07)
```

Grava em `usado_em` no formato de sempre (`"FZ DE07"`, `"FZ DE07 abertura"`, `"FZ DE07 Short S1"`).
Depois faça commit e push do `catalogo.json` no main, como já fazia.

O script recusa (e não grava nada) se o item tem `NAO_USAR`, se já foi abertura e a nota é `abertura`,
ou se é para Short e já esteve em outro Short. `--forcar` grava mesmo assim; `--simular` só mostra.

## 3. Shorts: nunca repetir vídeo ou imagem entre Shorts

```
python3 scripts/biblioteca.py checar-shorts --ids a,b,c
python3 scripts/biblioteca.py checar-shorts --ids a,b,c --uso FZ-DE07-S2
```

`OK` = livres. `REPETIDO id: já em ...` = troque o item. Com `--uso`, o próprio Short não conta como repetição.

## 4. Situação geral

```
python3 scripts/biblioteca.py stats
```

## catalogo_resumo.json

Gerado sozinho pelo workflow `painel` sempre que o `catalogo.json` muda. Não edite.
Uma linha por item: `[id, tipo, formato, cor, dur, tags, usado, aviso]`

- tipo: `c` clipe, `i` imagem
- cor: `cor`, `pb` ou `?` (ainda não analisado)
- usado: `FZ-DE06 AM-EP37`; `:S` ou `:S1` = Short; `:ab` = abertura
- aviso: `!` = NAO_USAR, `?` = tem obs
- `ultimos3` no topo: os 3 episódios mais recentes de cada canal

## O que não muda

- Subir clipes e imagens: `python3 scripts/importar.py importar <CANAL> <pasta> --mapa mapa.json` (primeiro com `--simular`). Faz o ramo `entrada-AAAAMMDD<canal><letra>`, a cópia na pasta partilhada e as entradas do catálogo (com `conta` e `sha256`). À mão só se o programa falhar.
- Entradas novas no `catalogo.json`: mesmo formato. Campos opcionais novos, se quiser gravar: `conta` (conta do Flow), `cor` (`cor` ou `pb`), `data` (`AAAA-MM-DD`). Sem eles, cor e data são calculadas sozinhas.
- Miniaturas, `docs/derivados.json` e `catalogo_resumo.json` são do workflow. Não mexer.
