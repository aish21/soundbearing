"""Phase 0 item 6, step 1: download the candidate models and export them to ONNX.

Throwaway. Usage: python prepare.py WORK_DIR
"""

import hashlib
import importlib.util
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch

# Each file is checked against its SHA-256, so a changed upload cannot slip in unnoticed.
EFFICIENTAT = "https://github.com/fschmid56/EfficientAT/releases/download/v0.0.1/"
FILES = {
    "mn04.pt": (
        EFFICIENTAT + "mn04_as_mAP_432.pt",
        "899a8c6217063f6941793102a2780b3dd788ab11fce468d9cf5f0577c453321c",
    ),
    "mn10.pt": (
        EFFICIENTAT + "mn10_as_mAP_471.pt",
        "0bd7dc2443af498c289a2e739f02ebb515d6aa3fd3ab9db539c86123ae368a4e",
    ),
    "panns_mobilenetv2.pth": (
        "https://zenodo.org/api/records/3987831/files/MobileNetV2_mAP=0.383.pth/content",
        "22437af9eb5ed1854b5ad285b4a17d5fc566f1a3b23df40db5541f5705ca340f",
    ),
    "yamnet.tflite": (
        "https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite",
        "4d8b4a53282dc83ef04e3e7dbc4fbc98082e34e44ed798e16c3a0cdd4c584faf",
    ),
}
# The weights need their authors' model code. Pinned to the commits that were read first.
REPOS = {
    "EfficientAT": (
        "https://github.com/fschmid56/EfficientAT",
        "a425fdce92572e602a1d5634799bd9f1f2efa806",
    ),
    "panns": (
        "https://github.com/qiuqiangkong/audioset_tagging_cnn",
        "d2f4b8c18eab44737fcc0de1248ae21eb43f6aa4",
    ),
}
SAMPLE_RATE = 32_000  # both PyTorch models expect 32 kHz; one window is one second


class FirstOutput(torch.nn.Module):
    """Keep only the class scores; both models also return an embedding."""

    def __init__(self, model: torch.nn.Module, key: int | str) -> None:
        super().__init__()
        self.model, self.key = model, key

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.model(x)[self.key]


def download(work: Path) -> None:
    for name, (url, expected) in FILES.items():
        path = work / name
        if not path.exists():
            # Rename only when complete, so an interrupted download is not mistaken for the file.
            partial = work / f"{name}.partial"
            urllib.request.urlretrieve(url, partial)
            partial.replace(path)
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(f"{name}: checksum is {actual}, expected {expected}")
    for name, (url, commit) in REPOS.items():
        git = ["git", "-C", str(work / name)]
        subprocess.run(["git", "init", "-q", str(work / name)], check=True)  # safe to repeat
        # Compare commits, not folders: a failed fetch leaves a folder with nothing in it.
        head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True)
        if head.stdout.strip() != commit:
            subprocess.run([*git, "fetch", "-q", "--depth", "1", url, commit], check=True)
            subprocess.run([*git, "checkout", "-q", "FETCH_HEAD"], check=True)


def export(model: torch.nn.Module, example: torch.Tensor, path: Path) -> None:
    """Export to ONNX, then check that ONNX Runtime gives the same scores as PyTorch."""
    model.eval()  # turns off dropout and augmentation
    torch.onnx.export(model, (example,), path, input_names=["x"], output_names=["y"], dynamo=False)
    with torch.no_grad():
        want = model(example).numpy()
    session = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    got = session.run(None, {"x": example.numpy()})[0]
    print(f"{path.name}: largest difference from PyTorch {np.abs(want - got).max():.1e}")


def main() -> None:
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    download(work)
    torch.manual_seed(0)
    audio = torch.randn(1, SAMPLE_RATE) * 0.1

    # The authors' code is not a package and reads files by relative path.
    os.chdir(work / "EfficientAT")
    sys.path.insert(0, str(work / "EfficientAT"))
    from models.mn.model import get_model
    from models.preprocess import AugmentMelSTFT

    mel = AugmentMelSTFT(freqm=0, timem=0).eval()
    features = mel(audio)  # (1, 128 mel bands, 100 frames)
    # Save the filter bank and one example, so benchmark.py can do this step without PyTorch.
    import torchaudio

    bank, _ = torchaudio.compliance.kaldi.get_mel_banks(
        128, 1024, SAMPLE_RATE, mel.fmin, mel.fmax, 100.0, -500.0, 1.0
    )
    np.savez(
        work / "mel.npz",
        bank=np.pad(bank.numpy(), ((0, 0), (0, 1))),
        audio=audio[0].numpy(),
        features=features[0].numpy(),
    )
    for name, width in (("mn04", 0.4), ("mn10", 1.0)):
        model = get_model(width_mult=width)
        # weights_only stops the file from running code when it is loaded.
        model.load_state_dict(torch.load(work / f"{name}.pt", weights_only=True))
        export(FirstOutput(model, 0), features[None], work / f"{name}_1s.onnx")
        # Trained on 10 s clips, so also export a version that takes a 10 s input.
        ten_seconds = mel(audio.repeat(1, 10))[None]
        export(FirstOutput(model, 0), ten_seconds, work / f"{name}_10s.onnx")

    # Both projects call their module "models", so load this one under another name.
    sys.path.insert(0, str(work / "panns" / "pytorch"))
    spec = importlib.util.spec_from_file_location("panns", work / "panns/pytorch/models.py")
    panns = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(panns)

    model = panns.MobileNetV2(SAMPLE_RATE, 1024, 320, 64, 50, 14_000, 527)
    # This older file format cannot be loaded with weights_only, so it could run code. Its contents
    # were listed with pickletools first: it only rebuilds tensors. The checksum pins that file.
    weights = torch.load(work / "panns_mobilenetv2.pth", weights_only=False, map_location="cpu")
    model.load_state_dict(weights["model"])
    export(FirstOutput(model, "clipwise_output"), audio, work / "panns_mobilenetv2.onnx")


if __name__ == "__main__":
    main()
