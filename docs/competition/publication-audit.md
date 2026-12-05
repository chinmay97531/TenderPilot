# Public repository audit

The Phase 13 scan used the tracked tree, non-ignored untracked paths and
reachable Git history. It printed only path names, category counts and file
sizes. Existing credentials and data stores remained outside the repository
release snapshot.

## Findings

- The review covered 401 initial and 409 final visible worktree paths and 672 reachable Git
  blobs, including 643 detected text blobs. The history had 19 reachable
  commits. No matches appeared for common provider token formats, private-key
  blocks or PostgreSQL dump signatures. DSN and assignment matches occurred
  in setup scripts, examples and tests, and were reviewed as placeholder,
  generated or configuration references. The scan is pattern-based and does
  not establish the absence of every possible secret.
- There were no tracked credential, HAR, PDF, SQL dump, private-key, archive
  or recording files matching the inspected path patterns. The largest
  shipped artifact was a synthetic screenshot of about 322 KiB. The public
  screenshot provenance is documented in the fixture evidence. Review
  screenshots and recordings visually before publishing new ones.
- Root and backend `.env`, frontend `.env.local`, `local-data/` and
  `.verification/` were confirmed ignored. Local ignored stores were
  excluded from archive and history scanning.
- No project-level license was found. The repository contains Geist's SIL
  Open Font License notice. The npm lockfile includes permissive licenses
  and distributions with additional notice considerations, including
  platform-specific Sharp/libvips LGPL packages and the CC-BY caniuse data
  package. Some installed Python metadata lacks a `License-Expression`.
  Review the actual distributable's dependencies and notices before
  distributing images or assigning a repository-wide license.
- The Git remote points at the TenderPilot repository, but the public
  visibility check did not establish anonymous access. Only the owner
  should change publication settings.

## Exclude from shared artifacts

| Material | Release handling |
| --- | --- |
| Actual root, backend and frontend environment files | Keep ignored. Include only blank or synthetic example settings. |
| `local-data/` and downloaded extracts, tender PDFs, databases or captured responses | Exclude. Use the release's generated fictional fixture. |
| `.verification/`, local environment caches, logs, test recordings and browser profiles | Exclude by directory. Share only explicitly reviewed excerpts or measurements. |
| TLS private keys, password files, cookie jars, raw HAR exports and full transcripts | Exclude even when created for a disposable rehearsal. |
| Workspace notes, real accounts and personal or tender documents | Use synthetic content and visually review recordings, screenshots, prompts and terminal excerpts. |
| `node_modules/`, virtual environments and build caches | Exclude from Git. Keep notices required by any separately distributed binaries or images. |

Before publishing, rerun history and staged-tree scanning, inspect the actual
public artifact, and confirm media and package notices. If a real credential
is found later, keep scope separate for revocation and history remediation.
