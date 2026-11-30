# Shadow Gateway 0.3.0

## Compatibilidade de provedores

- Adiciona Inflection Pi 3.0 (`shadow-inflection-pi`) e Pi 3.1 Preview (`shadow-inflection-pi-31`) ao catálogo.
- Reutiliza o adapter OpenAI-compatible existente no LiteLLM em `https://api.inflection.ai/v1`; não adiciona dependência específica nem cria um novo protocolo.
- Os dois aliases compartilham a variável privada `INFLECTION_API_KEY`, exigem workspace Inflection com créditos, permanecem em seleção manual e ficam fora do `shadow-auto` para evitar cobranças inesperadas.
- O tool calling do Pi 3.1 continua em beta. Os testes validam roteamento e serialização com mocks locais; não comprovam acesso real à conta, cota, preço, disponibilidade do serviço ou qualidade do modelo.

## Compatibilidade de clientes e protocolos

- Adiciona cobertura contratual determinística e multiplataforma para OpenCode 2.3.2, Claude Code 2.1.330, Cline 3.0.76, Continue CLI 1.5.47 e Aider 0.86.2.
- Os cinco clientes usam diretórios temporários isolados e uma API mock vinculada somente a `127.0.0.1`; os testes verificam alias do modelo, autenticação fictícia, roteamento OpenAI Chat Completions / Anthropic Messages e streaming.
- A matriz de cinco clientes passou em Ubuntu 24.04, Windows Server 2022 e macOS, com sete requisições autenticadas de loopback por sistema. Isso comprova contratos de protocolo/cliente, não paridade de provedores ao vivo nem qualidade de modelo.
- A evidência de tool loops reais com Qwen local continua limitada às combinações cliente/modelo Linux registradas separadamente; esta versão não afirma que todas as combinações de provedor/modelo/cliente foram executadas ao vivo em todos os sistemas.

## Confiabilidade e segurança incluídas nesta linha de código

- A instalação das dependências Python principais e opcionais de áudio usa locks com hashes verificados e somente wheels, evitando executar hooks de build a partir do código-fonte nas instalações suportadas.
- Payloads YAML que tentam construir objetos Python são rejeitados por testes de regressão, e a configuração padrão gerada continua sem banco de dados e sem Model Access Groups.
- Leituras de configurações e credenciais privadas, operações do runtime gerenciado e a interface opcional e somente leitura `web-shadow` mantêm proteções contra symlinks, permissões excessivas, exposição fora de loopback, Host/Origin hostis e vazamento de segredos.

## Termos dos provedores e limites de dados

O uso da API Inflection exige workspace próprio com créditos. Não encaminhe dados pessoais, sensíveis ou regulados à API Pi e não exponha a chave ou o endpoint Inflection como serviço multiusuário compartilhado. Preços, disponibilidade, tratamento de dados, licenças de modelos e termos dos provedores são independentes da licença MIT da Shadow; confira os termos vigentes de cada serviço. O tool calling do Pi 3.1 continua sendo uma capacidade em preview.

## Limites da validação

As verificações de release usam mocks locais determinísticos para os contratos de rota dos provedores e protocolo dos clientes. Nenhuma credencial real da Inflection ou chamada paga foi usada na integração. Um mock aprovado não valida autenticação upstream real, comportamento do modelo, elegibilidade da conta, cota, preço ou qualidade.
