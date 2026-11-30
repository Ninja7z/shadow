# Publicação da Shadow

As versões da Shadow usam Trusted Publishing (OIDC do GitHub Actions) e publicação em etapas do npm. O workflow nunca publica diretamente nem altera dist-tags.

## Checklist de release

1. Atualize `version` em `package.json` e `package-lock.json` juntos.
2. Execute `npm test`, a suíte Python completa, os validadores de configuração e de avisos de terceiros, os audits npm/Python, as 14 rotas de texto/tool em 12 tipos de adapter LiteLLM, as bridges OpenAI/Anthropic e o E2E dos cinco clientes em Linux, Windows e macOS.
3. Gere o tarball versionado com `npm pack`, inspecione a lista de arquivos, instale-o em um prefixo npm temporário e limpo e valide todos os shims do CLI, a versão, `--help` e `doctor --json` somente leitura. No Linux, execute também `node scripts/verify-packaged-web-shadow.mjs <pacote-instalado>/bin/shadow.js` para testar a interface empacotada, o bind real em loopback, Host/Origin, CSP, filtros de segredo e rotas somente GET/HEAD. Não instale o pacote em teste a partir do registry.
4. Faça commit do release e envie `main`. O workflow reutilizável `.github/workflows/release-gates.yml` precisa passar no candidato antes da tag.
5. Crie e envie a tag correspondente: `v<versão-do-pacote>` (por exemplo, `v1.0.0`).
6. O GitHub Actions executa `.github/workflows/publish.yml`, que chama novamente o mesmo workflow de release, confere se a tag corresponde ao `package.json` e só então executa `npm stage publish` via OIDC.
7. Revise o pacote staged no npm, inspecione seu conteúdo e aprove com 2FA. O workflow não possui permissão de publicação direta nem de alteração de dist-tags.
8. Depois da aprovação, confira a versão pública e a tag `latest`.

## Aviso de atualização para versões antigas

As versões até **0.1.6** (incluindo pré-lançamentos anteriores a **0.1.7**) foram publicadas antes do verificador de atualização do CLI. Depois de autenticar como responsável pelo pacote no npm, aplique um aviso de depreciação no registro.

Execute **npm login** e depois **npm run deprecate:legacy**.

O script primeiro verifica npm whoami e a versão da tag latest; depois aplica npm deprecate para o intervalo shadow-gateway@<0.1.7. O npm mostra o aviso quando alguém instala uma dessas versões antigas e na página de cada versão marcada. Isso não altera binários já instalados: quem já usa um CLI antigo ainda precisa executar um comando npm para instalar a versão mais recente. O comando não remove versões, não substitui tarballs, não publica pacote novo e não altera dist-tags.

Para conferir exatamente o que será aplicado, sem autenticação ou gravação no registro, execute **npm run deprecate:legacy -- --plan**.

Quando o npm exigir 2FA, o helper reconhece o desafio WebAuthn oficial, abre a página de autorização do npm no navegador e consulta o endpoint oficial do registry até receber o token temporário. Aprove com a passkey/chave de segurança cadastrada (por exemplo, a confirmação do Google Password Manager no celular). O token fica somente na memória do processo e é passado apenas à nova tentativa do npm; valores npm_config_otp antigos herdados são removidos. Não copie a passkey nem use uma senha como OTP.

## Configuração do Trusted Publisher

- Publisher: GitHub Actions
- Organização/usuário: `Ninja7z`
- Repositório: `shadow`
- Nome do workflow: `publish.yml`
- Ambiente: vazio
- Ações permitidas: somente `npm stage publish`
- Acesso à publicação: exigir 2FA e impedir tokens de bypass

A primeira publicação staged bem-sucedida desse workflow valida o Trusted Publisher. Mantenha os campos da conexão alinhados à identidade do workflow; o npm não permite alterá-los depois da criação.

## Segurança

- Não adicione token npm de escrita aos GitHub Secrets deste workflow. O mecanismo de autenticação é OIDC.
- Não adicione `npm publish`, `npm dist-tag` ou `NODE_AUTH_TOKEN` ao workflow.
- Staging cria apenas uma versão candidata para revisão. Uma pessoa mantenedora precisa aprová-la no npm com 2FA antes da publicação pública.
- Nunca envie uma tag de release antes de revisar versão, lockfile, testes e conteúdo do pacote.
