# Remote Play 03 — Hardware (medido em 29/11/2026)

| Item | Resultado | Como foi medido |
|---|---|---|
| Decodificação de vídeo | `rkvdec` (H.264/HEVC por V4L2 Request) | `/dev/video0` = rkvdec |
| **Codificação por hardware** | **inexistente no kernel 7.3** | único dispositivo V4L2 é o rkvdec; nenhum driver `hantro`/`rkvenc`; os wrappers `h264_v4l2m2m`/`hevc_v4l2m2m` do FFmpeg não têm dispositivo |
| x264 `ultrafast` + `zerolatency`, 720p | ≈ 79 fps com 4 threads (1,32× o tempo real a 60 fps); 139 fps com 8 | `ffmpeg -f lavfi -i testsrc2=…:rate=60 -t 10 -c:v libx264` |
| x264, 1080p | 0,69× com 4 threads; 69 fps só com as 8 | idem |
| Pacotes ALARM aarch64 | tailscale 1.104.7, zerotier-one 1.16.2, headscale 0.29.8, moonlight-qt 6.2.0, python-qrcode, qrencode | `pacman -Ss` |
| Sunshine | **sem pacote** no ALARM | `pacman -Ss sunshine` vazio |
| Espaço extra | libadwaita 5,6 MiB, tailscale 54 MiB, zerotier 9 MiB (GTK 4 já instalado) | `pacman -Si` |

O fonte de teste (`testsrc2`) também consome CPU, então os números de
codificação são um limite inferior otimista para a codificação, mas um jogo
rodando ao mesmo tempo compete pelos mesmos núcleos. **Leitura:** 720p60 em
software para jogos leves é possível; 1080p com o jogo na mesma placa não é.

**Caminhos para o servidor:** (1) driver mainline do rkvenc — acompanhar o
Armbian/kernel 7.4; (2) build do Sunshine para aarch64 (upstream tem builds
ARM64 para outras distros; no Arch exigiria empacotar) limitado a 720p em
software; (3) não fazer: transmitir o *PC* para o celular já é o caso de uso
coberto pelo Big Remote Play no próprio PC.
