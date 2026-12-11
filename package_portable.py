"""Packages the built RealOrLies.exe and Vietnamese guide into a portable ZIP archive."""

from __future__ import annotations

from pathlib import Path
import shutil
import zipfile


def main() -> None:
    root = Path(__file__).resolve().parent
    exe_path = root / "dist" / "RealOrLies.exe"
    guide_path = root / "HUONG_DAN_CHOI.txt"

    if not exe_path.exists():
        raise FileNotFoundError(f"Executable not found: {exe_path}")

    portable_dir = root / "release" / "RealOrLies_Portable"
    portable_dir.mkdir(parents=True, exist_ok=True)

    target_exe = portable_dir / "RealOrLies.exe"
    target_guide = portable_dir / "HUONG_DAN_CHOI.txt"
    shutil.copy2(exe_path, target_exe)
    shutil.copy2(guide_path, target_guide)

    zip_path = root / "release" / "RealOrLies_Portable_Win64.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(target_exe, arcname="RealOrLies_Portable/RealOrLies.exe")
        zf.write(target_guide, arcname="RealOrLies_Portable/HUONG_DAN_CHOI.txt")

    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"Created portable folder: {portable_dir}")
    print(f"Created portable ZIP:    {zip_path} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
