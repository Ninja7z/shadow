# Instalação pelo terminal (npm)

O instalador oficial do Shadow é distribuído como pacote npm. Ele prepara o gateway e conduz a configuração inteira pelo terminal. A interface web local é um projeto futuro e não faz parte desta instalação.

## Requisitos

- Node.js 20.12+ e npm (necessários para executar npx).
- Internet durante a instalação de uv, Python e dependências do gateway.
- Linux, macOS ou Windows em x64/ARM64.

Python e uv não precisam estar previamente instalados. As dependências do runtime são fixadas em um lockfile multiplataforma com hashes dos pacotes, para que instalações novas e atualizações usem o mesmo conjunto de dependências. O instalador provisiona uv e um runtime Python 3.12 gerenciado pelo próprio usuário, sem reutilizar um ambiente virtual ativado de outro projeto. Ollama é opcional; o instalador detecta o serviço pela API HTTP local e pede confirmação antes de baixar um modelo grande.

## Primeira instalação

```bash
npx shadow-gateway
```

O assistente:

1. Detecta sistema operacional, arquitetura e instalação existente.
2. Instala uv no diretório do Shadow, se necessário.
3. Provisiona Python 3.12 com uv, se necessário.
4. Cria o ambiente virtual privado e instala LiteLLM e dependências.
5. Gera a chave mestra local e cria a configuração inicial.
6. Pergunta se você usará Ollama, provedores remotos ou ambos.
7. Permite configurar provedores do catálogo e endpoints próprios.
8. Valida a configuração e mostra como iniciar o gateway.
9. Oferece instalar globalmente o comando permanente `shadow-gateway` via npm.
10. Mostra os links para dar estrela e enviar feedback.

As chaves de provedores são solicitadas em entrada oculta e gravadas somente no `.env` privado.

No Windows, use os lançadores `.cmd` no PowerShell. Isso evita problemas de política de execução com os atalhos `.ps1` criados pelo npm:

```powershell
npx.cmd shadow-gateway

# Depois da configuração, se instalou o comando global:
shadow-gateway.cmd start
shadow-gateway.cmd status
shadow-gateway.cmd doctor

# Sem instalação global:
npx.cmd shadow-gateway start
```

O Node.js cria os atalhos de comando do npm. Quando necessário, o instalador do Shadow baixa seu próprio `uv.exe` e provisiona o Python 3.12 gerenciado. Não é necessário instalar Python separadamente.

## Depois da instalação

Se você aceitou a instalação global:

```bash
shadow-gateway start
shadow-gateway status
shadow-gateway doctor
shadow-gateway web-shadow
shadow-gateway provider add
shadow-gateway provider list
shadow-gateway provider refresh
shadow-gateway clients
shadow-gateway update
```

Se preferir executar sem instalação global:

```bash
npx shadow-gateway start
npx shadow-gateway status
npx shadow-gateway doctor
npx shadow-gateway provider add
```

`start` mantém o gateway em primeiro plano. Use Ctrl+C para encerrá-lo.

## Onde os arquivos ficam

Por padrão, o runtime e os dados da instalação ficam em `~/.shadow` (também no Windows, dentro do diretório do usuário). Você pode mudar esse local definindo `SHADOW_HOME` antes de iniciar o instalador.

A atualização do pacote sincroniza somente os arquivos gerenciados pelo Shadow. O instalador preserva `.env`, `.venv`, `config/shadow.yaml` e `config/providers.local.yaml`, incluindo suas chaves e escolhas pessoais.

## Ollama e modelos locais

Ollama é uma opção, não um requisito do gateway. Se não estiver instalado, o assistente oferece o instalador oficial adequado à plataforma. Se estiver ativo, consulta o catálogo local e permite escolher um modelo de chat já instalado para `shadow-local` e `shadow-auto`; modelos de embeddings/reranking não são oferecidos para chat. As rotas de chat usam o adaptador `ollama_chat/` do LiteLLM e desativam o raciocínio por padrão (`think: false`), garantindo resposta final e tool-calling. O timeout específico é de 240 segundos para permitir a primeira carga fria do Qwen sem cancelar a requisição.

### Backend CUDA na GPU no Linux

Se a autodetecção de GPU do Ollama expirar, mas o driver NVIDIA e o runner CUDA incluído estiverem presentes, force a biblioteca CUDA exata instalada (por exemplo, `cuda_v13`). O Ollama documenta `OLLAMA_LLM_LIBRARY` como a opção para ignorar a autodetecção do backend. Confirme que o diretório da biblioteca existe em `/usr/local/lib/ollama/` antes de selecioná-la.

Em um serviço Ollama gerenciado pelo sistema, adicione `OLLAMA_LLM_LIBRARY=cuda_v13` ao ambiente do serviço systemd, recarregue o systemd e reinicie o Ollama. Em um serviço gerenciado pelo usuário, defina a mesma variável na unidade do usuário. Restrinja o dispositivo com `CUDA_VISIBLE_DEVICES=0` somente quando a GPU NVIDIA desejada for o dispositivo 0.

