"""Import chronologically downloaded Google Flow MP4/PNG assets into a project's 02_images/ or 03_clips/."""
import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def import_assets(project_dir: Path, source_dir: Path, target_sub: str, scene_ids: list[str], ext_filter: str):
    dst_dir = project_dir / target_sub
    dst_dir.mkdir(parents=True, exist_ok=True)

    candidates = [
        f for f in source_dir.iterdir()
        if f.is_file() and (not ext_filter or f.suffix.lower() == ext_filter.lower())
    ]
    candidates.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    picked = list(reversed(candidates[: len(scene_ids)]))

    if len(picked) < len(scene_ids):
        raise RuntimeError(f"Found only {len(picked)} matching files in {source_dir}, expected {len(scene_ids)}.")

    for sid, src_file in zip(scene_ids, picked):
        dst = dst_dir / f"{sid}{src_file.suffix.lower()}"
        shutil.copy2(src_file, dst)
        print(f"  {src_file.name}  -->  {dst.relative_to(project_dir)}")

    print(f"[OK] Imported {len(picked)} files into {dst_dir}")


def main():
    parser = argparse.ArgumentParser(description="Import newest Google Flow downloads into project folders.")
    parser.add_argument("project", help="Project folder name under projects/ or full path")
    parser.add_argument("--source", default=str(Path.home() / "Downloads"), help="Source download directory")
    parser.add_argument("--type", choices=["clips", "images"], default="clips", help="Import into 03_clips or 02_images")
    parser.add_argument("--scenes", nargs="+", required=True, help="Scene IDs in chronological download order (oldest -> newest)")
    args = parser.parse_args()

    p = Path(args.project)
    if not p.exists():
        p = ROOT / "projects" / args.project

    target_sub = "03_clips" if args.type == "clips" else "02_images"
    ext = ".mp4" if args.type == "clips" else ""
    import_assets(p, Path(args.source), target_sub, args.scenes, ext)


if __name__ == "__main__":
    main()
