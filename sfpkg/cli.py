"""SD = SeedableForum command-line interface."""

import argparse
import json
import sys

from .backup import BackupManager
from .diff import SFPkgDiff
from .features import describe_features
from .importer import SFPkgImporter
from .exporter import SFPkgExporter
from .finalizer import SFPkgFinalizer
from .mutator import SFPkgMutator
from .reader import SFPkgReader
from .repair import SFPkgRepair
from .reseed import ReseedManager
from .validator import SFPkgValidator
from .wizard import ForumCreatorWizard
from .writer import SFPkgWriter


def command_create(args):
    writer = SFPkgWriter(title=args.title, admin_email=args.admin_email,
                          target_url=args.target_url, platform=args.platform)
    path = writer.write(args.output)
    print(f"Created: {path}")
    print(f"forum_id: {writer.forum_id}")
    print(f"admin_user_id: {writer.admin_user_id}")


def command_wizard(args):
    wizard = ForumCreatorWizard.from_json_file(args.config)
    result = wizard.create(args.output)
    print(f"Created: {result.package_path}")
    print(f"forum_id: {result.forum_id}")
    print(f"admin_user_id: {result.admin_user_id}")
    if result.invitations:
        print("\nInvitations (raw tokens shown ONCE - store/send now):")
        for inv in result.invitations:
            contact = inv["email"] or inv["whatsapp"]
            print(f"- {inv['name']} <{contact}> id={inv['invitation_id']} token={inv['raw_token']}")


def command_validate(args):
    is_valid, errors, warnings = SFPkgValidator(args.package).validate()
    print(f"Package: {'valid' if is_valid else 'INVALID'}")
    for e in errors:
        print(f"ERROR: {e}")
    for w in warnings:
        print(f"WARNING: {w}")
    sys.exit(0 if is_valid else 1)


def command_inspect(args):
    summary = SFPkgReader(args.package).summary()
    for k, v in summary.items():
        print(f"{k}: {v}")


def command_add_user(args):
    m = SFPkgMutator(args.package)
    uid = m.add_user(args.name, email=args.email, whatsapp=args.whatsapp, role=args.role)
    print(f"user_id: {uid}")


def command_invite(args):
    m = SFPkgMutator(args.package)
    admin = next(u for u in SFPkgReader(args.package).users() if u["role"] in ("owner", "admin"))
    inv_id, token = m.add_invitation(args.name, invited_by=admin["user_id"], role_on_acceptance=args.role,
                                       recipient_email=args.email, recipient_whatsapp=args.whatsapp)
    print(f"invitation_id: {inv_id}")
    print(f"raw_token (send this now, it is not stored): {token}")


def command_accept_invite(args):
    m = SFPkgMutator(args.package)
    uid = m.accept_invitation(args.invitation_id, args.token)
    print(f"user_id: {uid}")


def command_add_chat(args):
    m = SFPkgMutator(args.package)
    chat_id = m.add_chat(args.title, args.user_id)
    print(f"chat_id: {chat_id}")


def command_add_message(args):
    m = SFPkgMutator(args.package)
    msg_id = m.add_message(args.chat_id, args.user_id, args.body)
    print(f"message_id: {msg_id}")


def command_add_source(args):
    m = SFPkgMutator(args.package)
    file_bytes = None
    filename = None
    if args.file:
        with open(args.file, "rb") as fh:
            file_bytes = fh.read()
        filename = args.file.split("/")[-1]
    src_id = m.add_source(args.title, args.type, args.user_id, file_bytes=file_bytes,
                           filename=filename, url=args.url)
    print(f"source_id: {src_id}")


def command_add_comment(args):
    m = SFPkgMutator(args.package)
    cid = m.add_comment(args.target_type, args.target_id, args.user_id, args.body)
    print(f"comment_id: {cid}")


