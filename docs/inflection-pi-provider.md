# Inflection Pi no Shadow

O Shadow inclui duas rotas do serviço oficial da Inflection AI. Elas reutilizam o adapter OpenAI-compatible já presente no LiteLLM; não adicionam dependência nem protocolo proprietário.

| Alias no Shadow | Modelo upstream | Uso documentado |
|---|---|---|
| `shadow-inflection-pi` | `inflection_3_pi` | Pi 3.0, modelo principal para conversa geral |
| `shadow-inflection-pi-31` | `Pi-3.1` | Pi 3.1 Preview, com tool calling para fluxos agentic em beta |

**Endpoint:** `https://api.inflection.ai/v1`

**Variável privada:** `INFLECTION_API_KEY`

**Adapter LiteLLM:** `openai/`

**Fallback automático:** desativado para as duas rotas.

## Ativar

1. Crie uma API key em um workspace da Inflection AI. A documentação oficial informa que o workspace precisa de método de pagamento e créditos adicionados.
2. No Shadow, execute `shadow-gateway setup` (ou abra o onboarding) e escolha conectar um provedor do catálogo.
3. Selecione **Inflection Pi 3.0** ou **Inflection Pi 3.1 Preview**. A chave é solicitada em prompt oculto e fica no `.env` privado da instalação.
4. Execute `shadow-gateway provider refresh` e confira os aliases em `shadow-gateway status` ou `GET /v1/models`.

Os dois aliases reutilizam `INFLECTION_API_KEY`. Depois de configurar uma variante, ao ativar a outra, mantenha a chave já preenchida em vez de digitá-la novamente.

## Recursos e limites

- A API oficial oferece `/v1/chat/completions`, com formato de requisição semelhante a Chat Completions e autenticação Bearer.
- Pi 3.0 é a opção de conversa geral. A documentação destaca Pi 3.1 como preview para agentic workflows e tool calling em beta; disponibilidade e comportamento podem mudar.
- Os testes do catálogo do Shadow verificam resolução pelo LiteLLM, rota HTTP, encaminhamento de autenticação, modelo solicitado e serialização de tool calls usando apenas um mock loopback. Eles **não** validam a sua chave, quota, preço, disponibilidade real ou qualidade do modelo.
- Inflection exige workspace com faturamento/créditos. Por isso, os aliases não entram em `shadow-auto` nem em fallback: escolha-os explicitamente para evitar cobranças inesperadas.
- **Dados:** a documentação de uso da API traz um alerta contra o envio de informações pessoais e dados regulados. Os Termos de Serviço também vedam o envio de `Special Data`, categoria que inclui exemplos como dados sujeitos a HIPAA, PCI DSS e Gramm-Leach-Bliley. Para evitar exposição, não encaminhe dados pessoais, sensíveis ou regulados pelo Pi API; confira a redação vigente dos termos antes de usar.
- **Distribuição:** os Termos de Serviço proíbem revender, transferir, sublicenciar ou oferecer acesso à API a terceiros em modelo de service bureau. Use esta rota apenas em sua instalação local, com a chave do seu próprio workspace e para uso próprio. Não hospede um proxy multiusuário nem revenda, transfira ou sublicencie o acesso à API.

## Documentação oficial

- [Introdução e modelos Inflection-3](https://developers.inflection.ai/docs/introduction)
- [API de chat completions e esquema das requisições](https://developers.inflection.ai/api/docs)
- [Autenticação e criação de API keys](https://developers.inflection.ai/docs/authentication)
- [Preços](https://developers.inflection.ai/docs/pricing)
- [Termos de Serviço da API](https://developers.inflection.ai/tos)
