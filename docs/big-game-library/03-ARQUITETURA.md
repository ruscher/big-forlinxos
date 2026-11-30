# 03 — Arquitetura

```
udev ─▶ bigforlinx-media@.service ─▶ media-mount (root: só monta)
                                          │ /run/media/big/<rótulo>
                                          ▼
MediaMonitor (media.py) ── pergunta 1×/montagem (XDG_RUNTIME_DIR, flock) ──▶ MediaPrompt.qml (Modo Jogo)
       │                                                                  └▶ media_prompt.py (desktop)
       │ QProcess, ionice -c2 -n7 + nice 10
       ▼
bigforlinx-game-library  (organizer.py)            bigforlinx-import-games (importer.py)
  scan    ─▶ importer.plan(volume inteiro, strict)    identificação: pasta → conteúdo → extensão
          ─▶ build_plan: confiança, destino, pares    conjuntos (cue/gdi/ccd/mds/m3u), MAME, danos
          ─▶ manifesto em <volume>/.bigforlinx/operations/<id>.json
  apply   ─▶ executa SÓ o manifesto aprovado (diário no próprio manifesto)
  resume  ─▶ termina um manifesto "running" quando o dispositivo volta
  undo    ─▶ devolve ao lugar o que não mudou desde a organização
  trash-* ─▶ lixeira FreeDesktop do dispositivo, agrupada por jogo
```

Um único backend serve o Modo Jogo e o desktop: as duas interfaces chamam os
mesmos comandos (JSON na saída, `PROGRESS i total\ttítulo\tconsole` no stderr).

## Confiança

| Origem da identificação (`importer.Item.how`) | Confiança | Entra no plano padrão |
|---|---|---|
| pasta do console, conteúdo (cabeçalho/assinatura), BIOS, pacote, conjunto MAME com chips ROM | alta | sim |
| extensão exclusiva não ambígua (`.gba`, `.nds`, `.sfc`…) | alta | sim |
| extensão exclusiva mas comum em outros arquivos (`WEAK_EXTENSIONS`), `.7z` com nome de conjunto MAME | média | só se o usuário marcar |
| desconhecido | — | nunca |
| outro sistema, programa, formato errado, conjunto que o MAME não roda | incompatível | nunca |
| vazio, truncado, ilegível, zip corrompido, faixas faltando | danificado | nunca (oferecido para a lixeira) |

## Manifesto (plano + diário)

```json
{
  "version": 1, "id": "20261130-071000-ab12cd", "status": "proposed|running|done|partial|undone|partly-undone",
  "volume": {"path": "/run/media/big/USB", "uuid": "1234-ABCD", "device": "/dev/sda1", "size": 128000000000},
  "root": "Jogos",
  "entries": [{
    "id": "e3", "title": "Metroid", "platform": "gba", "confidence": "high",
    "action": "move|keep|duplicate", "selected": true,
    "state": "planned|moving|done|skipped|failed|undone", "reason": "",
    "moves": [{"src": "Downloads/Metroid.gba", "dst": "Jogos/Game Boy Advance/Metroid.gba",
               "size": 4096, "mtime": 1764497400.0, "done": false}]
  }],
  "counts": {"high": 4, "medium": 0, "organised": 1, "duplicate": 0, "incompatible": 0, "damaged": 0, "unknown": 3},
  "problems": [...], "unknown": ["Fotos/pacman.zip"]
}
```

- Caminhos **relativos ao volume**: o manifesto continua válido se o ponto de
  montagem mudar.
- `size`/`mtime` de cada arquivo no momento da busca: um arquivo alterado
  depois é **pulado** (`changed`); FAT guarda horários de 2 em 2 s, daí a
  tolerância de 2 s.
- Gravação atômica (arquivo temporário + `fsync` + `rename`, e `fsync` do
  diretório quando o sistema de arquivos permite).
- Diário: a entrada vira `moving` **antes** do primeiro `rename`; em um jogo
  de vários arquivos, cada `rename` concluído é gravado. Na retomada, um
  arquivo que já está no destino e não está mais na origem conta como feito.

## Regras de movimentação

- Destino: `<raiz>/<pasta do console>/`. A raiz é `Jogos/`, `Games/` ou
  `ROMs/`, se já existir (nunca se cria uma segunda árvore). A pasta do
  console é uma que o usuário já tenha para ele (`Super Nintendo`, `snes`…),
  senão o nome padrão de `systems.Platform.device_folder`.
- Já organizado: um arquivo em `<raiz>/<pasta deste console>/…` fica onde está.
- Jogo de um arquivo: o arquivo e os acompanhantes de mesmo nome (saves
  `.srm/.sav/...`, *save states*, *patches* `.ips/.bps/.ups`, capa).
- Jogo de vários arquivos: se a pasta contém só este jogo (mais notas e
  capas), a **pasta inteira** muda de lugar (um `rename`); senão, os arquivos
  do conjunto vão para uma pasta nova com o nome do jogo, **mantendo os
  caminhos relativos** usados pelo `.cue`/`.gdi`/`.m3u`. Um membro fora da
  pasta do arquivo principal impede a movimentação (`outside-folder`).
- Colisão de nome: `Nome (2).ext`; arquivo idêntico (tamanho + MD5) no destino
  = duplicado, não é movido.
- `renameat2(RENAME_NOREPLACE)`; sem suporte, verifica e renomeia. Testado em
  vfat, exFAT, NTFS (ntfs3) e ext4.

## Lixeira

`<volume>/.Trash-<uid>/{files,info}` (FreeDesktop). Cada arquivo é uma entrada
padrão (qualquer gerenciador de arquivos restaura); as chaves
`X-BigForlinx-Group/Title/Platform/Reason` permitem restaurar o jogo inteiro.
`Path` é relativo ao topo do dispositivo, como a especificação pede para
lixeiras em `$topdir`. Restaurar nunca sobrescreve um nome usado desde então.
