# SD = SeedableForum

A portable, reseedable forum system. The core idea: **the package is the
forum** — a single `.sfpkg` file contains every user, invitation, chat,
source, comment and permission. Any server is just a temporary place to
run it. If the host disappears, the package reseeds a working forum
somewhere else.

This implements everything from the spec: the `.sfpkg` format, a creation
wizard (config app), invitation emails with sample docs attached,
first-login-by-invitation with login-changing afterward, a reading/chat/
source/comment engine with permissions, autobackup, and reseed-on-failure.

## Install

No external dependencies — pure Python 3.10+ standard library.

```bash
cd seedableforum
python3 -m sfpkg --help
```

## 1. Create a forum with the Creator Wizard (the "config/creation app")

Everything the spec asks for — title, host URL/platform/login, invite list,
forum size (closed vs. open to new invitations, by admin or by members),
public/private visibility, autobackup config, reseed triggers, and every
feature toggle — lives in one JSON config. See
`examples/wizard_config.example.json`.

```bash
python3 -m sfpkg wizard examples/wizard_config.example.json --output my_forum.sfpkg
```

This prints each invitation's `invitation_id` and one-time `raw_token`
(never stored on disk — only its hash is kept in the package).

Or drive it from Python directly:

```python
from sfpkg import ForumCreatorWizard

config = ForumCreatorWizard.example_config()  # or your own dict
wizard = ForumCreatorWizard(config)
result = wizard.create("my_forum.sfpkg")

for inv in result.invitations:
    print(inv["name"], inv["invitation_id"], inv["raw_token"])
```

## 2. Send the invitations (email, with sample docs attached)

```python
from sfpkg import InvitationSender

sender = InvitationSender()  # add SMTPConfig(...) for real sending
sample_docs = [{"filename": "welcome.md", "content": b"# Welcome\n..."}]

sender.send_invitations(
    "Ethics Reading Circle",
    result.invitations,
    login_url_template="https://forum.example.org/accept?inv={invitation_id}",
    sample_docs=sample_docs,
    dry_run=True,              # writes .eml/.txt drafts instead of sending
    output_dir="invitation_drafts",
)
```

Set `dry_run=False` and pass an `SMTPConfig` to actually send mail.
WhatsApp invites are drafted as `.txt`; wire `WhatsAppConfig` to a real
provider (Twilio, Meta Cloud API, etc.) to send them for real.

## 3. Members: accept invite, read, comment, change login

The **initial login is the invitation data itself** (email/WhatsApp +
token). After that, members can change their login method.

```python
from sfpkg import ForumEngine

engine = ForumEngine("my_forum.sfpkg")

# first login = accepting the invite
session = engine.login_with_invitation(invitation_id, raw_token)

# change login after first access
engine.change_login(session, new_whatsapp="+55519...")

# read
engine.list_chats()
engine.list_sources()
engine.read_chat(chat_id)

# contribute (permission-checked against the member's role)
src_id = engine.add_source(session, "Reading Intro", "md", file_bytes=b"...", filename="intro.md")
chat_id = engine.start_chat(session, "Opening Discussion")
engine.post_message(session, chat_id, "Read the intro first.",
                     references=[{"source_id": src_id, "location": "page 1"}])
engine.comment(session, "source", src_id, "Great starting point!")
```

Every write goes through the mutator, which recomputes checksums and
bumps the manifest — the package is always self-consistent.

## 4. Backups

```bash
python3 -m sfpkg backup my_forum.sfpkg --backup-root backups
python3 -m sfpkg list-backups my_forum.sfpkg --backup-root backups
```

Or scheduled, driven by `backup/backup_policy.json` inside the package
(`backup_frequency`, `retain_last`, `destinations`):

```python
from sfpkg import BackupManager
BackupManager("my_forum.sfpkg").run_scheduler_once()   # call from cron/systemd timer
```

Cloud destinations (S3, Drive, Backblaze, private Git) are pluggable via
`destination_handlers={"s3": my_upload_fn}` — wire in real SDK calls
without touching the scheduling/retention logic.

