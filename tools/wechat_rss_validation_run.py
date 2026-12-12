"""Run the bounded RSS validation against this workspace's fixed private state.

Only named preview/apply/replay/probe operations are exposed. Existing path,
runtime, stop, lease, request-budget and publication guards remain authoritative.
No caller-supplied filesystem path is accepted.
"""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("import-preview", "import-apply", "import-replay",
        "original-preview", "original-live", "topics-preview", "topics-apply",
        "topics-replay", "topics-list", "review-serve", "incremental-preview",
        "incremental-apply", "incremental-replay", "review-check", "body-preview",
        "body-live", "body-replay", "body-list", "review-export", "review-sync-preview",
        "review-sync-live", "review-sync-repeat-check"))
    parser.add_argument("--vciq-commit")
    parser.add_argument("--budget-name")
    parser.add_argument("--category", choices=("recent-topic", "history", "promotion", "insufficient", "all"))
    parser.add_argument("--offset", type=int)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--port", type=int)
    parser.add_argument("--rss-batch")
    parser.add_argument("--run-id")
    args = parser.parse_args(argv)
    if args.rss_batch is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,63}", args.rss_batch):
        parser.error("rss-batch must be a short alphanumeric/hyphen observation ID")
    state = ROOT.parent / "social-shadow-v1"
    if args.action in {"review-sync-live", "review-sync-repeat-check"}:
        if any(value is not None for value in (args.vciq_commit, args.budget_name, args.category,
                args.offset, args.limit, args.port, args.rss_batch, args.run_id)):
            parser.error(args.action + " uses the fixed private endpoint and accepts no overrides")
        from tools.social.rss_review_sync_sender import run as live_sync
        return live_sync(state, repeat_check=args.action == "review-sync-repeat-check")
    if args.action == "review-sync-preview":
        if any(value is not None for value in (args.vciq_commit, args.budget_name, args.category,
                args.offset, args.limit, args.port, args.rss_batch, args.run_id)):
            parser.error("review-sync-preview uses the fixed private workspace and accepts no overrides")
        from tools.social.rss_review_sync_preview import run as preview_sync
        return preview_sync(state)
    if args.action == "review-export":
        if any(value is not None for value in (args.vciq_commit, args.budget_name, args.category,
                args.offset, args.limit, args.port, args.rss_batch, args.run_id)):
            parser.error("review-export uses the existing private workspace and accepts no overrides")
        from tools.social.rss_review_snapshot import main as export_review
        return export_review(["--state-dir", str(state), "--runtime-config", str(state / "runtime.json")])
    if args.action.startswith("body-"):
        if any(v is not None for v in (args.vciq_commit, args.budget_name, args.rss_batch,
                                       args.run_id, args.port, args.category)):
            parser.error("RSS body review uses its fixed private plan and no original-probe grant")
        if args.action == "body-list":
            import json
            from tools.social.contracts import ContractError
            from tools.social.guard import GuardError
            from tools.social.review_cli import settings
            from tools.social.rss_body_auxiliary import BodyAuxiliaryStore
            try:
                root, roots = settings(state, state / "runtime.json")
                with BodyAuxiliaryStore(root, repo_roots=roots, readonly=True) as bodies:
                    value = bodies.view(offset=args.offset if args.offset is not None else 0,
                                        limit=args.limit if args.limit is not None else 50)
            except (ContractError, GuardError) as exc:
                print(json.dumps({"ok": False, "error": exc.code, "mode": "shadow",
                                  "publish": False, "writesPerformed": False}), file=sys.stderr)
                return 2
            print(json.dumps(value, ensure_ascii=False, sort_keys=True))
            return 0
        if args.offset is not None or args.limit is not None:
            parser.error("body pagination belongs to body-list")
        from tools.social.rss_body_auxiliary import main as run_body
        options = ["--state-dir", str(state), "--runtime-config", "runtime.json",
                   "--plan", "rss-body-plans/phase5-six-articles.json"]
        if args.action == "body-live": options += ["--live", "--apply"]
        if args.action == "body-replay": options.append("--replay")
        return run_body(options)
    if args.action.startswith("topics-") or args.action in {"review-serve", "review-check"}:
        if args.vciq_commit or args.budget_name:
            parser.error("read-only review and offline topic sync do not use import commits or network grants")
        if args.action in {"review-serve", "review-check"}:
            if (args.category is not None or args.offset is not None or args.limit is not None
                    or args.rss_batch is not None or args.run_id is not None):
                parser.error("category and pagination belong to topics-list")
            if args.action == "review-check":
                if args.port is not None: parser.error("review-check chooses an ephemeral loopback port")
                from tools.social.rss_review_acceptance import main as check_review
                return check_review(["--state-dir", str(state), "--runtime-config", str(state / "runtime.json")])
            from tools.social.review_web import main as serve
            return serve(["--state-dir", str(state), "--runtime-config", str(state / "runtime.json"),
                          "--port", str(args.port if args.port is not None else 8767)])
        if args.port is not None:
            parser.error("port belongs to review-serve")
        if args.action == "topics-list":
            if args.rss_batch is not None or args.run_id is not None:
                parser.error("topics-list reads the combined catalog")
            import json
            from tools.social.contracts import ContractError
            from tools.social.guard import GuardError
            from tools.social.review_cli import settings
            from tools.social.rss_topic_review import TopicReviewStore
            try:
                root, roots = settings(state, state / "runtime.json")
                with TopicReviewStore(root, repo_roots=roots, readonly=True) as topics:
                    value = topics.view(category=args.category or "recent-topic",
                        offset=args.offset if args.offset is not None else 0,
                        limit=args.limit if args.limit is not None else 25)
            except (ContractError, GuardError) as exc:
                print(json.dumps({"ok": False, "error": exc.code, "mode": "shadow",
                    "publish": False, "writesPerformed": False}), file=sys.stderr)
                return 2
            print(json.dumps(value, ensure_ascii=False, sort_keys=True))
            return 0
        if args.category is not None or args.offset is not None or args.limit is not None:
            parser.error("category and pagination belong to topics-list")
        from tools.social.rss_topic_review import main as sync_topics
        if (args.rss_batch is None) != (args.run_id is None):
            parser.error("an incremental topic sync requires both rss-batch and the imported run-id")
        routing = ("rss-observations/" + args.rss_batch + "/topic-routing.json"
                   if args.rss_batch else "acceptance/wechat-rss-20261205/topic-routing.json")
        options = ["--state-dir", str(state), "--runtime-config", str(state / "runtime.json"),
                   "--routing", routing]
        if args.run_id is not None: options += ["--run-id", args.run_id]
        if args.action == "topics-apply": options.append("--apply")
        if args.action == "topics-replay": options.append("--replay")
        return sync_topics(options)
    if args.category is not None or args.offset is not None or args.limit is not None or args.port is not None:
        parser.error("review options cannot be used for import or original probes")
    if args.run_id is not None:
        parser.error("run-id belongs to incremental topic sync")
    if args.action.startswith(("import-", "incremental-")):
        if not args.vciq_commit:
            parser.error("use one fixed full commit for import preview/apply/replay")
        if args.budget_name:
            parser.error("offline import does not use a network budget")
        incremental = args.action.startswith("incremental-")
        if incremental and args.rss_batch is None:
            parser.error("incremental import requires an existing frozen rss-batch")
        if not incremental and args.rss_batch is not None:
            parser.error("rss-batch belongs to incremental import or topic sync")
        evidence = ("rss-observations/" + args.rss_batch + "/input.json" if incremental
                    else "acceptance/wechat-rss-20261205/rss-input-evidence.json")
        from tools.social.wechat_rss_import import main as run_import
        return run_import([args.action.split("-", 1)[1], "--state-dir", str(state),
            "--runtime-config", str(state / "runtime.json"),
            "--evidence", evidence,
            "--vciq-commit", args.vciq_commit])
    if args.rss_batch is not None:
        parser.error("rss-batch cannot be used for original probes")
    if args.vciq_commit:
        parser.error("original probe uses its immutable input identity")
    from tools.social.wechat_rss_original_probe import main as run_probe
    options = ["--state-dir", str(state), "--runtime-config", str(state / "runtime.json"),
        "--samples", str(state / "acceptance/wechat-rss-20261205/original-samples.json")]
    if args.budget_name:
        if (Path(args.budget_name).name != args.budget_name
                or not args.budget_name.endswith(".json")
                or "/" in args.budget_name or "\\" in args.budget_name):
            parser.error("budget-name must be a JSON basename inside the existing private state")
        options += ["--grant", str(state / args.budget_name)]
    if args.action == "original-live":
        if not args.budget_name:
            parser.error("original-live requires a current bounded request grant")
        options.append("--live")
    return run_probe(options)


if __name__ == "__main__":
    raise SystemExit(main())
