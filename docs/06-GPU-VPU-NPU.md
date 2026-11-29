# 06 — GPU, VPU e NPU no kernel mainline

Medições feitas na OK3576-C em 29/11/2026: Linux 7.3.6 (Arch Linux ARM),
Mesa 26.3 e o DTB `rk3576-forlinx-ok3576-c`. Os números da coluna "Fábrica" vêm
do relatório original (BSP 6.1.75, MPP e blob Mali).

## GPU — Mali-G52 MC3

| Item | Mainline (Big ForlinxOS) | Fábrica |
|---|---|---|
| Driver de kernel | `panfrost` | `mali` kbase g21p0 |
| Userspace | Mesa 26.3 (Panfrost GL/GLES, **PanVK Vulkan**) | blob libmali g13p0 (só GLES) |
| Interface do launcher | renderizada pela GPU, confirmada por `/proc/<pid>/fdinfo`: `drm-driver: panfrost` | — |
| glmark2 | *pendente* | 996 (es2-wayland 1280×720) |

## VPU — decodificação de vídeo

O mainline expõe o `rkvdec` como decodificador **stateless** (V4L2 Request
API) para **HEVC e H.264**. O FFmpeg do Arch (9.1) **não** tem esse hwaccel.
Por isso o Big ForlinxOS traz:

- `bigforlinx-ffmpeg-v4l2request`: FFmpeg 8.1 com a série V4L2 Request de
  Jonas Karlman (a mesma do LibreELEC), instalado em `/opt/bigforlinx/ffmpeg`,
  sem substituir o FFmpeg do sistema;
- `bigforlinx-moonlight`: Moonlight 6.2 compilado contra ele, que entrega o
  vídeo do stream à GPU sem cópia (DRM PRIME → EGL dma-buf).

| Vídeo de teste | VPU via GStreamer `v4l2codecs` | VPU via FFmpeg `-hwaccel v4l2request` | Software (FFmpeg, 8 threads) | Fábrica (MPP) |
|---|---|---|---|---|
| HEVC 1080p60 | 179,7 fps, CPU 9 % | **248,4 fps, CPU 4 %** | 175 fps, CPU 67 % | — |
| H.264 1080p30 | 89,7 fps, CPU 5 % | 91,2 fps, CPU 2 % | 172 fps, CPU 74 % | — |
| HEVC 4K60 | 73,3 fps, CPU ~0 % | 72,0 fps, CPU 2 % | 63 fps, CPU 79 % | 136 fps |

A CPU é a fração dos 8 núcleos, medida em `/proc/stat` durante a
decodificação.

**Conclusões**

- 1080p60 HEVC sobra com folga (4× tempo real) usando 4 % da CPU. Esse é o
  formato recomendado para o Remote Play.
- 4K60 HEVC roda em tempo real (72 fps), abaixo dos 136 fps do MPP de fábrica.
  O caminho stateless mainline ainda não aproveita todo o hardware.
- No mainline 7.3 ainda não há VP9 nem AV1 para o RK3576: o vídeo cai para
  software. Por isso o Moonlight é configurado em HEVC.

## NPU — RKNN

O driver `rocket` do mainline 7.3 só suporta o RK3588. A NPU do RK3576 não
está disponível nesta pilha. Alternativas futuras (Big AI Edge, opcional):
acompanhar o suporte do `rocket` ao RK3576 upstream, ou oferecer uma entrada de
boot com o kernel BSP só para cargas de IA.

## Térmica

O driver OTP (`nvmem_rockchip_otp`) não vem no kernel do Arch. Sem ele, o TSADC
não recebia calibração e **nenhuma zona térmica era registrada**, ou seja, não
havia throttling. O pacote `bigforlinx-ok3576c-dkms` corrige isso. Agora:

- 6 zonas térmicas: pacote, núcleos big, núcleos little, GPU, NPU e DDR;
- em repouso, com o governador `schedutil`: cerca de 48 °C;
- compilando com os 8 núcleos (FFmpeg): **máximo de 84 °C**, no início do
  throttling, com o dissipador passivo do kit.

**Recomendação:** para cargas longas (emulação pesada, builds), use
ventilação ativa ou um gabinete ventilado.
