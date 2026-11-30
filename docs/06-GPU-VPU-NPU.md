# 06 — GPU, VPU e NPU no kernel mainline

Medições feitas na OK3576-C em 29/11/2026: Linux 7.3.6 (Arch Linux ARM),
Mesa 26.3 e o DTB `rk3576-forlinx-ok3576-c`. Os números da coluna "Fábrica" vêm
do relatório original (BSP 6.1.75, MPP e blob Mali).

## GPU — Mali-G52 MC3

| Item | Mainline (Big ForlinxOS) | Fábrica |
|---|---|---|
| Driver de kernel | `panfrost` | `mali` kbase g21p0 |
| Userspace | Mesa 26.3 (Panfrost GL/GLES; PanVK só com `PAN_I_WANT_A_BROKEN_VULKAN_DRIVER=1`: sem ela recusa a Mali-G52 ("not well-tested on v7"); com ela expõe **Vulkan 1.3** — `vulkaninfo`, 30/11 — ainda não validado sob carga) | blob libmali g13p0 (só GLES) |
| Interface do launcher | renderizada pela GPU, confirmada por `/proc/<pid>/fdinfo`: `drm-driver: panfrost` | — |
| glmark2 (es2-wayland 1280×720, em janela) | **726** (Mesa 26.3, GPU a 950 MHz) | 996 (blob libmali) |
| Xorg (modo Desktop) | modesetting + **glamor acelerado** pela GPU | — |

O Panfrost chega a **73 % da pontuação do blob proprietário**. Em troca, oferece
OpenGL ES 3.1 (Vulkan 1.3 do PanVK só por opt-in experimental na Mali-G52), atualizações junto com o Mesa e nenhum binário
fechado. O devfreq leva a GPU a 950 MHz sob carga (`simple_ondemand`): a
diferença é do driver, não da frequência.

## Vídeo (VOP2 / HDMI)

- O U-Boot de fábrica liga o HDMI e o MIPI-DSI para o logo e entrega ao Linux
  um VOP já em funcionamento. O driver mainline não consegue assumir esse VOP:
  ficava sem imagem, com ~92 mil interrupções `POST_BUF_EMPTY` por segundo,
  *timeouts* de IOMMU e a IRQ 31 desativada.
- Correção: o módulo `bigforlinx_vop_reset` (DKMS) pulsa as linhas de reset do
  VOP pelo *reset framework*, antes do `rockchipdrm` (softdep). Resultado: 0
  *underflows* e 1080p60.
- O kernel mainline ainda não lê o EDID pelo DDC nesta placa. O U-Boot de
  fábrica lê, com o mesmo cabo e monitor. Enquanto isso, o
  `bigforlinx-edid-fallback` aplica um EDID conforme (1920×1080 por padrão,
  configurável em `/etc/bigforlinx/display.conf`).

  **Investigação (29/11):**

  | Hipótese | Resultado |
  |---|---|
  | Atraso de SDA do BSP (`rockchip,sda-falling-delay-ns = <360>`) | No RK3576 ele fica no **VO0 GRF + 0x30** (`OSDA_DLYN`/`OSDA_DIV`/`OSDA_DLY_EN`), não no `RK_PLUS_GRF_CON8` do RK3588. Com 360 ns: `div 0`, `dlyn 9` → `0xf0ff9001`. Gravado e confirmado: os erros de I/O diminuem, mas a leitura continua falhando (NACK / bytes zerados). Sozinho, não resolve. |
  | `IOC_MISC_CON1` (0xa404) | o mainline já grava `0x0102`, igual ao BSP (`SET_DLY_EN` + `LNUM=2`) |
  | Pinos DDC, *pull*, GPIO do *level shifter* (GPIO2_B0) | idênticos aos de fábrica |
  | Relógio do I²C | o mainline grava `I2CM_FM_SCL_CONFIG0 = 0x085c085c` (assume ref 428,57 MHz), mas desliga o *fast mode* e nunca programa `I2CM_SM_SCL_CONFIG0`. O BSP calcula o SM a partir do ref real, que aqui é **396 MHz**. É o próximo suspeito. |

  Testar o relógio exige gravar no bloco do controlador HDMI (0x27da0000).
  Ler essa região por `/dev/mem` **derrubou a placa** (reinício pelo watchdog),
  assim como já tinha acontecido com o debugfs do VOP. Não usar acesso direto a
  registradores nesse SoC. O caminho seguro é um `dw_hdmi_qp` com patch via
  DKMS (programar o `SM_SCL_CONFIG0` e o atraso de SDA). Fica como pendência,
  porque o EDID substituto em 1080p atende à grande maioria dos monitores.
- A detecção de cabo (HPD) informa "conectado" mesmo sem cabo. Não afeta o
  uso, mas impede detectar a troca de monitor.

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