O cache KV Q8 exige Flash Attention no runner llama.cpp testado. Mantenha `OLLAMA_FLASH_ATTENTION=1` ao usar `OLLAMA_KV_CACHE_TYPE=q8_0`. A rota de chat local do Shadow usa timeout de 240 segundos para a inicialização fria do modelo. Confirme que `ollama ps` informa uso da GPU e execute um teste de tool-calling antes de considerar a aceleração ativa.

**Use somente uma instância do Ollama por vez.** O serviço padrão do Ollama normalmente escuta em `127.0.0.1:11434`; mantenha as rotas `shadow-local`, `shadow-auto` e `router-local` apontadas para o mesmo endpoint ativo. Não inicie uma segunda instância em outra porta (por exemplo, `11435`) para tentar obter CUDA enquanto a primeira continua carregando o mesmo modelo: as duas podem disputar VRAM e RAM, fazendo o modelo cair parcialmente para CPU ou falhar ao carregar. Se precisar de uma instância personalizada, primeiro pare/desabilite a instância anterior, configure o serviço único e atualize todas as rotas para o endpoint escolhido. Não altere a unidade systemd do sistema sem necessidade administrativa; prefira configurar o serviço que já está ativo. Após reiniciar, valide `curl http://127.0.0.1:11434/api/version`, `ollama ps` e uma chamada real pelo endpoint local do Shadow. O status HTTP do gateway, sozinho, não comprova inferência nem aceleração CUDA.

 Rotas de embeddings devem continuar usando `ollama/`. Se não houver modelo de chat, o assistente pode oferecer o download de `llama3.2:3b`, sempre com confirmação explícita. A detecção usa a API HTTP local e as capacidades declaradas pelo modelo (com fallback pelo nome em servidores antigos), portanto modelos somente de embeddings nunca aparecem como modelos de chat. O painel e o doctor contam apenas modelos compatíveis com chat. Um serviço Ollama ativo também é detectado pela API mesmo quando o binário CLI não está no PATH do usuário atual.

## Áudio e codecs opcionais

O LiteLLM 1.111.0 carrega `soundfile` de forma tardia, somente quando o processamento de áudio/transcrição precisa dele. Por isso, o setup padrão da Shadow não instala esses pacotes e mantém o runtime principal sem os binários LGPL de codecs. Para habilitar áudio, instale o conjunto separado e fixado por hashes no Python gerenciado:

```bash
# Linux / macOS
~/.shadow/bin/uv pip install --python ~/.shadow/.venv/bin/python --require-hashes --only-binary=:all: -r ~/.shadow/requirements-audio.lock

# Windows PowerShell
& "$HOME\.shadow\bin\uv.exe" pip install --python "$HOME\.shadow\.venv\Scripts\python.exe" --require-hashes --only-binary=:all: -r "$HOME\.shadow\requirements-audio.lock"
```

O conjunto opcional acrescenta `numpy` e `soundfile` (além de dependências compartilhadas já fixadas no núcleo). A restrição a wheels é intencional: ela impede que os hooks de compilação do código-fonte do NumPy sejam executados durante a instalação de áudio suportada. Se não houver wheel compatível com sua plataforma, pare em vez de compilar o pacote a partir do código-fonte. Se você configurou outro `SHADOW_HOME`, substitua `~/.shadow` nos comandos pelo caminho escolhido. O wheel Linux do `soundfile` inclui componentes LGPL/BSD; consulte `THIRD_PARTY_NOTICES.md` e cumpra as condições das licenças antes de redistribuir um runtime com áudio. Se o ambiente gerenciado for reconstruído, aplique novamente esse lock opcional caso ainda precise do suporte de áudio.

## Diagnóstico

```bash
shadow-gateway doctor
shadow-gateway doctor --json
shadow-gateway status
```

- `doctor` faz um diagnóstico somente de leitura: manifesto do runtime, Python isolado, executável LiteLLM, chave mestra privada, aliases YAML e permissões POSIX dos arquivos secretos. Não instala nem altera arquivos durante o diagnóstico.
- `doctor --json` emite o schema versão 1, com IDs estáveis de verificações, estados `ok`/`warning`/`error`, disponibilidade do Gateway e status opcional do Ollama. O código de saída é `0` para `ok` ou `warning` e `1` para `error`. O relatório nunca inclui chaves de API, valores do `.env`, credenciais de URLs, query strings ou caminhos locais da instalação.
- `setup` é o caminho de reparo. Sincroniza arquivos gerenciados e dependências, preservando `.env`, `config/shadow.yaml` e `config/providers.local.yaml`. Uma configuração de gateway existente não é regenerada automaticamente; execute `refresh` quando quiser reconstruí-la explicitamente a partir do `.env` e dos metadados dos provedores locais.
- `status` consulta o health endpoint e o catálogo de modelos. Se o LiteLLM sem banco bloquear a descoberta autenticada, o comando usa os aliases da configuração local e explica como cadastrá-los manualmente.
- `web-shadow` inicia um painel opcional somente leitura em `http://127.0.0.1:4173`. Ele sempre se vincula ao loopback, rejeita cabeçalhos Host/Origin inesperados e exibe apenas a saúde do Gateway, disponibilidade/quantidade de modelos do Ollama e nomes dos aliases configurados. Nunca retorna credenciais nem a configuração bruta. Encerre com Ctrl+C.
- `provider add` cadastra uma API própria OpenAI-compatible ou Anthropic Messages.
- `provider refresh` regenera a configuração do gateway.
- O Doctor avisa quando um alias de chat local (por exemplo, `shadow-local`, `shadow-auto` ou `router-local`) ainda usa o adaptador legado `ollama/` do LiteLLM. Chat local e chamadas de ferramentas devem usar `ollama_chat/`; mantenha `ollama/` para embeddings e reranking. O Doctor é somente leitura e nunca reescreve a configuração do usuário.

