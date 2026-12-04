import argparse
import sys
from pathlib import Path

from .config import load_config, load_relay_settings
from .relay_client import RelayClient
from .runner import run_experiment, verify_experiment


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="运行或校验静态图像传话实验")
    parser.add_argument("--config", type=Path, required=True, help="实验 YAML")
    parser.add_argument("--sample", help="只处理指定样本，例如 poster_01")
    parser.add_argument("--max-rounds", type=int, help="最多执行的传递轮数，另存第 0 轮")
    parser.add_argument(
        "--assets-dir", type=Path, default=Path("assets/images"), help="原始图像根目录"
    )
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"), help="逐轮归档根目录")
    parser.add_argument("--verify", action="store_true", help="离线校验归档")
    args, extra = parser.parse_known_args(argv)

    try:
        config = load_config(args.config)
        if config.exp_id in {"exp3a_vlm_terra", "exp3b_t2i_flux"}:
            from src.video_pipeline.image_contrast_runner import main as contrast_main

            return contrast_main(argv)
        if extra:
            parser.error("无法识别的参数 " + " ".join(extra))
        samples = tuple(sample for sample in config.samples if sample.sample_id == args.sample)
        if args.sample and not samples:
            parser.error(f"配置中找不到样本 {args.sample}")
        samples = samples if args.sample else config.samples
        limit = config.rounds if args.max_rounds is None else args.max_rounds
        if not 1 <= limit <= config.rounds:
            parser.error(f"--max-rounds 必须在 1–{config.rounds} 之间")

        if args.verify:
            verify_experiment(config, samples, limit, args.runs_dir)
        else:
            relay = RelayClient(load_relay_settings(Path(".env"), config.exp_id))
            try:
                run_experiment(config, samples, limit, args.assets_dir, args.runs_dir, relay)
            finally:
                relay.close()
    except (OSError, RuntimeError, ValueError) as error:
        print(f"错误：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
