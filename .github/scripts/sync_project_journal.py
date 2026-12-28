#!/usr/bin/env python3
"""Cloud-only GitHub -> Dropbox project journal sync. No repository clones or source blobs."""
from __future__ import annotations
import base64
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

OWNER = "p8495p-star"
REPOSITORIES = [
    ("Android-TV-APK", "TV Assistant + TV Assistant Launcher"),
    ("PhotoAlbum", "PhotoAlbum + MailCloud Mobile + MailCloud TV"),
    ("PhotoAlbumTV", "PhotoAlbumTV (separate WebView wrapper)"),
    ("crypto-radar", "Crypto Radar"),
    ("pro100tehnika-tv", "TV Launcher + companion remote"),
    ("carcheanzer-launcher", "CarCleanzer Launcher"),
    ("android-tv-control-bridge", "Android TV Control Bridge"),
]
DROPBOX_FOLDER = "/GitHub Project Journal"
GITHUB_API = "https://api.github.com"
DROPBOX_API = "https://api.dropboxapi.com/2"
DROPBOX_CONTENT = "https://content.dropboxapi.com/2"


class SyncError(RuntimeError):
    pass


def iso(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(
            dt.timezone.utc
        ).strftime("%Y-%m-%d %H:%M UTC")
    except (TypeError, ValueError):
        return value


def md_cell(value: Any) -> str:
    text = str(value if value is not None else "—")
    return " ".join(text.replace("|", r"\|").replace("\r", " ").replace("\n", " ").split())


def short_sha(value: str | None) -> str:
    return value[:12] if value else "—"


def http_json(url: str, *, method: str = "GET",
              headers: dict[str, str] | None = None, body: bytes | None = None) -> Any:
    request = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read()
            return json.loads(payload.decode("utf-8")) if payload else {}
    except urllib.error.HTTPError as error:
        # Never log request headers or credential-bearing values.
        detail = error.read(2048).decode("utf-8", errors="replace")
        raise SyncError(f"HTTP {error.code} for {urllib.parse.urlsplit(url).path}: {detail}") from None
    except (urllib.error.URLError, TimeoutError) as error:
        raise SyncError(f"Network error for {urllib.parse.urlsplit(url).path}: {error}") from None


def github_get(path: str, token: str, params: dict[str, Any] | None = None) -> Any:
    query = urllib.parse.urlencode(params or {})
    url = f"{GITHUB_API}{path}" + (f"?{query}" if query else "")
    return http_json(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "p8495p-star-cloud-project-journal",
    })


def github_list(path: str, token: str, *, per_page: int = 100, max_pages: int = 20) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for page in range(1, max_pages + 1):
        batch = github_get(path, token, {"per_page": per_page, "page": page})
        if not isinstance(batch, list):
            raise SyncError(f"Unexpected GitHub list response at {path}")
        items.extend(item for item in batch if isinstance(item, dict))
        if len(batch) < per_page:
            break
    return items


def branch_date(branch: dict[str, Any]) -> str:
    details = ((branch.get("commit") or {}).get("commit") or {})
    committer = details.get("committer") or {}
    return iso(committer.get("date"))


def branch_message(branch: dict[str, Any]) -> str:
    details = ((branch.get("commit") or {}).get("commit") or {})
    message = details.get("message") or "—"
    return md_cell(message.splitlines()[0])


