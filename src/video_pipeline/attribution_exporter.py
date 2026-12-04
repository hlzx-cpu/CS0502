import argparse
import csv
from dataclasses import dataclass
from html import escape
from os.path import relpath
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from .archive import IMAGE_GROUPS, VIDEO_GROUP, read_round
from .image_contrast_runner import validate_image
from .prepare_videos import validate_video

EXPERIMENTS = ("exp1_baseline", *sorted(IMAGE_GROUPS), VIDEO_GROUP)
COLUMNS = (
    "exp_id",
    "sample_id",
    "category",
    "round",
    "feature_type",
    "loss_stage",
    "evidence_summary",
)
FEATURES = {
    "object_category",
    "object_count",
    "color_tone",
    "spatial_layout",
    "text_content",
    "motion_trajectory",
}
STAGES = {"describer_omission", "generator_deviation", "hallucination_amplification"}


@dataclass(frozen=True)
class Evidence:
    exp_id: str
    sample_id: str
    category: str
    number: int
    previous: Path
    description: Path
    current: Path


def scan(root: Path, selected: set[str] | None = None) -> list[Evidence]:
    rows = []
    for exp_id in EXPERIMENTS:
        directory = root / exp_id
        if not directory.is_dir():
            continue
        is_video = exp_id == VIDEO_GROUP
        modality = "video" if is_video else "image"
        validate = validate_video if is_video else validate_image
        for sample_dir in sorted(directory.iterdir()):
            sample_id = sample_dir.name
            if (
                not sample_dir.is_dir()
                or sample_id.startswith(".")
                or (selected and sample_id not in selected)
            ):
                continue
            previous = None
            category = "action_video" if is_video else sample_id.rsplit("_", 1)[0]
            limit = 3 if is_video else 5
            for path in sorted(sample_dir.glob("round_*")):
                if path.name not in {f"round_{n:02d}" for n in range(limit + 1)}:
                    raise ValueError(f"{path}: 目录不符合轮次契约")
                number = int(path.name[-2:])
                expected = {
                    "exp_id": exp_id,
                    "sample_id": sample_id,
                    "round": number,
                    "category": category,
                    "modality": modality,
                }
                record = read_round(path, validate, expected)
                media = path / record["media_file"]
                if number == 0:
                    previous = media
                    continue
                if previous is None or previous.parent.name != f"round_{number - 1:02d}":
                    raise ValueError(f"{path}: 缺少可回查的上一轮媒体")
                rows.append(
                    Evidence(
                        exp_id,
                        sample_id,
                        category,
                        number,
                        previous,
                        path / "description.txt",
                        media,
                    )
                )
                previous = media
    return rows


def link(path, output):
    return quote(Path(relpath(path, output.parent)).as_posix(), safe="/")


def export_review(rows: list[Evidence], markdown: Path, page: Path) -> None:
    if not rows:
        raise ValueError("没有可回查的传递轮次")
    markdown.parent.mkdir(parents=True, exist_ok=True)
    page.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 逐轮失真证据", ""]
    sections = []
    for row in rows:
        label = f"{row.exp_id} / {row.sample_id} / 第 {row.number} 轮"
        description = row.description.read_text(encoding="utf-8")
        # 保留描述原文链接，表内的单元格避免 Markdown 分隔符和 HTML 改写。
        text = escape(description).replace("|", "&#124;").replace("\n", "<br>")
        before = link(row.previous, markdown)
        after = link(row.current, markdown)
        if row.current.suffix == ".mp4":
            left, right = f"[播放上一轮]({before})", f"[播放本轮]({after})"
        else:
            left, right = f"![上一轮]({before})", f"![本轮]({after})"
        lines.extend(
            [
                f"## {label}",
                "",
                "| 上一轮媒体 | 本轮描述 | 本轮媒体 |",
                "| --- | --- | --- |",
                f"| {left} | {text} [查看原文]({link(row.description, markdown)}) | {right} |",
                "",
            ]
        )

        def display(path):
            url = escape(link(path, page), quote=True)
            if path.suffix == ".mp4":
                return f'<video src="{url}" controls preload="none"></video>'
            return f'<a href="{url}"><img src="{url}" alt="第 {path.parent.name[-2:]} 轮" loading="lazy"></a>'

        sections.append(
            f'<section><h2>{escape(label)}</h2><div class="evidence">'
            f"<div><h3>上一轮媒体</h3>{display(row.previous)}</div>"
            f"<div><h3>本轮描述</h3><p>{escape(description)}</p>"
            f'<a href="{escape(link(row.description, page), quote=True)}">查看原文</a></div>'
            f"<div><h3>本轮媒体</h3>{display(row.current)}</div></div></section>"
        )

    markdown.write_text("\n".join(lines), encoding="utf-8")
    page.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width, initial-scale=1"><title>逐轮失真证据</title>'
        "<style>body{font:16px system-ui;margin:2rem auto;max-width:1200px;padding:0 1rem}"
        "section{border-top:1px solid #aaa;padding:1rem 0}.evidence{display:grid;"
        "grid-template-columns:1fr 1fr 1fr;gap:1rem}.evidence img,.evidence video{display:block;"
        "width:100%;max-height:400px;object-fit:contain}p{white-space:pre-wrap}"
        "@media(max-width:720px){.evidence{grid-template-columns:1fr}}</style>"
        "<body><h1>逐轮失真证据</h1>" + "".join(sections) + "</body></html>",
        encoding="utf-8",
    )


