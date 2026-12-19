# Shadow Gateway 0.4.2

## Atualização de segurança

Esta correção da linha de terminal remove o `orjson` do ambiente Python
gerenciado pelo Shadow (PYSEC-2026-4403 a PYSEC-2026-4406). Em seu lugar,
usa `meteorjson` 3.13.0 e LiteLLM / LiteLLM Proxy 1.114.1, com hashes fixados.

Quando a 0.4.2 estiver disponível no npm, rode `shadow-gateway update` ou
`npx shadow-gateway@0.4.2 update` e reinicie o Gateway se ele estiver rodando.
O instalador preserva as credenciais e configurações locais e remove a
dependência antiga do ambiente gerenciado. O suporte a áudio continua opcional.
