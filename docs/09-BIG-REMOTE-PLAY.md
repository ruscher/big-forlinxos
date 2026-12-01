# 09 — Big Remote Play no Big ForlinxOS

## Objetivo

Fazer da OK3576-C um ótimo cliente de streaming de jogos: o PC roda o jogo,
a placa decodifica o vídeo **na VPU** e mostra na TV com baixa latência.

## Arquitetura

| Camada | Componente | Situação |
|---|---|---|
| Interface 10 pés | página **Remote Play** do Big ForlinxOS Home | implementada; testada no PC |
| Pareamento, rede privada (Tailscale/ZeroTier/Headscale) | **Big Remote Play** (Python/GTK4, `arch=any`) | reutilizado como está; empacotamento ARM pendente |
| Cliente de streaming | **moonlight-qt 6.2**: pacote `bigforlinx-moonlight` (`moonlight-bf`), compilado contra o FFmpeg com V4L2 Request | **validado na placa** |
| Decodificação | FFmpeg 8.1 + V4L2 Request → `rkvdec` (HEVC/H.264) → DRM-PRIME → EGL (sem cópia) | **validado: 60 fps na VPU** |

### Por que moonlight-qt e não moonlight-embedded

- O moonlight-embedded não está no Arch ARM. O backend MPP dele exige o
  kernel BSP.
- O moonlight-qt usa FFmpeg e tem renderizador DRM/EGL. Com o kernel mainline,
  o caminho de hardware é o V4L2 stateless, que o FFmpeg 9 suporta.
- O Big Remote Play já chama `moonlight`/`moonlight-qt` e edita o `Moonlight.conf`
  dele. A integração fica direta.

**Risco confirmado e resolvido:** o FFmpeg do Arch não tem o hwaccel
`v4l2request`. Por isso o Big ForlinxOS traz o próprio FFmpeg
(`bigforlinx-ffmpeg-v4l2request`, em `/opt/bigforlinx/ffmpeg`), e o Moonlight
é compilado contra ele (`bigforlinx-moonlight`). O renderizador Vulkan
(libplacebo) fica desligado: o caminho DRM/EGL é o melhor para o Mali-G52.

## Resultado medido na placa (29/11/2026)

Host: PC com Big Remote Play / Sunshine (AMD, codificação VAAPI), rede cabeada.
Cliente: OK3576-C, kernel 7.3.6, saída HDMI 1024×768.

`moonlight-bf stream <host> Desktop --1080 --fps 60 --video-codec HEVC --video-decoder hardware`

| Medida | Resultado |
|---|---|
| Decodificador escolhido | `hevc_v4l2request` → `rkvdec` (7.3.6), quadros `drm_prime`, renderizador EGL/GLES com backend DRM |
| Quadros decodificados pela VPU | **60/s** (interrupções do `27b00000.video-codec`), ou seja, 100 % na VPU |
| CPU do Moonlight | **36 % de um núcleo** (~4,5 % da placa) |
| CPU total da placa durante o stream | **11 %**, incluindo ~5 % da tempestade de IRQ do VOP (ver [30](30-PROGRESS.md)) |
| Memória do Moonlight (RSS) | 182 MiB; placa inteira 502 MiB |
| Pareamento | `moonlight-bf pair <host> --pin NNNN`, com o PIN digitado no Big Remote Play |

Observações:

- O Sunshine do host estava limitado a **3 Mbps** (`max_bitrate = 3000`). Para
  1080p60 em rede cabeada, o recomendado é 20 Mbps.
- O nome do processo é `moonlight-bf` (link simbólico para
  `/opt/bigforlinx/moonlight/bin/moonlight`).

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
moonlight-bf stream <host> Desktop --resolution 1920x1080 --fps 60 --bitrate 20000 \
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
| Sair do stream | START por 3 s, ou SELECT+START (ou HOME) por 1 s, pelo launcher |