## 5. Reseed on failure

Failure triggers (forum unreachable, DB corruption, manual request) live
in `reseed/reseed.json` inside the package.

```bash
python3 -m sfpkg reseed-check my_forum.sfpkg
python3 -m sfpkg reseed-run my_forum.sfpkg --reason "forum_unreachable"
```

```python
from sfpkg import ReseedManager
rm = ReseedManager("my_forum.sfpkg", backup_root="backups")

# call on your check_interval_seconds; auto-triggers reseed after
# unreachable_after_failed_checks consecutive failures
result, triggered = rm.poll_and_maybe_reseed()
```

Reseeding finds the newest valid package or backup, repairs it
defensively, and materializes a fresh instance folder — then reports
which members need to be notified of the new location.

## 6. Finalize & lock a release

Turn a working draft into a stable, optionally immutable release package.
Finalization never modifies the source draft — it always writes a new
output package.

```bash
python3 -m sfpkg finalize draft.sfpkg --output release.sfpkg --release-label "v0.1"
python3 -m sfpkg finalize draft.sfpkg --output release_locked.sfpkg --lock --release-label "v0.1 locked"
```

A locked package is read-only: any `SFPkgMutator` operation against it
(`add-user`, `add-chat`, `add-message`, `add-source`, `add-comment`,
`invite`, `accept-invite`, `change_login`, ...) raises immediately.
Fork it into a new editable draft (via `export` + `import-folder`, or
simply re-finalize a copy without `--lock`) to keep working.

## 8. Deploying a real, logged-in-able forum (Flask on Render)

`app.py` is a Flask app wrapping `ForumEngine` with real HTTP sessions and
password login — this is what you point a domain at.

### Local test run
```bash
python bootstrap_forum.py          # creates my_forum.sfpkg if missing
python app.py                      # http://127.0.0.1:5000
```
The admin created by `bootstrap_forum.py` has no password yet — set one:
```bash
python -c "from sfpkg.mutator import SFPkgMutator; from werkzeug.security import generate_password_hash; SFPkgMutator('my_forum.sfpkg').set_password('ADMIN_USER_ID', generate_password_hash('a-real-password'))"
```

