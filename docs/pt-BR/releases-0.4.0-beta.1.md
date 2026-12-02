# Shadow Gateway 0.4.0 Beta 1

> **Pré-lançamento:** `0.4.0-beta.1` é uma prévia inicial da próxima linha de desenvolvimento, não a versão estável `0.4.0` concluída. Sua base funcional é o conjunto de recursos da `0.3.0`, acompanhado das correções e do endurecimento listados abaixo. O escopo planejado para a 0.4 ainda está incompleto.

## O que mudou desde a 0.3.0

### Segurança e endurecimento do runtime

- Bloqueia configurações não suportadas de Model Access Groups e autenticação personalizada do LiteLLM. O Shadow continua sendo um gateway local para um único usuário; autorização multiusuário baseada em banco de dados não é suportada.
- Remove das configurações aceitas integrações externas não suportadas de callbacks, guardrails, plugins de provedores e alerting.
- Desativa a consulta externa opcional de senhas do LiteLLM ao Have I Been Pwned. Configurações antigas são normalizadas para `false`, e tentativas de reativação são rejeitadas.
- Atualiza a dependência fixada `semver` para `3.1.3` após o alerta de segurança.
- Mantém a instalação suportada das dependências Python por wheels, com hashes verificados.

### Confiabilidade e modelos locais

- Corrige a ordem de readiness e encerramento do Web Shadow, registrando os handlers de shutdown antes de anunciar que o serviço está pronto.
- Corrige as orientações de chat local com Ollama e da configuração NVIDIA/CUDA, incluindo o fluxo de GPU com instância única.
- Estabiliza a execução de CI no Windows e macOS em torno da limpeza de ambientes temporários e da capacidade limitada dos runners.

### Verificação e evidências de segurança

- Amplia e reconcilia o inventário de revisão de dependências Socket e os índices de caminhos de código-fonte. Esses registros diferenciam capacidades de pacotes e localização de código de comportamento comprovado em runtime.
- Mantém achados ainda não resolvidos com status **OPEN**. Esta beta não afirma que o scan está limpo, que todo alerta é uma vulnerabilidade ou que todos os alertas foram corrigidos.
- O candidato mais recente de `main` passou no audit de dependências, nos gates de release, nos workflows de terminal Linux/Windows/macOS, no E2E dos cinco clientes e nos testes E2E de provedores/protocolos.

## Escopo e limitações conhecidas

- Esta é uma build beta baseada na superfície de produto da 0.3.0, não uma 0.4.0 completa.
- A topologia suportada continua sendo um gateway local, de usuário único e vinculado ao loopback. Não exponha a chave administrativa nem a porta do gateway como serviço público compartilhado.
- Os testes de contrato de provedores e clientes usam mocks locais determinísticos. Eles não comprovam autenticação real em provedores, elegibilidade de conta, cotas, preços, qualidade dos modelos ou comportamento de todas as combinações de modelo/cliente.
- A revisão Socket continua em andamento; documentar o contexto de um caminho de código não equivale a encerrar um alerta nem comprova que aquele caminho foi executado.

## Pacote e canal

- Pacote npm: `shadow-gateway@0.4.0-beta.1`
- Tag Git: `v0.4.0-beta.1`
- Este é um pré-lançamento. Ele não deve substituir automaticamente o canal estável `latest` do npm (`0.3.0`).
- A publicação é preparada em etapas pelo GitHub Actions Trusted Publishing. Uma pessoa mantenedora precisa revisar e aprovar o pacote staged no npm com 2FA antes que ele fique disponível no registry.
