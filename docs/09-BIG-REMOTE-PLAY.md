# 09 — Big Remote Play no Big ForlinxOS

## Objetivo

Fazer da OK3576-C um ótimo cliente de streaming de jogos: o PC roda o jogo,
a placa decodifica o vídeo **na VPU** e mostra na TV com baixa latência.

## Arquitetura

| Camada | Componente | Situação |
|---|---|---|
| Interface 10 pés | página **Remote Play** do Big ForlinxOS Home | implementada; testada no PC |
| Pareamento, rede privada (Tailscale/ZeroTier/Headscale) | **Big Remote Play** (Python/GTK4, `arch=any`) | reutilizado como está; empacotamento ARM pendente |
| Cliente de streaming | **moonlight-qt 6.2** (binário `moonlight`, pacote do Arch ARM) | no perfil `gaming` |
| Decodificação | FFmpeg → V4L2 stateless (`rkvdec`, H.264/HEVC) → DRM-PRIME | **a validar no hardware** |

### Por que moonlight-qt e não moonlight-embedded

- O moonlight-embedded não está no Arch ARM. O backend MPP dele exige o
  kernel BSP.
- O moonlight-qt usa FFmpeg e tem renderizador DRM/EGL. Com o kernel mainline,
  o caminho de hardware é o V4L2 stateless, que o FFmpeg 9 suporta.
- O Big Remote Play já chama `moonlight`/`moonlight-qt` e edita o `Moonlight.conf`
  dele. A integração fica direta.

**Risco conhecido:** se o FFmpeg do Arch ARM não tiver o hwaccel
`v4l2request` habilitado, o Moonlight cai para decodificação por software. Os
4 A72 aguentam 1080p60 H.264, mas não 4K. A página Sistema mostra se o
decodificador está ativo durante o stream (estado runtime-PM do rkvdec), então
o usuário **vê** se a VPU está sendo usada. Plano B, se necessário: empacotar
um FFmpeg com `--enable-v4l2-request` ou um backend V4L2 no Moonlight.

## Perfis de streaming (pontos de partida, a ajustar com medições)

| Perfil | Resolução | FPS | Bitrate | Codec |
|---|---|---|---|---|
| Econômico | 1280×720 | 30 | 5 Mbps | HEVC |
| Equilibrado | 1280×720 | 60 | 10 Mbps | HEVC |
| **Recomendado** (padrão) | 1920×1080 | 60 | 20 Mbps | HEVC |
| Alta qualidade | 1920×1080 | 60 | 40 Mbps | HEVC |
| Ultra | 2560×1440 | 60 | 50 Mbps | HEVC |
| Cinema | 3840×2160 | 60 | 80 Mbps | HEVC |

Linha de comando gerada (`launcher/bigforlinx_home/app.py`):

```
moonlight stream <host> Desktop --resolution 1920x1080 --fps 60 --bitrate 20000 \
  --display-mode fullscreen --video-decoder hardware --video-codec HEVC --frame-pacing
```

O HEVC é preferido: a mesma qualidade sai com bitrate menor, e o rkvdec do
RK3576 decodifica HEVC 4K (136 fps medidos no MPP de fábrica).

## Ajustes de sistema já aplicados no overlay

- `net.core.rmem_max = 8 MiB`: absorve rajadas de bitrate (RTP/UDP);
- `fq_codel` como qdisc padrão;
- duas NICs na mesma sub-rede sem rota pela interface sem link
  (`ignore_routes_with_linkdown`, `arp_ignore`/`arp_announce`). Esse problema
  causava 50 % de perda de pacotes no sistema de fábrica;
- firewall: só tráfego iniciado pela placa (o Moonlight abre a sessão), mDNS
  liberado para descoberta.

## Validação planejada (critérios de aceite)

| Teste | Meta |
|---|---|
| 1080p60 HEVC 20 Mbps por 30 min, cabo | 0 travamentos, < 0,5 % de frames perdidos, decode < 5 ms (estatísticas do Moonlight, Ctrl+Alt+Shift+S) |
| VPU em uso | `rkvdec` em runtime `active` durante o stream; CPU < 40 % |
| Latência ponta a ponta | medida com câmera de 240 fps (tela do PC × TV) |
| 4K60 | experimental, documentar o resultado real |
| Controles | Xbox (xpad), DualSense (hid-playstation), 8BitDo e genéricos repassados ao host |
| Sair do stream | SELECT+START (ou HOME) por 1 s, pelo launcher |
