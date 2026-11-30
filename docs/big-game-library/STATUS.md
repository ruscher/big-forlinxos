# STATUS — Biblioteca de Jogos

Atualizado: 2026-11-30.

## Checklist

| Etapa | Estado |
|---|---|
| 1. Auditoria | ✅ [01-AUDITORIA.md](01-AUDITORIA.md) |
| 2. Correções A1 A2 A4 A5 A7 | ✅ commit 47d14d0, cada uma com teste que falha antes |
| 3. Organização no dispositivo (`organizer.py`, `bigforlinx-game-library`) | ✅ backend + CLI + testes |
| 4. Lixeira por jogo (listar, restaurar, apagar, esvaziar) | ✅ backend + testes |
| 5. Interface no Modo Jogo (organizar, revisar, progresso, desfazer) | ✅ commits f3804be, 81828f3; validada no ambiente de teste; na TV real falta o teste completo pelo usuário (eu interferia com o uso da TV) |
| 6. Smart Game Repair (diagnóstico de falha de execução) | ⏳ pendente |
| 7. Página "Armazenamento e jogos" (dispositivos, lixeira, histórico) | ⏳ pendente |
| 8. Modo desktop com o mesmo backend | ⏳ pendente |
| 9. Medidas de desempenho na placa | ⏳ pendente |
| A3 (importar usa o resultado aprovado, não uma busca nova) | ⏳ resolvido para a organização; o modo "atalhos/cópia" antigo ainda busca de novo |
| A6 (lixeira por jogo) | ✅ no `organizer`; `importer.trash_damaged` antigo ainda separa arquivos |
| A8 (diagnóstico de falha) | ⏳ etapa 6 |

## Execução real (SSD exFAT de 120 GB da placa, 2026-11-30)

- Busca: 2,3 s, 2,1 s de CPU, 75 MB de RAM máx.
- O primeiro plano propôs movimentos errados (arquivo do backup de fábrica,
  executáveis de um programa Windows, nome numérico); corrigidos com testes
  antes de aplicar.
- Aplicado: 10 jogos em 0,9 s, 0 falhas; biblioteca religada (34 atalhos, 0 quebrados).
- Battletoads (organizado) abriu da biblioteca a partir do lugar novo.

## Testes

| Suíte | Resultado |
|---|---|
| Launcher completo no PC | 103 testes, OK (10 pulados) |
| `test_organizer` em imagens reais na placa | vfat ✅, exFAT ✅, NTFS/ntfs3 ✅, ext4 ✅ (somente leitura pulado em FAT/exFAT: não aceitam `chmod`) |

## Decisões

- Organizar no dispositivo = só `rename` no mesmo sistema de arquivos.
- Diário e planos no próprio dispositivo (`.bigforlinx/`), nunca no eMMC.
- Sem SQLite por enquanto (medir antes).
- Bases No-Intro/Redump/TOSEC não embutidas (licença a avaliar).

## Bugs encontrados e corrigidos nesta rodada

- Prompt de armazenamento aberto por baixo da tela de boas-vindas recebia o A
  (busca invisível) e o foco voltava para a tela inicial (o A seguinte abria um jogo).
- Executáveis de instalação/driver contados como vários jogos de MS-DOS.
- Resumo transbordava o cartão com muitos consoles.

## Pendências registradas

- Conjunto MAME descompactado (`ddragon/`): oferecer "compactar em .zip" como reparo.
- Dolphin: `codehandler.bin` ausente (arquivos de sistema do núcleo) — diagnóstico do Smart Repair.

## Limitações conhecidas

- A busca ainda é completa a cada vez (sem cache incremental).
- Duplicados: só arquivos idênticos no destino exato; grupos de duplicados
  pelo dispositivo inteiro ainda não.
- Btrfs, XFS e F2FS: montados pelo `media-mount`, mas sem teste em imagem
  (faltam `mkfs` na placa).