def validate_csv(source: Path, evidence: list[Evidence], minimum: int = 40) -> list[dict]:
    references = {(row.exp_id, row.sample_id, row.category, str(row.number)) for row in evidence}
    rows = []
    seen = set()
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(COLUMNS):
            raise ValueError(f"{source}: CSV 表头须与七字段契约一致")
        for row in reader:
            if None in row or any(
                not isinstance(value, str) or not value.strip() for value in row.values()
            ):
                raise ValueError(f"{source}:{reader.line_num}: 字段缺失或为空")
            row = {key: value.strip() for key, value in row.items()}
            key = tuple(row[column] for column in COLUMNS[:4])
            if key not in references:
                raise ValueError(f"{source}:{reader.line_num}: 找不到该组、样本和轮次的完整证据")
            if row["feature_type"] not in FEATURES or row["loss_stage"] not in STAGES:
                raise ValueError(f"{source}:{reader.line_num}: 特征类型或失真阶段不合法")
            if row["feature_type"] == "motion_trajectory" and row["exp_id"] != VIDEO_GROUP:
                raise ValueError(f"{source}:{reader.line_num}: 动作轨迹适用于视频记录")
            if row["loss_stage"] == "hallucination_amplification":
                next_round = (*key[:3], str(int(row["round"]) + 1))
                if next_round not in references:
                    raise ValueError(f"{source}:{reader.line_num}: 幻觉放大需要可回查的后续轮次")
            signature = tuple(row[column] for column in COLUMNS)
            if signature in seen:
                raise ValueError(f"{source}:{reader.line_num}: 重复归因记录")
            seen.add(signature)
            rows.append(row)
    if len(rows) < minimum:
        raise ValueError(f"{source}: 需要至少 {minimum} 条归因，实有 {len(rows)} 条")
    return rows


def export_csv(rows, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staged = Path(temporary) / output.name
        with staged.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        staged.replace(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="并排查看逐轮证据，校验并导出人工归因")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--sample", action="append")
    parser.add_argument("--review-dir", type=Path, default=Path("outputs/attribution"))
    parser.add_argument("--annotations", type=Path, help="人工核对后的七字段 CSV")
    parser.add_argument(
        "--csv-out", type=Path, default=Path("outputs/tables/error_attribution.csv")
    )
    args = parser.parse_args(argv)
    if args.sample and args.annotations:
        parser.error("导出正式 CSV 时须扫描全部样本")
    try:
        rows = scan(args.runs_dir, set(args.sample) if args.sample else None)
        export_review(rows, args.review_dir / "review.md", args.review_dir / "review.html")
        print(f"{len(rows)} 轮媒体与描述已并排整理到 {args.review_dir}")
        if args.annotations:
            annotations = validate_csv(args.annotations, rows)
            export_csv(annotations, args.csv_out)
            print(f"{len(annotations)} 条已核对的归因写入 {args.csv_out}")
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"错误：{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
