# Publicação da Shadow

As versões da Shadow usam Trusted Publishing (OIDC do GitHub Actions) e publicação em etapas do npm. O workflow nunca publica diretamente nem altera manualmente uma dist-tag já publicada. Ele prepara pré-lançamentos com a dist-tag `beta` e versões estáveis com `latest`; o npm aplica a tag escolhida somente depois da aprovação da versão staged por uma pessoa mantenedora. As dependências Python do runtime são instaladas somente a partir do lock universal com hashes verificados e wheels (`--only-binary=:all:`); releases suportados não devem executar silenciosamente hooks de build de dependências a partir do código-fonte.

## Checklist de release

1. Atualize `version` em `package.json` e `package-lock.json` juntos, adicione no topo de `CHANGELOG.md` uma seção datada para essa versão exata e mantenha as notas de release alinhadas. O gate de release falha se a versão do pacote não tiver uma seção correspondente no changelog; `CHANGELOG.md` também é incluído no tarball npm.
2. Ao alterar dependências Python, atualize `requirements.txt` e `requirements.constraints.txt`, depois regenere o lock universal com hashes usando `uv pip compile requirements.txt --constraint requirements.constraints.txt --universal --python-version 3.12 --generate-hashes --output-file requirements.lock`.
3. Verifique o lock sem alterar o ambiente atual: `uv pip install --python <shadow-python> --dry-run --require-hashes --only-binary=:all: -r requirements.lock`.
4. Execute `python scripts/validate_third_party_notices.py` para confirmar que cada versão fixada das dependências Python core/áudio e npm tem uma linha correspondente em `THIRD_PARTY_NOTICES.md`. Essa verificação cobre o inventário; não interpreta compatibilidade de licenças nem substitui a leitura dos arquivos LICENSE/NOTICE upstream e dos binários distribuídos.
5. Execute `npm test`, a suíte Python completa, os dois validadores de configuração, o smoke test seguro, os testes de política/catálogo de provedores, as 14 rotas de texto/tool em 12 tipos de adapter LiteLLM, as bridges OpenAI/Anthropic, o E2E dos cinco clientes em Linux/Windows/macOS e `npm pack --dry-run`.
6. Gere o tarball versionado com `npm pack`, inspecione a lista de arquivos, instale-o em um prefixo npm temporário e limpo e valide todos os shims do CLI, a versão, `--help` e `doctor` somente leitura. No Linux CI, execute também `node scripts/verify-packaged-web-shadow.mjs <pacote-instalado>/bin/shadow.js` para testar a interface empacotada, o socket real em loopback, proteções Host/Origin, filtro de segredos e rotas somente GET/HEAD. Não instale o pacote em teste a partir do registry.
7. Faça commit do release e envie `main`. O workflow reutilizável `.github/workflows/release-gates.yml` precisa passar no candidato antes da tag: ele repete os audits npm/Python, a cobertura de avisos de terceiros, as suítes Node/Python, os testes fixados de catálogo/provedores/protocolos LiteLLM, a validação de configuração e os diagnósticos do tarball/CLI/web.
8. Crie e envie a tag correspondente: `v<versão-do-pacote>` (por exemplo, `v1.0.0`).
9. O GitHub Actions executa `.github/workflows/publish.yml`, que chama novamente o workflow de release e confere se a tag corresponde ao `package.json`. Pré-lançamentos são staged com `npm stage publish --tag beta`; versões estáveis usam `npm stage publish --tag latest`. O npm exige uma tag explícita para versões de pré-lançamento.
10. Revise o pacote staged no npm, inspecione seu conteúdo e aprove com 2FA. O staging não é público; a dist-tag escolhida só é aplicada após a aprovação.
11. Depois da aprovação, confira a versão e o canal publicados. Uma beta deve aparecer em `beta`, enquanto a tag estável `latest` permanece na última versão estável.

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
- O staging de pré-lançamentos deve usar explicitamente a tag `beta`; versões estáveis usam `latest`. Uma pessoa mantenedora ainda precisa aprovar o pacote staged com 2FA antes que ele chegue ao registry.
- Nunca envie uma tag de release antes de revisar versão, lockfile, testes e conteúdo do pacote.
