# ZoeOS secrets setup

> **This folder is a setup guide, not a secret vault. Do not paste real API keys,
> passwords, or tokens into any file on GitHub, including the blank template.**
> Use GitHub Actions repository Secrets for the actual values. They are stored
> separately from repository files. A private repository is not a substitute.

## Paste your keys here on GitHub

**[Open ZoeOS Actions Secrets](https://github.com/kalitgirl/ZoeOS/settings/secrets/actions)**

**[Add a new repository secret](https://github.com/kalitgirl/ZoeOS/settings/secrets/actions/new)**

Sign in as an account with permission to manage this repository's secrets.
These links work in a phone browser; no terminal commands are needed.

For the existing benchmark:

1. Open the new-secret link above, or choose **New repository secret** on the Secrets tab.
2. Set **Name** to `OPENAI_API_KEY`.
3. Paste only the actual API key into the **Secret** field, without `OPENAI_API_KEY=`, quotes, or other keys.
4. Select **Add secret**. If the name already exists, update that existing secret instead.

Use **Actions > Secrets > Repository secrets** for this workflow, not Variables,
Codespaces secrets, Dependabot secrets, or an unrelated environment's secrets.
Creating an OpenAI key does not automatically save it in GitHub. An empty field
or a blank template does not configure a key.

## Key names and where they are used

| Name | Purpose | Connection |
| --- | --- | --- |
| `OPENAI_API_KEY` | OpenAI model requests | Already read by `.github/workflows/cognitive-paid-eval.yml` from `${{ secrets.OPENAI_API_KEY }}`. The ZoeOS server also accepts it in its own process environment. |
| `ZOEVOICEGEN_TOKEN` | Optional authentication to a private ZoeVoiceGen HTTP service | Read by `skills/voicegen/runner.py` from the server environment. Saving an Actions secret alone does not configure the server or the benchmark. |

Add other service credentials as separate repository secrets using the exact
variable names their integrations require. Do not put unrelated personal
passwords or every account credential in ZoeOS. Limit each key's permissions to
what its service needs. Saving a new secret alone does not add an integration.

## The file template

[View the blank template](.env.example). It lists key names with empty values.
You may add more **names**, but every value in this tracked file must stay blank.

For a local/server setup only, a private copy can be named `secrets/.env` on that
machine. This folder's `.gitignore` ignores local copies, backups, and subfolders;
only this README, `.gitignore`, and `.env.example` are intended to be tracked.
A filled local file remains plaintext: restrict its access and never upload it.
ZoeOS reads process environment variables and does not automatically load this
file. GitHub Actions Secrets are also not automatically copied to your phone,
Mac, or other application server.

**Git ignore rules are not encryption or an access-control system.** They do not
remove files already committed or stop someone deliberately committing through
GitHub's web editor or using a forced Git add. Never edit the tracked template
to include real values.

## Check setup without exposing a key

The repository Secrets page should show the secret's **name**. Never share its
value, put it in chat, print it to a workflow log, or include it in a screenshot.
The benchmark already has a key-presence check. Saving a key here does not run
the benchmark or grant permission for further paid requests by itself.

This setup-folder change does not create keys, write GitHub Secrets, modify the
benchmark workflow, load a local `.env`, or initiate any model requests.

If a credential is accidentally committed, revoke or rotate it at the provider
first. Deleting the current file alone does not remove it from Git history.

## Official guidance

- [Using secrets in GitHub Actions](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)
- [Ignoring files](https://docs.github.com/en/get-started/git-basics/ignoring-files)
- [OpenAI API key safety](https://help.openai.com/en/articles/5112595-best-practices-for-api-key-safety)
