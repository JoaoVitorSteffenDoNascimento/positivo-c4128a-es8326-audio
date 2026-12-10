# Positivo C4128A-14 — solução de áudio ES8326

Contribuição de um usuário de notebook Positivo C4128A-14 usando Arch Linux (kernel `7.3.6-arch1-2`). **Os alto-falantes internos e a alternância automática com fone de ouvido P2 (mutando os alto-falantes quando o fone é conectado) estão funcionando normalmente com esta solução**, segundo confirmação física no computador original. **Microfone e HDMI ainda não foram validados.**

A solução combina três peças:
1. Parâmetro de módulo do kernel `options snd_soc_sof_es8336 quirk=0x40` (`SOF_ES8336_JD_INVERTED`), corrigindo a polaridade invertida do sensor `Headphone Jack` do hardware.
2. Perfil ACP/WirePlumber customizado com rotas separadas para alto-falantes (`vision14-speaker`) e fone P2 (`vision14-headphones`), alternando `Speaker Switch` e `Headphone Switch` e inicializando os ganhos digitais do codec em até `0 dB` pelo TLV do driver.
3. Daemon de usuário (`src/vision14_jack_reopen.py` + `config/vision14-jack-reopen.service.template`) que suspende e reativa rapidamente o sink (`pactl suspend-sink`) ao detectar troca de porta no PipeWire.

## Por que `quirk=0x40` e o daemon `vision14_jack_reopen.py` são necessários

Nos testes físicos com `linux 7.3.6.arch1-2`, `sof-firmware 2026.09.2-1`, `PipeWire 1.6.12` e `WirePlumber 0.5.19`, identificamos duas causas na raiz do problema:

1. **Polaridade invertida do sensor P2 (`quirk mask 0x0`):** sem `quirk=0x40`, o driver `snd_soc_sof_es8336` não passa `everest,jack-detect-inverted` ao codec `es8326`. Assim, o kernel interpreta fone conectado como removido, executa a rotina de remoção em `es8326_jack_detect_handler` e zera `Headphone Switch`.
2. **Standby do codec ES8326 com PCM aberto (`0x02` e `0x07`):** sempre que o conector P2 muda de estado enquanto um stream PCM0 está em execução (como o navegador), o DAPM transita brevemente por `SND_SOC_BIAS_STANDBY`, onde `es8326_set_bias_level` grava `0x02 |= 0xc0` e `0x07 |= 0x80` (desligando clock/DAC/estágio analógico). Ao retornar para `SND_SOC_BIAS_ON`, `es8326_set_bias_level` não limpa esses bits — apenas `es8326_mute(0)` na abertura de PCM os limpa (`02: 00`, `07: 6d`). Fechar e reabrir o PCM0 via `pactl suspend-sink ... 1` seguido de `0` (~150 ms) resolve o silêncio imediato sem interromper os aplicativos.

## Sintoma observado em outras distribuições

Segundo o relato do proprietário, em testes anteriores com **Zorin OS e Linux Mint**, o áudio funcionava inicialmente por aproximadamente **10–15 minutos** e depois desaparecia, retornando somente após reiniciar o computador. As versões dessas distribuições e dos kernels usados não foram registradas.

Se outro usuário de Positivo C4128A-14 com codec ES8326 encontrar esse comportamento, esta solução pode ser testada após conferir a compatibilidade do hardware e preparar backup. Este projeto não declara suporte universal nem sucesso em todas as distribuições ou modelos Positivo.

## Uso pela comunidade

Código disponibilizado sob **BSD-3-Clause**: a comunidade pode usar, estudar, adaptar e redistribuir, respeitando a licença e os avisos. Mantenedores podem aproveitar a solução e os diagnósticos para desenvolver uma correção upstream. Não é um lançamento oficial da Positivo.

## Conteúdo

- `src/`: scripts Python (`audio_interno.py`, `corrigir_audio.py`, `alsa_controles.py`, `vision14_jack_reopen.py`) e implementação C nativa (`audio_interno.c`, `audio_mixer.c`, `audio_alsa.c`).
- `config/`: templates de configuração:
  - `vision14-es8326.modprobe.conf` (para `/etc/modprobe.d/`)
  - `51-vision14-es8326.conf.template` (regra WirePlumber)
  - `51-vision14-speakers.conf.template` (hook `ExecStartPre` no `wireplumber.service`)
  - `vision14-interno.conf.template` (profile-set ACP com alto-falantes e fone)
  - `vision14-speaker.conf.template` e `vision14-headphones.conf.template` (rotas ACP com detecção via `[Jack Headphone]`)
  - `vision14-jack-reopen.service.template` (serviço systemd do usuário para `vision14_jack_reopen.py`)
  - `@HOME@` deve ser substituído pelo diretório HOME real.
