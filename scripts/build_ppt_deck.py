import argparse
from pathlib import Path

if __package__:
    from .ppt_deck.archives import ROOT
    from .ppt_deck.deck import Deck
else:
    from ppt_deck.archives import ROOT
    from ppt_deck.deck import Deck


def main():
    ap = argparse.ArgumentParser(description="制作课程汇报母版或从本地正式归档生成 PPT。")
    ap.add_argument("--runs-dir", type=Path)
    ap.add_argument("--outputs-dir", type=Path)
    ap.add_argument("--demo-video", type=Path)
    ap.add_argument("--details", type=Path, help="成员、核验结论及竞猜顺序的 JSON")
    ap.add_argument(
        "--dest", type=Path, default=ROOT / "docs", help="PPT 与逐页交接清单的目标文件夹"
    )
    args = ap.parse_args()
    if (args.runs_dir is None) != (args.outputs_dir is None):
        ap.error("--runs-dir 与 --outputs-dir 需同时指定")
    deck = Deck(args)
    deck.make()
    deck.save()


if __name__ == "__main__":
    main()