### Deploy to Render
1. Push this folder to a GitHub repo (or a new one — it doesn't need to
   live inside `unframer.org`; that repo is GitHub Pages / static-only
   and can't run this).
2. In Render: **New → Blueprint**, point it at the repo.

   `render.yaml` currently targets the **free plan with no persistent
   disk** (no credit card required). This is a throwaway test setup:
   `my_forum.sfpkg` lives in the container's ephemeral filesystem, so
   **every deploy, restart, or free-tier spin-down wipes it** — you'll
   need to re-run `bootstrap_forum.py` and re-invite everyone each time.
   Fine for confirming the deploy mechanics and DNS work before paying
   for anything.

   To upgrade to a real persistent forum later: edit `render.yaml`,
   change `plan: free` to `plan: starter`, add back a `disk:` block
   (see the commented-out example at the bottom of the file) mounted at
   `/var/data`, and point `FORUM_PACKAGE_PATH`/`BACKUP_ROOT` there. Push
   the change and re-sync the Blueprint in Render — this does require a
   card on file (Starter plan + disk are paid features), roughly
   $7-8/month.
3. **No Shell step needed on the free plan** (free tier has no Shell
   access at all). `app.py` auto-creates the forum on startup using the
   `FORUM_TITLE` / `FORUM_ADMIN_EMAIL` / `FORUM_ADMIN_PASSWORD` env vars
   already set in `render.yaml`. After the first deploy finishes:
   - Go to Render → your service → **Environment** tab
   - Find `FORUM_ADMIN_PASSWORD` (Render generated a random value for it)
     and reveal/copy it
   - Log in at your service's URL with `admin@example.com` and that
     password
   - Change the password once logged in (Account page) if you want
     something memorable — remember it won't survive a restart on the
     free plan anyway, so this mostly matters once you're on a paid plan.

   (If you *are* on the Starter plan with Shell access, you can still run
   `python bootstrap_forum.py` manually instead — same underlying logic.)
4. In Render → Settings → Custom Domains, add `forum.unframer.org`.
   Render gives you a CNAME target; add that as a CNAME record for
   `forum` in your DNS (wherever `unframer.org`'s DNS is managed — GitHub
   Pages only hosts the static site, DNS is separate). `unframer.org`
   itself keeps pointing at GitHub Pages; only the `forum` subdomain
   points at Render.
5. Invite people (CLI, on your machine or via Render Shell against

   `/var/data/my_forum.sfpkg`) and email the invitations with
   `InvitationSender`. Point people at `https://forum.unframer.org/login`,
   where they use the "Accept your invitation" form with the
   `invitation_id` + token you send them.

### Backups on Render
Run `python -m sfpkg backup /var/data/my_forum.sfpkg --backup-root /var/data/backups`
on a schedule via a Render **Cron Job** service pointed at the same disk,
so backups survive even if the web service restarts.

## 9. Every other tool

```bash
python3 -m sfpkg validate my_forum.sfpkg
python3 -m sfpkg inspect my_forum.sfpkg
python3 -m sfpkg diff old.sfpkg new.sfpkg --details
python3 -m sfpkg repair broken.sfpkg --output fixed.sfpkg --force
python3 -m sfpkg export my_forum.sfpkg --output folder/ --overwrite
python3 -m sfpkg import-folder folder/ --output rebuilt.sfpkg
python3 -m sfpkg features            # list every toggleable feature + default
```

## Feature toggles

`sfpkg/features.py` is the single source of truth for every en/disable
switch mentioned in the spec (registration mode, login methods, 2FA,
comments/uploads/moderation/reactions/polls, source library, backups,
visibility/indexing, RSS/API/webhooks/notifications, federation,
legal/consent, AI). Run `python3 -m sfpkg features` to see the full,
grouped list with defaults, or import `MASTER_FEATURE_LIST` /
`build_features()` / `describe_features()` directly.

## Package layout (`.sfpkg` = a zip)

```
manifest.json              forum.json               deploy.json
users.json                 invitations.json         permissions.json
sources/index.json         sources/files/...        chats/index.json
chats/<chat_id>.json       comments/index.json       reseed/reseed.json
reseed/deployment_targets.json   backup/backup_policy.json
ai/ai_policy.json          integrity/checksums.json  integrity/signature.json
```

Every object has a permanent ID (`user_...`, `source_...`, `chat_...`,
`msg_...`, `comment_...`, `inv_...`); references inside the package use
IDs, never URLs or filesystem paths, so the package stays valid after
being moved to any new host.

## Project structure

```
sfpkg/
  writer.py       create a fresh package
  reader.py       read-only inspection
  validator.py    structural + referential integrity checks
  mutator.py      users, invitations, chats, messages, sources, comments
  wizard.py       ForumCreatorWizard - the config/creation app
  inviter.py      InvitationSender - email/WhatsApp invites with attachments
  engine.py       ForumEngine - member session, permission-checked actions
  backup.py       BackupManager - scheduled/manual backups, retention
  reseed.py       ReseedManager - reachability polling + reseed execution
  diff.py         compare two packages
  repair.py       safe repair of damaged packages
  finalizer.py    finalize a draft into a stable, optionally locked release
  exporter.py/importer.py   .sfpkg <-> folder round-trip
  cli.py          `python -m sfpkg ...` command line interface
```

## Tested flows

All of the following were exercised end-to-end while building this:
create → validate → inspect; wizard → invitations generated; invitation
email drafted with sample doc attached; member accepts invite (first
login = invitation data) → changes login → uploads a source → starts a
chat → posts a message citing the source → comments on the source;
role-based permission enforcement (a `reader` is blocked from posting);
diff between two package versions; repair of a package with deleted
required files; export/import round-trip (byte-identical); manual
backup + retention; and forced reseed from the latest valid backup after
an unreachable-URL check.
