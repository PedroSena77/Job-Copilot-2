# Como ativar o login com Google e GitHub

O app funciona sem isso (login por e-mail e senha). Os botões "Continuar com Google" e
"Continuar com GitHub" só aparecem depois que as chaves abaixo estão no `.env`.

Os endereços abaixo são do ambiente local. Quando o app for publicado, cadastre também os
endereços de produção (trocando `http://localhost:8000` pela URL pública da API e
`http://localhost:3000` pela do site) e ajuste `API_PUBLIC_URL` e `APP_URL` no `.env`.

## GitHub (mais simples, ~3 minutos)

1. Entre no GitHub e abra **Settings › Developer settings › OAuth Apps › New OAuth App**.
2. Preencha:
   - **Application name:** Job Copilot (local)
   - **Homepage URL:** `http://localhost:3000`
   - **Authorization callback URL:** `http://localhost:8000/api/v1/auth/oauth/github/callback`
3. Clique em **Register application**.
4. Copie o **Client ID**. Clique em **Generate a new client secret** e copie o segredo
   (ele só aparece uma vez).
5. No `.env`:
   ```
   GITHUB_CLIENT_ID=<client id>
   GITHUB_CLIENT_SECRET=<client secret>
   ```

## Google (~7 minutos)

1. Abra o Google Cloud Console (console.cloud.google.com) e crie um projeto
   (ex.: "Job Copilot").
2. Vá em **APIs e serviços › Tela de consentimento OAuth** (em contas novas aparece como
   **Google Auth Platform**) e configure:
   - Nome do app, e-mail de suporte e e-mail de contato.
   - Público: **Externo**. Enquanto o app estiver em "Teste", adicione seu e-mail em
     **Usuários de teste** (só eles conseguem entrar).
   - Escopos: os básicos (`openid`, `email`, `profile`) bastam. Eles não exigem verificação do Google.
3. Vá em **Credenciais › Criar credenciais › ID do cliente OAuth** (ou **Clientes › Criar cliente**):
   - Tipo: **Aplicativo da Web**
   - **URIs de redirecionamento autorizados:**
     `http://localhost:8000/api/v1/auth/oauth/google/callback`
4. Copie o **ID do cliente** e a **Chave secreta do cliente**.
5. No `.env`:
   ```
   GOOGLE_CLIENT_ID=<id do cliente>
   GOOGLE_CLIENT_SECRET=<chave secreta>
   ```

## Depois

Rode `make down` e `make dev` para a API ler as chaves novas. Os botões aparecem nas telas
de login e cadastro.

## Segurança

- Nunca commite o `.env`. Em produção, use o gerenciador de segredos da hospedagem.
- O app guarda só a identidade da conta (provedor + id). Os tokens de acesso do Google e
  do GitHub são usados uma vez para ler nome e e-mail e descartados.
- Contas só são vinculadas por e-mail quando o provedor confirma que o e-mail é verificado.
  Se já existia uma conta local com o mesmo e-mail e ela nunca foi confirmada, a senha dela
  é anulada e as sessões encerradas no vínculo (protege contra quem cadastra o e-mail de
  outra pessoa antes dela).
