# 26 — Como colocar jogos no Big ForlinxOS

A biblioteca fica em `~/Jogos` (ou `~/Games`), com **uma pasta por sistema**
(`snes`, `megadrive`, `psx`, …). O launcher mostra o que estiver nessas
pastas e se atualiza sozinho quando algo muda.

**O Big ForlinxOS não traz jogos nem BIOS.** Use apenas cópias suas.

## Jeito mais fácil: cartão SD ou pendrive

1. No computador, crie uma pasta **`Games`** (ou `ROMs`) na raiz do cartão ou
   pendrive e copie os jogos para lá, como preferir: soltos ou em pastas
   (`SNES`, `Mega Drive`, `PS1`, …).
2. Ligue o cartão/pendrive na placa.
3. Pronto. A placa monta o volume em `/run/media/big/<NOME>`, identifica cada
   jogo e cria **atalhos** em `~/Jogos/<sistema>/`. Nada é copiado: os jogos
   continuam no cartão e não ocupam a memória interna.

Ao remover o cartão, os jogos somem da biblioteca. Ao recolocar, voltam
(o caminho depende do nome do volume, não da porta).

Sistemas de arquivos aceitos: FAT32, exFAT, NTFS e ext4. O volume é montado
com `nosuid,nodev,noexec`: nada nele é executado como programa.

## Pelo terminal

```bash
bigforlinx-import-games /caminho/dos/jogos            # atalhos (padrão)
bigforlinx-import-games --dry-run /caminho            # só mostra o que faria
bigforlinx-import-games --mode copy /caminho          # copia para a memória interna
bigforlinx-import-games --mode move /caminho          # move (mesmo disco)
```

O importador **nunca apaga nem sobrescreve** nada. Se já existir um arquivo
com o mesmo nome, ele mantém o existente e avisa. Rodar de novo não duplica.

## Como cada jogo é identificado

Em ordem de confiança:

1. **Pasta no caminho** com o nome do sistema: `SNES`, `Super Nintendo`,
   `Mega Drive`, `Genesis`, `PS1`, `PlayStation`, `GBA`, `Dreamcast`, …
2. **Conteúdo do arquivo**, obrigatório para extensões que vários sistemas
   usam:

   | Extensão | Como decide |
   |---|---|
   | `.iso` | *magic* do GameCube/Wii; volume ISO9660 `PLAYSTATION` (PS2 se o `SYSTEM.CNF` tem `BOOT2`, senão PS1); `PSP GAME` |
   | `.bin` | cabeçalho `SEGA` (Mega Drive); tamanho de cartucho de Atari 2600; trilha de CD (PS1, Sega CD, Saturn, PC Engine CD) |
   | `.cue` `.ccd` `.m3u` | lê a trilha de dados que eles apontam |
   | `.pbp` | PS1 convertido (`PSISOIMG`) ou PSP |
   | `.exe` | `PS-X EXE` (PS1) ou MS-DOS |
   | `.zip` | um único cartucho dentro → aquele sistema; vários arquivos → arcade (MAME/FBNeo) |
3. **Extensão exclusiva** de um sistema (`.sfc`, `.gba`, `.nds`, `.z64`, …).

Jogos de vários arquivos ficam juntos numa pasta própria: `.cue` + `.bin`,
`.gdi` + trilhas, `.m3u` + discos. Com `.m3u`, aparece **um** jogo por
título, não um por disco.

**BIOS** são reconhecidas pelo MD5 e vão para `~/Jogos/bios`.

Cartuchos zipados (`.zip`/`.7z`) funcionam nos sistemas de cartucho (o
RetroArch extrai sozinho). Jogos de disco precisam estar descompactados ou
em `.chd`. Arquivos `.chd` não são identificados pelo conteúdo: coloque-os
numa pasta com o nome do sistema.

## Implementação

| Parte | Arquivo |
|---|---|
| Identificação e cópia/atalhos | `launcher/bigforlinx_home/importer.py` (testes em `tests/test_importer.py`, com arquivos sintéticos que carregam as assinaturas reais) |
| Comando | `/usr/bin/bigforlinx-import-games` |
| Montagem automática | `80-bigforlinx-media.rules` → `bigforlinx-media@.service` → `/usr/lib/bigforlinx/media-mount` (só cartões SD e USB, nunca a eMMC interna) |
| Atualização do launcher | `QFileSystemWatcher` em `~/Jogos/*` e em `/run/media/big` |
