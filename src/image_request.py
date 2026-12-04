def generation_request(base_url: str, model: str, prompt: str, size: str) -> tuple[str, dict]:
    if base_url.rstrip("/") == "https://openrouter.ai/api/v1" and model == "flux-2-pro":
        if size != "1024x1024":
            raise ValueError("FLUX 对照实验使用 1024×1024 的方图")
        return "/images", {
            "model": "black-forest-labs/flux.2-pro",
            "prompt": prompt,
            "aspect_ratio": "1:1",
        }
    return "/images/generations", {"model": model, "prompt": prompt, "size": size, "n": 1}