## Segurança

- A chave mestra é gerada localmente e não é exibida no terminal.
- As credenciais upstream ficam no `.env` privado, com permissões restritas.
- O gateway escuta em `127.0.0.1` por padrão.
- Não compartilhe a chave mestra administrativa com clientes ou máquinas não confiáveis.
- Provedores remotos continuam sujeitos às cotas, termos, preços e políticas das suas próprias contas.

O terminal continua sendo a interface principal e funciona sem o painel web. `web-shadow` é opcional, somente leitura e restrito a `127.0.0.1`; não é o Shadow HUB e não adiciona Skills, ferramentas ou catálogo MCP ao Gateway.


### Reinstalação limpa e recuperação de instalação interrompida

Se a instalação for interrompida ou o ambiente Python gerenciado falhar na verificação de integridade, a próxima execução da CLI reconstruirá automaticamente o `.venv` usando o `requirements.lock` com hashes. Um marcador de estado registra a instalação em andamento; se o processo for interrompido novamente, a próxima execução tentará a reconstrução limpa.

O download do bootstrap do uv é feito em streaming com limite rígido de 4 MiB e conferido contra um SHA-256 fixado para a versão do instalador oficial Unix ou Windows. Um Content-Length acima do limite é rejeitado antes da leitura; respostas em chunks são interrompidas assim que ultrapassam o limite. O arquivo temporário é sincronizado e promovido atomicamente somente após o download completo. No POSIX, as permissões privadas só são aplicadas a arquivos e diretórios regulares confirmados dentro da raiz gerenciada; symlinks nunca são seguidos pelo chmod, e o Doctor aponta caminhos não regulares/externos como problema de permissões.

A execução de instaladores externos tem limites de tempo. Se um comando exceder o prazo ou for cancelado, a Shadow encerra toda a árvore de processos (incluindo instaladores filhos) antes de liberar o bloqueio da instalação. O script de inicialização do uv é baixado primeiro para um arquivo temporário `.part` e só é promovido após o download completo e a validação do tamanho. Pastas temporárias `shadow-uv-*` abandonadas há mais de 24 horas são removidas de forma conservadora; pastas recentes, links simbólicos e dados temporários de outros programas são preservados.

Durante uma atualização, a Shadow também preserva a geração anterior do ambiente antes de substituir os arquivos gerenciados. O `.venv` anterior é movido para uma geração de rollback no mesmo sistema de arquivos, em vez de ser duplicado, reduzindo o uso de disco. Se a preparação ou a validação falhar, a Shadow restaura o ambiente anterior; se o processo for encerrado inesperadamente, a próxima execução detecta a transação, restaura a geração anterior e tenta a atualização novamente. Um bloqueio de instalação impede que operações simultâneas de instalação/atualização modifiquem o mesmo ambiente. O rollback cobre os arquivos de runtime gerenciados pela Shadow e seu binário privado do `uv`; `.env`, configurações locais dos provedores, configurações do usuário e dados pessoais ficam fora dessa área de rollback. A instalação, limpeza, inicialização do uv, backup, restauração e bloqueio recusam raízes, diretórios pais e arquivos gerenciados que sejam links simbólicos, em vez de segui-los. Os arquivos de runtime, o manifesto e os estados da transação são promovidos a partir de arquivos temporários exclusivos no mesmo diretório, evitando deixar um destino parcialmente gravado após uma interrupção.

A leitura de credenciais e YAML locais é restrita a arquivos regulares dentro da instalação e recusa raízes, diretórios pais e destinos que sejam links simbólicos. Atualizações de credenciais e YAML usam arquivos temporários exclusivos no mesmo diretório, com permissão privada e substituição atômica. Os executáveis Python e LiteLLM gerenciados são verificados antes da execução; o CLI, o catálogo, o Status e o Doctor recusam ler configurações privadas por links simbólicos.

Para solicitar uma reconstrução manual, execute `shadow-gateway reinstall` (ou `npx shadow-gateway reinstall`). O comando pede confirmação e remove somente o `.venv` e o cache do instalador gerenciados pela Shadow. Preserva `.env`, credenciais de provedores, `config/`, dados do usuário, instalações e modelos do Ollama e caches compartilhados de pacotes.