def command_diff(args):
    differ = SFPkgDiff(args.old_package, args.new_package)
    try:
        result = differ.compare(details=args.details)
        print("Package diff")
        print(f"Old: {result['old_package']}")
        print(f"New: {result['new_package']}\n")
        s = result["summary"]
        for k, v in s.items():
            print(f"- {k.replace('_', ' ')}: {v}")
        f = result["files"]
        print(f"\nFiles: +{len(f['added'])} -{len(f['removed'])} changed={len(f['changed'])} unchanged={len(f['unchanged'])}")
        for path in f["added"]:
            print(f"  added:   {path}")
        for path in f["removed"]:
            print(f"  removed: {path}")
        for path in f["changed"]:
            print(f"  changed: {path}")
        if args.details and result["details"]:
            print("\nDetails:")
            print(json.dumps(result["details"], indent=2, ensure_ascii=False))
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)


def command_repair(args):
    repairer = SFPkgRepair(args.package)
    result = repairer.repair(args.output, force=args.force)
    print(f"Output: {result['output']}")
    print(f"Valid: {result['valid']}")
    for r in result["repairs"]:
        print(f"- repaired: {r}")
    for w in result["warnings"]:
        print(f"- warning: {w}")
    for u in result["unrepairable"]:
        print(f"- unrepairable: {u}")


def command_finalize(args):
    finalizer = SFPkgFinalizer(args.package)
    try:
        result = finalizer.finalize(args.output, lock=args.lock, release_label=args.release_label)
        print("Package finalized")
        print(f"Output: {result['output']}")
        print(f"Locked: {result['locked']}")
        if result.get("release_label"):
            print(f"Release label: {result['release_label']}")
        for w in result["warnings"]:
            print(f"WARNING: {w}")
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)


def command_export(args):
    path = SFPkgExporter(args.package).export(args.output, overwrite=args.overwrite)
    print(f"Exported to: {path}")


def command_import_folder(args):
    path, warnings = SFPkgImporter(args.folder).import_folder(args.output)
    print(f"Imported: {path}")
    for w in warnings:
        print(f"WARNING: {w}")


def command_backup(args):
    bm = BackupManager(args.package, backup_root=args.backup_root)
    path = bm.create_backup(manual=True)
    print(f"Backup created: {path}")


def command_list_backups(args):
    bm = BackupManager(args.package, backup_root=args.backup_root)
    for b in bm.list_backups():
        print(b)


def command_reseed_check(args):
    rm = ReseedManager(args.package, backup_root=args.backup_root)
    result = rm.check_reachable()
    print(f"URL: {result.url}")
    print(f"Reachable: {result.reachable}")
    print(f"Detail: {result.detail}")


def command_reseed_run(args):
    rm = ReseedManager(args.package, backup_root=args.backup_root)
    report = rm.trigger_reseed(reason=args.reason)
    print(json.dumps(report, indent=2, ensure_ascii=False))


def command_features(_args):
    print(describe_features())


