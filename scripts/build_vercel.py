"""Collect what the website needs into build/vercel/, ready to deploy to Vercel.

    python scripts/build_vercel.py
    cd build/vercel && npx vercel deploy --prod

Only the app, the search code and compressed copies of the two data files go in. The crawler,
notebooks and raw data stay out, and so do their packages. Run it again after changing the
site or rebuilding the index.
"""
import gzip
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "vercel"
DATA = ["data/processed/articles.jsonl", "data/index/bm25.pkl"]
PACKAGES = ("flask", "numpy")  # versions come from requirements.txt

MAIN = '''from app import create_app

app = create_app()
'''


def main():
    missing = [f for f in DATA if not (ROOT / f).exists()]
    if missing:
        raise SystemExit(f"missing {', '.join(missing)}: see 'Get the data' in README.md")

    # start clean, but keep .vercel/ (it remembers which Vercel project this is)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.iterdir():
        if old.name != ".vercel":
            shutil.rmtree(old) if old.is_dir() else old.unlink()

    skip = shutil.ignore_patterns("__pycache__", ".DS_Store")
    shutil.copytree(ROOT / "app", OUT / "app", ignore=skip)
    shutil.copytree(ROOT / "ggsearch", OUT / "ggsearch", ignore=skip)
    # Vercel serves public/ itself, so the css doesn't go through Flask
    shutil.copytree(ROOT / "app" / "static", OUT / "public" / "static", ignore=skip)

    for name in DATA:
        target = OUT / (name + ".gz")
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(ROOT / name, "rb") as src, gzip.open(target, "wb", compresslevel=9) as dst:
            shutil.copyfileobj(src, dst)

    wanted = [line for line in (ROOT / "requirements.txt").read_text().splitlines() if line.startswith(PACKAGES)]
    (OUT / "requirements.txt").write_text("\n".join(wanted) + "\n")
    (OUT / ".python-version").write_text("3.12\n")
    (OUT / "main.py").write_text(MAIN)
    # run in Singapore, close to our readers (the default is the US)
    (OUT / "vercel.json").write_text('{"regions": ["sin1"]}\n')

    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    print(f"{OUT.relative_to(ROOT)} is ready ({size:.0f} MB)")


if __name__ == "__main__":
    main()
