# Cloud GitHub -> Dropbox project journal setup

The automation runs entirely on GitHub-hosted runners. The user's computer is not involved.
The workflow is in this public repository, but it does not publish private repository data.
It writes Markdown snapshots into a Dropbox App Folder named ChatGPT GitHub Journal Sync.

## Required GitHub Actions secrets (repository: p8495p-star/Android-TV-APK)

Create these four repository secrets under Settings -> Secrets and variables -> Actions:

- PROJECT_SYNC_GITHUB_TOKEN: Fine-grained personal access token limited to these repositories only:
  Android-TV-APK, PhotoAlbum, PhotoAlbumTV, crypto-radar,
  pro100tehnika-tv, carcheanzer-launcher, android-tv-control-bridge.
  Permissions: Metadata read-only (automatic) and Contents read-only. No write permission is needed.
- DROPBOX_APP_KEY: Dropbox app key.
- DROPBOX_APP_SECRET: Dropbox app secret.
- DROPBOX_REFRESH_TOKEN: Dropbox OAuth refresh token (not a short-lived access token).

Never put any of these values in source files, workflow YAML, issues, or chat messages.

## Dropbox app

Create one app in https://www.dropbox.com/developers/apps:
- Scoped access.
- App Folder access (least privilege).
- App name: ChatGPT GitHub Journal Sync.
- OAuth scopes: files.metadata.read and files.content.write only.
- Save the app settings.

Authorize the app using the OAuth 2.0 authorization-code flow with token_access_type=offline, then exchange the returned authorization code for a refresh token. This is a server-side workflow: keep the app secret in GitHub Actions Secrets and use the confidential-client code flow; PKCE is primarily for clients that cannot safely store an app secret. Store the returned refresh token as DROPBOX_REFRESH_TOKEN. Dropbox refresh tokens are required because Actions runs without the user actively signing in.

The App Folder is a separate Dropbox area under Apps/ChatGPT GitHub Journal Sync/. It cannot update the existing /ChatGPT Projects Paper documents; it creates Markdown snapshots in its own app folder instead. This is intentional to avoid granting broad Full Dropbox access.

## Operation

- The workflow can be run manually with workflow_dispatch.
- It also runs every six hours on GitHub's servers.
- When secrets are missing, it safely skips without making API calls.
- Each completed run updates README.md and one Markdown file per repository in the Dropbox App Folder.
- It enumerates branches, Git tags, published releases, and recent commits on each default branch.
- The script does not clone repositories, download source blobs, copy APKs, read Actions secrets, or upload local files.
- If a repository is inaccessible or an API request fails, the workflow uploads an error-marked index and exits non-zero.
- Logs never intentionally print token values.

## Manual test

After creating the secrets and merging the PR, open Actions -> Cloud project journal sync -> Run workflow.
Check the run summary and Apps/ChatGPT GitHub Journal Sync/GitHub Project Journal/ in Dropbox.
