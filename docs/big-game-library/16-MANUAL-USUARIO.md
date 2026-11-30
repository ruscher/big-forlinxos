# 16 — Manual: Biblioteca de Jogos

## Conectar e organizar

1. Conecte o pendrive, cartão ou disco com jogos (em qualquer pasta).
2. Na TV aparece **Dispositivo de armazenamento conectado**. Escolha
   **Procurar jogos**. Nada é alterado nessa etapa.
3. Em **Encontramos seus jogos!** você vê quantos foram identificados, quantos
   podem ser organizados, quantos já estão organizados e quantos têm problemas.
   - **Organizar automaticamente** (recomendado): cada jogo vai para a pasta do
     seu console em `Jogos/` **no próprio dispositivo**. Nada é apagado.
   - **Revisar jogos encontrados**: a lista completa, de onde → para onde.
     **A** marca/desmarca. Itens "incerto" só vão se você marcar.
   - **Jogar direto do dispositivo**: não muda nada; só adiciona à biblioteca.
   - **Copiar para a memória interna**: quando há espaço.
4. Durante a organização a tela mostra "3 de 10" e o jogo atual. Se o
   dispositivo for removido ou faltar energia, na próxima conexão aparece
   **Concluir a organização interrompida**.
5. No fim, **Desfazer organização** devolve tudo ao lugar (menos o que você
   alterou depois). A biblioteca já está atualizada.

O que nunca é movido: arquivos pessoais, jogos com identificação incerta (a
menos que você marque), backups (pastas com lista de checksums ou imagens de
disco), jogos de PC (Windows/Linux).

## Quando um jogo não abre

Ao voltar ao menu aparece **Não foi possível iniciar este jogo**, com o
possível motivo. A primeira opção é a mais provável de resolver. Se o problema
for do emulador ou da configuração (BIOS, arquivos do emulador), o jogo **não**
é oferecido para a lixeira: o arquivo está bom.

## Configurações → Armazenamento e jogos

- Cada dispositivo: tamanho, espaço livre, jogos na biblioteca.
- **Lixeira (Trash)**: fica no próprio dispositivo (`.Trash-1000`). Restaurar,
  excluir para sempre, esvaziar. Mover para a lixeira não libera espaço até
  esvaziar. Um jogo de vários arquivos é restaurado inteiro.
- **Histórico de organização**: desfazer uma organização antiga.
- **Jogos ocultos**: mostrar de novo.

## No modo desktop

O mesmo fluxo aparece em janelas: Organizar automaticamente, Revisar (lista com
caixas de marcar), Jogar direto, Cancelar, e Desfazer no resultado.

## Pelo terminal

```bash
bigforlinx-game-library scan /run/media/big/<DISPOSITIVO>          # só o plano
bigforlinx-game-library apply <DISPOSITIVO> <PLANO.json>           # executa o plano
bigforlinx-game-library undo <DISPOSITIVO> <PLANO.json>            # desfaz
bigforlinx-game-library history|trash-list|trash-empty <DISPOSITIVO>
```