def build_parser():
    parser = argparse.ArgumentParser(prog="sfpkg", description="SD = SeedableForum toolkit")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("create", help="Create a new minimal forum package")
    p.add_argument("--title", required=True)
    p.add_argument("--admin-email", required=True)
    p.add_argument("--target-url", default=None)
    p.add_argument("--platform", default="sd_native")
    p.add_argument("--output", required=True)
    p.set_defaults(func=command_create)

    p = sub.add_parser("wizard", help="Create a forum from a full JSON wizard config")
    p.add_argument("config", help="Path to wizard config JSON")
    p.add_argument("--output", required=True)
    p.set_defaults(func=command_wizard)

    p = sub.add_parser("validate", help="Validate a package")
    p.add_argument("package")
    p.set_defaults(func=command_validate)

    p = sub.add_parser("inspect", help="Show package summary")
    p.add_argument("package")
    p.set_defaults(func=command_inspect)

    p = sub.add_parser("add-user", help="Add a user directly (no invitation)")
    p.add_argument("package")
    p.add_argument("--name", required=True)
    p.add_argument("--email", default=None)
    p.add_argument("--whatsapp", default=None)
    p.add_argument("--role", default="member")
    p.set_defaults(func=command_add_user)

    p = sub.add_parser("invite", help="Create an invitation")
    p.add_argument("package")
    p.add_argument("--name", required=True)
    p.add_argument("--email", default=None)
    p.add_argument("--whatsapp", default=None)
    p.add_argument("--role", default="member")
    p.set_defaults(func=command_invite)

    p = sub.add_parser("accept-invite", help="Accept an invitation (creates the user)")
    p.add_argument("package")
    p.add_argument("invitation_id")
    p.add_argument("token")
    p.set_defaults(func=command_accept_invite)

    p = sub.add_parser("add-chat", help="Create a chat")
    p.add_argument("package")
    p.add_argument("--title", required=True)
    p.add_argument("--user-id", required=True)
    p.set_defaults(func=command_add_chat)

    p = sub.add_parser("add-message", help="Post a message to a chat")
    p.add_argument("package")
    p.add_argument("--chat-id", required=True)
    p.add_argument("--user-id", required=True)
    p.add_argument("--body", required=True)
    p.set_defaults(func=command_add_message)

    p = sub.add_parser("add-source", help="Add a source (internal file or external URL)")
    p.add_argument("package")
    p.add_argument("--title", required=True)
    p.add_argument("--type", required=True)
    p.add_argument("--user-id", required=True)
    p.add_argument("--file", default=None)
    p.add_argument("--url", default=None)
    p.set_defaults(func=command_add_source)

    p = sub.add_parser("add-comment", help="Add a comment on a topic/message/source")
    p.add_argument("package")
    p.add_argument("--target-type", required=True)
    p.add_argument("--target-id", required=True)
    p.add_argument("--user-id", required=True)
    p.add_argument("--body", required=True)
    p.set_defaults(func=command_add_comment)

    p = sub.add_parser("diff", help="Compare two packages")
    p.add_argument("old_package")
    p.add_argument("new_package")
    p.add_argument("--details", action="store_true")
    p.set_defaults(func=command_diff)

    p = sub.add_parser("repair", help="Attempt to repair a damaged package")
    p.add_argument("package")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=command_repair)

    p = sub.add_parser("finalize", help="Finalize a draft package into a stable release (optionally locked)")
    p.add_argument("package")
    p.add_argument("--output", required=True)
    p.add_argument("--lock", action="store_true", help="Mark the finalized package as locked/immutable")
    p.add_argument("--release-label", default=None)
    p.set_defaults(func=command_finalize)

    p = sub.add_parser("export", help="Export package to a folder")
    p.add_argument("package")
    p.add_argument("--output", required=True)
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=command_export)

    p = sub.add_parser("import-folder", help="Rebuild a package from a folder")
    p.add_argument("folder")
    p.add_argument("--output", required=True)
    p.set_defaults(func=command_import_folder)

    p = sub.add_parser("backup", help="Create a manual backup")
    p.add_argument("package")
    p.add_argument("--backup-root", default="backups")
    p.set_defaults(func=command_backup)

    p = sub.add_parser("list-backups", help="List backups")
    p.add_argument("package")
    p.add_argument("--backup-root", default="backups")
    p.set_defaults(func=command_list_backups)

    p = sub.add_parser("reseed-check", help="Check whether the deployed forum is reachable")
    p.add_argument("package")
    p.add_argument("--backup-root", default="backups")
    p.set_defaults(func=command_reseed_check)

    p = sub.add_parser("reseed-run", help="Force a reseed from the latest valid backup")
    p.add_argument("package")
    p.add_argument("--backup-root", default="backups")
    p.add_argument("--reason", default="manual_reseed")
    p.set_defaults(func=command_reseed_run)

    p = sub.add_parser("features", help="List every toggleable feature and its default")
    p.set_defaults(func=command_features)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except SystemExit:
        raise
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