def render_repository(label: str, repo: dict[str, Any],
                      branches: list[dict[str, Any]], tags: list[dict[str, Any]],
                      releases: list[dict[str, Any]], commits: list[dict[str, Any]],
                      timestamp: str) -> str:
    name = repo["name"]
    full_name = repo["full_name"]
    default_branch = repo.get("default_branch") or "main"
    default_head = next((b for b in branches if b.get("name") == default_branch), None)
    default_sha = ((default_head or {}).get("commit") or {}).get("sha", "—")
    lines = [
        f"# {label}", "",
        f"- Repository: https://github.com/{full_name}",
        f"- Visibility: {'private' if repo.get('private') else 'public'}",
        f"- Default branch: {default_branch}",
        f"- Default branch HEAD: {default_sha}",
        f"- Last push reported by GitHub: {iso(repo.get('pushed_at'))}",
        f"- Snapshot generated: {timestamp}", "",
        "Metadata journal only. Source files, APKs, repository secrets, .env files, logs, and local device/trading data are not copied.",
        "", "## Branches", "",
        "| Branch | HEAD SHA | Commit date | HEAD message |",
        "|---|---|---|---|",
    ]
    for branch in sorted(branches, key=branch_date, reverse=True):
        head = branch.get("commit") or {}
        sha = head.get("sha", "")
        branch_name = md_cell(branch.get("name"))
        lines.append(
            f"| {branch_name} | [{short_sha(sha)}](https://github.com/{full_name}/commit/{sha}) | "
            f"{branch_date(branch)} | {branch_message(branch)} |"
        )
    if not branches:
        lines.append("| — | — | — | No branches returned |")
    lines.extend(["", "## Tags", "", "| Tag | Commit |", "|---|---|"])
    for tag in tags:
        target = (tag.get("commit") or {}).get("sha")
        tag_name = tag.get("name", "—")
        safe_tag = urllib.parse.quote(tag_name, safe="")
        lines.append(
            f"| [{md_cell(tag_name)}](https://github.com/{full_name}/releases/tag/{safe_tag}) "
            f"| [{short_sha(target)}](https://github.com/{full_name}/commit/{target or ''}) |"
        )
    if not tags:
        lines.append("| — | No tags returned |")
    lines.extend(["", "## Published releases", "", "| Release | Tag | Published | Assets |", "|---|---|---|---|"])
    for release in releases[:30]:
        asset_names = ", ".join(md_cell(a.get("name")) for a in (release.get("assets") or [])) or "—"
        title = release.get("name") or release.get("tag_name") or "Release"
        tag_name = release.get("tag_name") or "—"
        url = release.get("html_url") or f"https://github.com/{full_name}/releases"
        lines.append(
            f"| [{md_cell(title)}]({url}) | {md_cell(tag_name)} | "
            f"{iso(release.get('published_at'))} | {asset_names} |"
        )
    if not releases:
        lines.append("| — | — | No published releases returned | — |")
    lines.extend(["", f"## Recent commits on {default_branch}", "",
                  "| Commit | Date | Author | Message |", "|---|---|---|---|"])
    for commit in commits:
        sha = commit.get("sha", "")
        details = commit.get("commit") or {}
        author = details.get("author") or {}
        message = md_cell((details.get("message") or "—").splitlines()[0])
        lines.append(
            f"| [{short_sha(sha)}](https://github.com/{full_name}/commit/{sha}) | "
            f"{iso(author.get('date'))} | {md_cell(author.get('name'))} | {message} |"
        )
    if not commits:
        lines.append("| — | — | — | No recent commits returned |")
    lines.extend(["", "---",
                  "Generated by GitHub Actions. Device behavior, APK installation, and runtime tests are not inferred from Git metadata.", ""])
    return "\n".join(lines)


def render_index(rows: list[dict[str, Any]], timestamp: str) -> str:
    lines = [
        "# GitHub Project Journal", "",
        f"Last cloud synchronization: **{timestamp}**", "",
        "Updated by GitHub Actions. The user's computer does not need to be online.", "",
        "| Project | Repository | Visibility | Default branch | HEAD | Branches | Tags | Releases | Result |",
        "|---|---|---|---|---|---:|---:|---:|---|",
    ]
    for row in rows:
        lines.append(
            f"| {md_cell(row.get('label'))} | [{row.get('repo_name')}]({row.get('repo_url')}) | "
            f"{md_cell(row.get('visibility'))} | {md_cell(row.get('default_branch'))} | "
            f"{short_sha(row.get('head'))} | {row.get('branches', 0)} | "
            f"{row.get('tags', 0)} | {row.get('releases', 0)} | {md_cell(row.get('result'))} |"
        )
    lines.extend([
        "", "## Coverage", "",
        "- All branches and Git tags are enumerated, with pagination.",
        "- Up to 30 recent commits from each default branch are listed.",
        "- Up to 30 recent published releases are listed per repository.",
        "- GitHub source content, APKs, Actions secrets, .env files, local logs, and device/trading data are not copied.",
        "- This automatic snapshot does not replace ChatGPT's decision log or device testing.", "",
    ])
    return "\n".join(lines)


def refresh_dropbox_token(app_key: str, app_secret: str, refresh_token: str) -> str:
    credentials = base64.b64encode(f"{app_key}:{app_secret}".encode()).decode("ascii")
    form = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }).encode("ascii")
    result = http_json(
        "https://api.dropboxapi.com/oauth2/token", method="POST",
        headers={"Authorization": f"Basic {credentials}",
                 "Content-Type": "application/x-www-form-urlencoded"},
        body=form,
    )
    token = result.get("access_token")
    if not token:
        raise SyncError("Dropbox did not return an access token")
    return token


def dropbox_json(token: str, endpoint: str, payload: dict[str, Any]) -> Any:
    return http_json(
        f"{DROPBOX_API}/{endpoint}", method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        body=json.dumps(payload).encode("utf-8"),
    )


