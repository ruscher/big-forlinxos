# 15 — Medidas reais

Placa: Forlinx OK3576-C (RK3576, 2 GB), SSD USB exFAT de 120 GB (83 GB usados,
~600 arquivos de jogos + um backup de eMMC + uma imagem de 16 GB). Tudo medido;
nada estimado.

| Operação | Tempo | CPU | RAM máx | Observação |
|---|---|---|---|---|
| `bigforlinx-game-library scan` (volume inteiro, `ionice -c2 -n7 nice -n10`) | 2,3 s | 2,1 s | 75 MB | lê cabeçalhos, não o arquivo inteiro; plano gravado no SSD |
| `apply` de 10 jogos (renomeações no mesmo exFAT, inclui uma ISO de PS2 de 3,7 GB e um RVZ de 3,1 GB) | 0,88 s | — | — | nenhuma cópia: `rename` |
| Compactar `ddragon/` (23 chips) em `.zip` | < 1 s | — | — | 539 KB, `testzip` ok |
| Importador em modo atalho no volume inteiro (religar a biblioteca) | ~2 s | — | — | 34 atalhos, 0 quebrados |

Testes automáticos: 120+ testes no PC; `test_organizer` também em imagens
reais de vfat, exFAT, NTFS (ntfs3) e ext4 na placa.

## Ainda não medido

- Dispositivo com milhares de jogos (o SSD real tem dezenas): o tempo cresce
  com o número de arquivos lidos; sem cache incremental ainda.
- Impacto da busca durante uma partida pesada (PS2/GameCube): a busca roda com
  a menor prioridade de CPU e disco, mas o número não foi medido.
