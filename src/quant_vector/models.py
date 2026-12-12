import cv2
import numpy as np
import torch
from rapidocr_onnxruntime import RapidOCR
from transformers import (
    AutoImageProcessor,
    AutoModel,
    AutoTokenizer,
    BertTokenizer,
    ChineseCLIPModel,
)

from .metrics import characters

CLIP_MODEL = "OFA-Sys/chinese-clip-vit-base-patch16"
BGE_MODEL = "BAAI/bge-small-zh-v1.5"


class Encoders:
    def __init__(self, device: str, threads: int):
        self.device = device
        torch.set_num_threads(threads)
        print(f"加载本地向量与 OCR 模型（{device}）", flush=True)
        self.clip = (
            ChineseCLIPModel.from_pretrained(CLIP_MODEL, use_safetensors=False).to(device).eval()
        )
        self.clip_processor = AutoImageProcessor.from_pretrained(CLIP_MODEL, backend="pil")
        self.clip_tokenizer = BertTokenizer.from_pretrained(CLIP_MODEL)
        self.bge = AutoModel.from_pretrained(BGE_MODEL, use_safetensors=True).to(device).eval()
        self.bge_tokenizer = AutoTokenizer.from_pretrained(BGE_MODEL)
        self.ocr = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)

    @staticmethod
    def normalized(values: torch.Tensor) -> np.ndarray:
        return torch.nn.functional.normalize(values.float(), dim=-1).cpu().numpy()

    @torch.inference_mode()
    def image_vectors(self, images) -> np.ndarray:
        pixels = self.clip_processor(images=images, return_tensors="pt").to(self.device)
        output = self.clip.get_image_features(**pixels)
        return self.normalized(output.pooler_output)

    @torch.inference_mode()
    def clip_text_vectors(self, texts: list[str]) -> np.ndarray:
        inputs = self.clip_tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=self.clip.config.text_config.max_position_embeddings,
            return_tensors="pt",
        ).to(self.device)
        return self.normalized(self.clip.get_text_features(**inputs).pooler_output)

    @torch.inference_mode()
    def bge_vectors(self, texts: list[str]) -> np.ndarray:
        inputs = self.bge_tokenizer(
            texts, padding=True, truncation=True, max_length=512, return_tensors="pt"
        ).to(self.device)
        return self.normalized(self.bge(**inputs).last_hidden_state[:, 0])

    def ocr_tokens(self, image):
        bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
        lines, _ = self.ocr(bgr)
        return characters("".join(line[1] for line in (lines or [])))
