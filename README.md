# flow-biblioteca

Clipes de reconstrução gerados por IA (Google Flow / Veo), partilhados pelos canais do dono
(AM = Akta Milczenia, FZ = Fallzeichen, ...). **Todas as cenas são reconstruções geradas por IA.**

- Vídeos: anexos do Release do mês (`clipes-AAAA-MM`).
  Baixar: `curl -sSL -o X.mp4 https://github.com/mkvinis1985-byte/flow-biblioteca/releases/download/<release>/<arquivo>`
- Catálogo: `catalogo.json` (id, arquivo, release, canal_origem, gerador, dur, res, formato, descricao, tags, contexto, rostos, usado_em, pais).

## Regras de uso
- ABERTURA (rígido): todo vídeo abre com vídeo em movimento, nunca cena parada. Filmagem real forte do caso (com uso permitido) tem prioridade; se não houver, cena Flow nova e exclusiva, nunca reutilizada. Ao usar como abertura, gravar em usado_em "<CANAL> EPxx abertura" — esse clipe não volta a abrir nenhum vídeo.
- Clipes 720p em vídeo 1080p: escalar bem (lanczos), trechos de 3–6 s, mesma cor e granulação em todos os clipes do episódio.
- Usar quando não houver imagem real que sirva e o clipe couber no contexto (ex.: milícia PRL só Leste europeu).
- Rosto gerado visível ou cena que possa passar por real: etiqueta discreta "rekonstrukcja"/"Rekonstruktion" + caixa de IA no upload. Nunca como imagem de vítima/suspeito real.
- Fora da abertura: reusar o que tiver ligação com o episódio, quantos clipes ele pedir. Clímax e cena da capa de preferência novos; ao reusar, variar trecho/enquadramento/velocidade; clipe que foi destaque não volta como destaque; evitar muitos clipes de um episódio no seguinte e o mesmo clipe 2x no mesmo vídeo. O canal não pode parecer feito em massa.
- Ao usar: acrescentar "<CANAL> EPxx" em `usado_em`.

## Subir clipes novos — um comando (`scripts/importar.py`)
Depois de baixar do Flow (720p) e copiar os ficheiros da pasta Downloads para a máquina de trabalho:
```
python3 scripts/importar.py listar <pasta_com_os_downloads>                 # o que há (duração, resolução, hora)
python3 scripts/importar.py importar <CANAL> <pasta> --mapa mapa.json --simular   # confere tudo, não altera nada
python3 scripts/importar.py importar <CANAL> <pasta> --mapa mapa.json             # faz a entrada inteira
```
`mapa.json` diz qual ficheiro vira qual id e a descrição (formato no cabeçalho do script). O programa confere cada ficheiro (abre, duração, resolução, nome, repetido por sha256), guarda cópia conferida em `/mnt/project-files/<canal>_<ep>_flow/` (.gz + LEIA.txt), cria o ramo `entrada-*` só com os ficheiros novos e acrescenta as entradas no `catalogo.json` (canal_origem, conta, ep_origem, dur, res, formato, data, sha256) com PR e merge. Saída 2 = repetir o mesmo comando daqui a uns minutos (anexo ainda a chegar ao Release). Teste: `python3 scripts/teste_importar.py` (biblioteca de mentira, nada toca na verdadeira).

### À mão (reserva)
1. No Flow: baixar em 720p (Tamanho original) → vai para a pasta Downloads do PC.
2. Copiar o ficheiro para o ambiente de trabalho e renomear `<canal>_<nome>.mp4` (ex.: `am_fuga_bloki.mp4`, `fz_tatort_nacht.mp4`; vertical: sufixo `_v`).
3. Criar ramo `entrada-AAAAMMDD<canal><letra>` com os vídeos na pasta `entrada/`, push.
   O workflow `arquivar clipes` (grátis, repo público) anexa-os ao Release do mês e apaga o ramo.
4. Acrescentar as entradas no `catalogo.json` (no main) e confirmar que o anexo existe.
Nunca pôr vídeos no main nem noutros repositórios.

## Imagens (Nano Banana)
Imagens geradas no Flow (Nano Banana, 16:9, 2720×1530) entram pelo mesmo caminho: ficheiros `<canal>_nb_<nome>.jpg` em `entrada/` num ramo `entrada-*`; o workflow anexa-os ao Release do mês. No `catalogo.json` ficam na lista `imagens` (id, arquivo, release, canal_origem, gerador, res, prompt, descricao, tags, rostos, rotulo_obrigatorio, usado_em). Uso: sempre com rótulo „REKONSTRUKTION (KI)“ / „REKONSTRUKCJA (AI)“; nunca como foto de pessoa real do caso.

## Painel e ferramentas
- Painel (miniaturas, filtros, onde cada item foi usado): https://mkvinis1985-byte.github.io/flow-biblioteca/
- Canais: usar `scripts/biblioteca.py` e `catalogo_resumo.json` em vez de ler o catálogo inteiro. Ver `README_CANAIS.md`.
- O workflow `painel` gera miniaturas (`docs/thumbs`), `docs/derivados.json` e `catalogo_resumo.json` quando o `catalogo.json` muda ou depois de um ramo `entrada-*`.