def ensure_dropbox_folder(token: str, folder: str) -> None:
    try:
        metadata = dropbox_json(token, "files/get_metadata", {"path": folder})
        if (metadata.get(".tag") or metadata.get("tag")) != "folder":
            raise SyncError(f"Dropbox destination exists but is not a folder: {folder}")
        return
    except SyncError as error:
        if "path/not_found" not in str(error) and "not_found" not in str(error):
            raise
    try:
        dropbox_json(token, "files/create_folder_v2", {"path": folder, "autorename": False})
    except SyncError as error:
        if "conflict" not in str(error):
            raise
        metadata = dropbox_json(token, "files/get_metadata", {"path": folder})
        if (metadata.get(".tag") or metadata.get("tag")) != "folder":
            raise SyncError(f"Dropbox destination is not a folder: {folder}") from None


def upload_markdown(token: str, path: str, text: str) -> None:
    argument = {"path": path, "mode": "overwrite", "autorename": False, "mute": True}
    http_json(
        f"{DROPBOX_CONTENT}/files/upload", method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream",
            "Dropbox-API-Arg": json.dumps(argument, separators=(",", ":")),
        },
        body=text.encode("utf-8"),
    )


def collect_repository(name: str, label: str, token: str, timestamp: str) -> tuple[str, dict[str, Any]]:
    root = f"/repos/{OWNER}/{name}"
    repo = github_get(root, token)
    branches = github_list(f"{root}/branches", token)
    tags = github_list(f"{root}/tags", token)
    releases = github_list(f"{root}/releases", token, per_page=50, max_pages=2)
    commits = github_list(f"{root}/commits", token, per_page=30, max_pages=1)
    document = render_repository(label, repo, branches, tags, releases, commits, timestamp)
    default_branch = repo.get("default_branch") or "main"
    head = next(((b.get("commit") or {}).get("sha") for b in branches
                 if b.get("name") == default_branch), None)
    summary = {
        "label": label, "repo_name": name,
        "repo_url": repo.get("html_url", f"https://github.com/{OWNER}/{name}"),
        "visibility": "private" if repo.get("private") else "public",
        "default_branch": default_branch, "head": head,
        "branches": len(branches), "tags": len(tags),
        "releases": len([r for r in releases if not r.get("draft")]),
        "result": "OK",
    }
    return document, summary


def main() -> int:
    github_token = os.environ.get("PROJECT_SYNC_GITHUB_TOKEN", "").strip()
    app_key = os.environ.get("DROPBOX_APP_KEY", "").strip()
    app_secret = os.environ.get("DROPBOX_APP_SECRET", "").strip()
    refresh_token = os.environ.get("DROPBOX_REFRESH_TOKEN", "").strip()
    missing = [name for name, value in (
        ("PROJECT_SYNC_GITHUB_TOKEN", github_token),
        ("DROPBOX_APP_KEY", app_key),
        ("DROPBOX_APP_SECRET", app_secret),
        ("DROPBOX_REFRESH_TOKEN", refresh_token),
    ) if not value]
    if missing:
        print("Missing GitHub Actions secrets: " + ", ".join(missing), file=sys.stderr)
        return 2

    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    documents: dict[str, str] = {}
    rows: list[dict[str, Any]] = []
    failures = 0

    for name, label in REPOSITORIES:
        try:
            document, summary = collect_repository(name, label, github_token, timestamp)
            documents[name + ".md"] = document
            rows.append(summary)
            print(f"Collected {name}: branches={summary['branches']} tags={summary['tags']} releases={summary['releases']}")
        except SyncError as error:
            failures += 1
            rows.append({
                "label": label, "repo_name": name,
                "repo_url": f"https://github.com/{OWNER}/{name}",
                "visibility": "unknown", "default_branch": "—", "head": None,
                "branches": 0, "tags": 0, "releases": 0,
                "result": f"ERROR: {error}",
            })
            print(f"ERROR {name}: {error}", file=sys.stderr)

    documents["README.md"] = render_index(rows, timestamp)
    dropbox_token = refresh_dropbox_token(app_key, app_secret, refresh_token)
    ensure_dropbox_folder(dropbox_token, DROPBOX_FOLDER)
    for filename, content in documents.items():
        upload_markdown(dropbox_token, f"{DROPBOX_FOLDER}/{filename}", content)
        print(f"Uploaded {filename}")

    print(f"Uploaded {len(documents)} Markdown files to Dropbox App Folder path {DROPBOX_FOLDER}")
    if failures:
        print(f"Synchronization completed with {failures} repository error(s)", file=sys.stderr)
        return 1
    print("Synchronization completed successfully for all repositories")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
