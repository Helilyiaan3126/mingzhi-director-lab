#!/usr/bin/env python3
"""Sync locked external skills from the single-source skills repository."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCK_PATH = REPO_ROOT / "skills.lock.json"
SKIP_DIRS = {".git", "__pycache__", ".venv"}
SKIP_FILES = {".magpie-library", ".nowledge-mem-copied", ".DS_Store", "Thumbs.db"}


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def load_lock(lock_path: Path = LOCK_PATH) -> dict[str, Any]:
    if not lock_path.is_file():
        raise FileNotFoundError(f"Lock file not found: {lock_path}")
    return json.loads(lock_path.read_text(encoding="utf-8"))


def is_link_or_junction(path: Path) -> bool:
    if hasattr(path, "is_junction") and path.is_junction():
        return True
    if path.is_symlink():
        return True
    if path.exists():
        try:
            return os.path.realpath(path) != os.path.abspath(path)
        except OSError:
            return False
    return False


def remove_existing_safe(dest: Path) -> None:
    if not dest.exists() and not is_link_or_junction(dest):
        return
    if hasattr(dest, "is_junction") and dest.is_junction():
        os.rmdir(dest)
    elif dest.is_symlink():
        if dest.is_dir():
            os.rmdir(dest)
        else:
            dest.unlink()
    elif dest.is_dir():
        shutil.rmtree(dest)
    else:
        dest.unlink()


def create_junction(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dest), str(src)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"mklink /J failed ({proc.returncode}): {proc.stdout} {proc.stderr}")
    else:
        os.symlink(src, dest, target_is_directory=True)


def copy_tree(src: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = Path(root).relative_to(src)
        out_dir = dest / rel
        out_dir.mkdir(parents=True, exist_ok=True)
        for fname in sorted(files):
            if fname in SKIP_FILES or fname.endswith((".pyc", ".pyo")):
                continue
            shutil.copy2(Path(root) / fname, out_dir / fname)


def resolve_skill_source(base: Path, entry: dict[str, Any]) -> Path:
    name = entry["name"]
    cand_rel = base / entry["source_path"]
    if cand_rel.is_dir():
        return cand_rel.resolve()
    cand_direct = base / name
    if cand_direct.is_dir():
        return cand_direct.resolve()
    cand_skills = base / "skills" / name
    if cand_skills.is_dir():
        return cand_skills.resolve()
    raise FileNotFoundError(f"Skill '{name}' not found under source root: {base}")


def check_target(lock: dict[str, Any]) -> int:
    target_root = REPO_ROOT / lock["target_dir"]
    ok = 0
    missing = 0
    for entry in lock.get("skills", []):
        dest = target_root / entry["name"]
        if (dest / "SKILL.md").is_file():
            ok += 1
        else:
            missing += 1
            print(f"[sync_skills] MISSING: {dest}")
    print(f"[sync_skills] Check target={target_root}: ok={ok}, missing={missing}")
    return 0 if missing == 0 else 1


def sync_from_source(
    lock: dict[str, Any],
    source_root: Path,
    mode: str,
    dry_run: bool,
    force: bool,
) -> int:
    target_root = REPO_ROOT / lock["target_dir"]
    plans: list[tuple[str, Path, Path]] = []
    conflicts: list[Path] = []
    for entry in lock.get("skills", []):
        src = resolve_skill_source(source_root, entry)
        dest = target_root / entry["name"]
        if (dest.exists() or is_link_or_junction(dest)) and not force:
            if mode == "junction" and is_link_or_junction(dest) and dest.resolve() == src:
                plans.append((entry["name"], src, dest))
                continue
            conflicts.append(dest)
        plans.append((entry["name"], src, dest))

    if conflicts and not dry_run:
        for c in conflicts:
            print(f"[sync_skills] ERROR: destination exists (re-run with --force): {c}", file=sys.stderr)
        return 2

    tag = "DRY-RUN" if dry_run else mode.upper()
    print(f"[sync_skills] [{tag}] {len(plans)} skill(s) -> {target_root}")
    for name, src, dest in plans:
        if mode == "junction" and is_link_or_junction(dest) and dest.exists() and dest.resolve() == src:
            print(f"  = {name} (already linked)")
            continue
        print(f"  + {name} <- {src}")
        if dry_run:
            continue
        if dest.exists() or is_link_or_junction(dest):
            remove_existing_safe(dest)
        if mode == "junction":
            create_junction(src, dest)
        else:
            copy_tree(src, dest)
    return 0


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="Sync locked single-source skills into this repository.")
    parser.add_argument("--source", type=Path, help="Local checkout of the single-source skills repository.")
    parser.add_argument("--mode", choices=("junction", "copy"), default="junction", help="Materialization mode.")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without modifying files.")
    parser.add_argument("--force", action="store_true", help="Replace existing target skill directories.")
    parser.add_argument("--check", action="store_true", help="Verify materialized skills under target_dir.")
    parser.add_argument("--fetch-git", action="store_true", help="Clone pinned commit from source_repo via git when offline source is omitted.")
    args = parser.parse_args(argv)

    lock = load_lock()
    if args.check:
        return check_target(lock)

    env_source = os.environ.get("PERSONAL_SKILLS_DIR", "").strip() or os.environ.get("MZ_SKILLS_DIR", "").strip()
    source_path = args.source or (Path(env_source).expanduser() if env_source else None)

    if source_path is not None:
        if not source_path.exists():
            print(f"[sync_skills] ERROR: source path does not exist: {source_path}", file=sys.stderr)
            return 2
        return sync_from_source(lock, source_path.resolve(), mode=args.mode, dry_run=args.dry_run, force=args.force)

    if args.fetch_git:
        if args.mode == "junction":
            print("[sync_skills] NOTE: --fetch-git uses --mode copy so temporary clone can be cleaned up.")
            mode = "copy"
        else:
            mode = args.mode
        repo_slug = lock["source_repo"]
        url = f"https://github.com/{repo_slug}.git"
        with tempfile.TemporaryDirectory(prefix="skills_sync_") as tmp:
            clone_dir = Path(tmp) / "ssot"
            proc = subprocess.run(
                ["git", "clone", "--depth", "1", url, str(clone_dir)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if proc.returncode != 0:
                print(
                    f"[sync_skills] ERROR: failed to clone {repo_slug} (private repo access required).\n{proc.stderr}",
                    file=sys.stderr,
                )
                return 2
            commit = lock.get("pinned_commit")
            if commit:
                subprocess.run(["git", "-C", str(clone_dir), "fetch", "--depth", "1", "origin", commit], check=False)
                subprocess.run(["git", "-C", str(clone_dir), "checkout", commit], check=False)
            return sync_from_source(lock, clone_dir, mode=mode, dry_run=args.dry_run, force=args.force)

    print(
        f"[sync_skills] {lock['target_dir']}/ is maintained externally in {lock['source_repo']}.\n"
        "Pass --source <local-ssot-checkout> (or set PERSONAL_SKILLS_DIR / MZ_SKILLS_DIR), or pass --fetch-git.\n"
        "When running offline without materialized skills, src/mz/cards.py automatically falls back to built-in SKILL_DEFAULTS.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
