# 01 — Auditoria da implementação existente

Base: `main` em 574d0d5. Suíte do launcher antes de qualquer mudança:
**88 testes, OK (10 pulados)**.

## O que já existe e funciona (aproveitado, não reescrito)

| Peça | Arquivo | O que faz bem |
|---|---|---|
| Montagem | `rootfs/overlay/usr/lib/bigforlinx/media-mount`, `80-bigforlinx-media.rules` | Monta só o que o usuário pluga (nunca o eMMC, boot/RPMB, loop, zram, fstab), `nosuid,nodev,noexec`, ponto de montagem pelo rótulo/UUID (estável entre portas), resolve dois volumes com o mesmo rótulo |
| Identificação | `importer.py` | Pasta do console → conteúdo (cabeçalhos SNES/Mega Drive, ISO9660 PS1/PS2/PSP, Saturn/Dreamcast/Sega CD, GameCube, PBP, PS-X EXE) → extensão exclusiva; `--strict` para disco inteiro; BIOS por MD5; jogos de outros sistemas (Switch, 3DS, Xbox, PS3) reconhecidos e recusados com motivo; programas Windows/Linux recusados |
| Conjuntos | `importer.set_members` | cue/gdi/ccd/mds/m3u e seus arquivos; faixas não viram jogos soltos; `.cue` gerado para um `.bin` PS1 sem cue |
| Arcade | `mamedb.py` + `data/mame.json.gz` | Conjuntos pelo próprio banco do MAME; BIOS/dispositivos separados; clones avisam o pai ausente |
| Danos | `importer.damage`, `reasons.py` | Vazio, truncado (setor/ISO declarado), ilegível, zip corrompido, faixas faltando |
| Lixeira | `importer.trash` | FreeDesktop `$topdir/.Trash-UID/{files,info}` no próprio dispositivo |
| Biblioteca | `library.py` | Favoritos/tempo de jogo guardados em `history` quando o jogo some e devolvidos quando volta |

## Problemas encontrados (com evidência)

| # | Problema | Evidência | Gravidade |
|---|---|---|---|
| A1 | A busca se restringe a `Jogos/Games/ROMs` quando existem | `media.search_roots` devolve só essas pastas | Alta (requisito) |
| A2 | **Falso positivo de arcade**: um `.zip` pessoal (fotos, documentos) com nome de um conjunto do MAME (`pacman.zip`) vira jogo | `classify_mame` só rejeita quando `sniff` aponta *outro* console; `sniff` devolve `None` para um zip de fotos e o nome casa no banco | Alta (arquivos pessoais podem ser movidos) |
| A3 | Importar e "remover danificados" **refazem a busca** em vez de usar o resultado aprovado | `MediaMonitor.importVolume/trashDamaged` chamam o importador de novo sobre as raízes | Alta (requisito: executar exatamente o plano aprovado) |
| A4 | O aviso "dispositivo conectado" **repete a cada troca de sessão** (e aparece no desktop e no launcher ao mesmo tempo) | `MediaMonitor.refresh` emite `volumeAdded` para todo volume já montado na partida do processo | Média (UX) |
| A5 | A busca atravessa outros sistemas de arquivos montados dentro do volume | `importer.plan` usa `os.walk` sem comparar `st_dev` | Média |
| A6 | A lixeira separa os arquivos de um jogo (cue e bin viram itens independentes) e não guarda plataforma/motivo | `trash_damaged` chama `trash()` arquivo por arquivo | Média |
| A7 | A busca roda com prioridade normal de CPU e E/S, inclusive durante uma partida | `MediaMonitor._run` inicia o importador sem `nice`/`ionice` | Média (desempenho) |
| A8 | Falha de execução = "código ≠ 0 em menos de 5 s"; não distingue BIOS ausente, emulador ausente, núcleo recusado, arquivo danificado | `Home._on_app_finished` | Média |
| A9 | Não existe organização no próprio dispositivo, histórico, desfazer nem retomada de operação interrompida | — | Alta (requisito) |
| A10 | Identidade do jogo = caminho absoluto | `Game.key = path` | Baixa: os atalhos em `~/Jogos/<console>/<nome>` mantêm o nome quando o jogo muda de pasta no dispositivo, então favoritos sobrevivem à organização; renomear o arquivo ainda perde o histórico |
| A11 | O monitor de mídia acorda a cada 5 s além do `QFileSystemWatcher` | `MediaMonitor._poll` | Baixa |

## Fora do escopo desta auditoria

Bases No-Intro/Redump/TOSEC: as DATs têm termos de uso próprios e o pacote não
pode embuti-las sem avaliar licença; a identificação continua por estrutura
interna + banco do MAME (que já é distribuído com o MAME). Ver
[02-PLANEJAMENTO.md](02-PLANEJAMENTO.md).