- `tests/`: testes unitários Python e C com mixer/comandos simulados, sem mudanças no áudio real.
- `ISSUE-DRAFT.md`: relato técnico em inglês para revisão e envio ao ALSA/kernel.
- `SOURCE-VERIFICATION.json`: hashes SHA-256 das fontes locais ativas.

Não há instalador automático. Não copie templates diretamente para `/etc` ou `~/.config`: a integração requer revisão dos caminhos, compatibilidade do hardware e backup antes de alterar arquivos. Os scripts podem mudar mixer e reiniciar serviços quando executados com ações de ativação; os testes apenas simulam essas operações.

O helper de desfazer depende de manifestos de backup da instalação original. Eles não são incluídos aqui; não execute desfazer sem preparar um backup compatível. A cópia em `src/` muda a localização `ROOT` dos relatórios, portanto precisa de revisão antes de instalação em outra máquina.

## Testes isolados

```sh
make
make check
ASAN_OPTIONS=detect_leaks=0 make sanitize
```

Os testes verificam lógica do mixer (alto-falantes com `Headphone Jack = 0` e fone com `Headphone Jack = 1`), paridade Python/C, portas ACP, rollback e o daemon `vision14_jack_reopen.py` com mocks. A confirmação física cobre alto-falantes internos e alternância automática com fone de ouvido P2 no computador original usando a configuração Python + modprobe + serviço de usuário.

## Versão C e correspondência com Python

`src/audio_interno.c`, `src/audio_mixer.c` e `src/audio_alsa.c` portam as ações **inicializar, aplicar e desfazer** do script principal. Usam `libasound`, `json-c` e `libcrypto`, sem iniciar um interpretador Python. Os templates de configuração continuam compartilhados pelas duas versões.

A lógica de inicialização lê `Headphone Jack`: se estiver plugado (`1`), planeja `Headphone Switch = 1` e `Speaker Switch = 0`; se estiver desconectado (`0`), planeja `Speaker Switch = 1` e `Headphone Switch = 0`. Em seguida ajusta `DAC Playback Volume` (obrigatório) e os demais volumes digitais opcionais (`HPL`, `HPR`, `SPKL`, `SPKR`) para até `0 dB` pelo TLV do driver, com backup antes de escrever, verificação de leitura e rollback em falha. A ativação mantém os comandos `systemctl`/`pactl`, perfil, escolha de porta conforme o sensor, volume de 40%, retomada de streams e tom curto de teste.

Por segurança, o C exige uma ação explícita: sem argumentos, mostra ajuda. Relatórios ficam por padrão em `${XDG_STATE_HOME:-$HOME/.local/state}/positivo-es8326`, com permissões privadas. Para usar os mesmos backups existentes da versão Python, informe `--state-dir` apontando para a pasta que contém `backup-audio-interno.txt` e os relatórios. Não distribua esse diretório de diagnósticos com o código.

### Compilar e verificar

Precisa de compilador C, `make`, `pkg-config` e arquivos de desenvolvimento de ALSA, `json-c` e OpenSSL/`libcrypto`.

```sh
make
make check
./build/audio_interno --help
# Apenas lê hardware/mixer e mostra o plano; não altera áudio:
./build/audio_interno inicializar --dry-run
```

`aplicar`, `inicializar` sem `--dry-run` e `desfazer` alteram estado: somente execute após revisar compatibilidade e backups. Não substitua um setup funcional automaticamente.

- A versão C **não foi aplicada nem validada fisicamente** no codec; a validação física confirmada usa a instalação Python + `quirk=0x40` + `vision14_jack_reopen.py`.
- LeakSanitizer não está disponível sob `ptrace` neste ambiente (`ASAN_OPTIONS=detect_leaks=0`).

Referência da API usada: https://www.alsa-project.org/alsa-doc/alsa-lib/group___control.html

## Contribuir upstream

Destino inicial sugerido: https://github.com/alsa-project/alsa-ucm-conf/issues e kernel `sound/soc/intel/boards/sof_es8336.c` / `sound/soc/codecs/es8326.c`.

Revise `ISSUE-DRAFT.md`, complemente evidências do mixer/UCM e identifique quais testes físicos foram realizados. Se houver necessidade de alteração do kernel, siga https://www.kernel.org/doc/html/latest/process/submitting-patches.html.

Nada deste pacote foi publicado automaticamente. O repositório privado de dotfiles permanece separado.
