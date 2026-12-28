"""
Lazy-loaded GPU-first CLIP vision/text embedding engine.
"""

import shutil
import sys
import threading

import numpy as np
from PIL import Image

from . import config


def detect_compute_device() -> dict:
    """Detect best available GPU acceleration without forcing heavy imports if absent."""
    try:
        import torch

        if torch.cuda.is_available():
            return {
                "gpu": True,
                "backend": f"CUDA ({torch.cuda.get_device_name(0)})",
                "device_type": "cuda",
                "hint": "",
            }
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return {"gpu": True, "backend": "Apple MPS", "device_type": "mps", "hint": ""}
    except Exception:
        pass

    try:
        import torch_directml  # noqa: F401

        return {"gpu": True, "backend": "DirectML GPU", "device_type": "directml", "hint": ""}
    except Exception:
        pass

    try:
        import onnxruntime as ort

        providers = ort.get_available_providers()
        for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "ROCMExecutionProvider", "CoreMLExecutionProvider"):
            if p in providers:
                return {"gpu": True, "backend": p.replace("ExecutionProvider", ""), "device_type": "onnx-gpu", "hint": ""}
    except Exception:
        pass

    hint = ""
    if sys.platform == "win32" and shutil.which("nvidia-smi"):
        hint = "NVIDIA GPU detected; install CUDA PyTorch or torch-directml for GPU-accelerated AI search."
    return {"gpu": False, "backend": "CPU", "device_type": "cpu", "hint": hint}


class AIEngine:
    """Lazy-loaded singleton CLIP engine supporting GPU/CPU batched inference."""

    def __init__(self, model_id: str = config.AI_MODEL_ID):
        self.model_id = model_id
        self._lock = threading.Lock()
        self._loaded = False
        self._torch = None
        self._device = None
        self._dtype = None
        self._model = None
        self._processor = None

    def ensure_loaded(self):
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            import torch
            from transformers import CLIPModel, CLIPProcessor

            self._torch = torch
            if torch.cuda.is_available():
                self._device = torch.device("cuda")
                self._dtype = torch.float16
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                self._device = torch.device("mps")
                self._dtype = torch.float32
            else:
                try:
                    import torch_directml

                    self._device = torch_directml.device()
                    self._dtype = torch.float32
                except Exception:
                    self._device = torch.device("cpu")
                    self._dtype = torch.float32

            self._processor = CLIPProcessor.from_pretrained(self.model_id)
            self._model = CLIPModel.from_pretrained(self.model_id)
            self._model.to(self._device, dtype=self._dtype)
            self._model.eval()
            self._loaded = True

    def _to_numpy(self, feat_out) -> np.ndarray:
        if hasattr(feat_out, "pooler_output"):
            feat_out = feat_out.pooler_output
        elif isinstance(feat_out, (tuple, list)):
            feat_out = feat_out[0]
        feat_out = feat_out.float()
        feat_out = feat_out / feat_out.norm(dim=-1, keepdim=True).clamp(min=1e-10)
        return feat_out.detach().cpu().numpy().astype(np.float32)

    def encode_images_batch(self, rgb_images: list[Image.Image]) -> np.ndarray:
        self.ensure_loaded()
        if not rgb_images:
            return np.empty((0, 512), dtype=np.float32)
        torch = self._torch
        with self._lock:
            inputs = self._processor(images=rgb_images, return_tensors="pt", padding=True)
            pixel_values = inputs["pixel_values"].to(self._device, dtype=self._dtype)
            with torch.inference_mode():
                feats = self._model.get_image_features(pixel_values=pixel_values)
                return self._to_numpy(feats)

    def encode_text(self, text: str) -> np.ndarray:
        self.ensure_loaded()
        torch = self._torch
        with self._lock:
            inputs = self._processor(text=[text], return_tensors="pt", padding=True, truncation=True)
            input_ids = inputs["input_ids"].to(self._device)
            attention_mask = inputs["attention_mask"].to(self._device)
            with torch.inference_mode():
                feats = self._model.get_text_features(input_ids=input_ids, attention_mask=attention_mask)
                return self._to_numpy(feats)[0]

    def device_label(self) -> str:
        if not self._loaded:
            return detect_compute_device()["backend"]
        return str(self._device)


ai_engine = AIEngine()
