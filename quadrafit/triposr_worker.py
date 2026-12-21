# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone CPU worker. Only --setup uses the network. Never imports Blender."""

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.request
import venv
from pathlib import Path

REVISION = "01b2f1add36601f964a89fd8a3159919ced4aa40"
BASE = f"https://huggingface.co/fernandotonon/QtMeshEditor-triposr-onnx/resolve/{REVISION}/"
ENCODER = "triposr_encoder_int8.onnx"
DECODER = "triposr_decoder.onnx"
HASHES = {
    ENCODER: "0439dd35121fde195e73f93b0d81113be67ef9c1caa1db6498ae6c16e12fe089",
    DECODER: "68ab06fb5ed4646c6dc15293ec83de62ba11d50294030795e860bea96cd81706",
}
HOME = Path.home() / ".quadrafit" / "triposr-v1"


def python_path(root):
    return root / "venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def verified(path):
    if not path.is_file():
        return False
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest() == HASHES[path.name]


def status(job, message):
    print(message, flush=True)
    (job / "progress").write_text(message, encoding="utf-8")


def setup(root, job):
    if not (3, 11) <= sys.version_info[:2] <= (3, 13):
        raise RuntimeError("Per installare il motore serve Python 3.11, 3.12 o 3.13")
    root.mkdir(exist_ok=True, parents=True)
    status(job, "Preparazione ambiente Python isolato")
    venv.EnvBuilder(with_pip=True).create(root / "venv")
    py = python_path(root)
    status(job, "Installazione ONNX Runtime, NumPy, Pillow e scikit-image")
    subprocess.run(
        [
            str(py),
            "-I",
            "-m",
            "pip",
            "install",
            "--isolated",
            "--only-binary=:all:",
            "onnxruntime>=1.23.2,<2",
            "numpy>=2,<3",
            "Pillow>=11.3,<14",
            "scikit-image>=0.25,<0.27",
        ],
        check=True,
    )
    for name, expected in HASHES.items():
        path = root / name
        if verified(path):
            continue
        partial = path.with_suffix(".partial")
        with (
            urllib.request.urlopen(BASE + name, timeout=100) as response,
            partial.open("wb") as stream,
        ):
            while chunk := response.read(2**20):
                stream.write(chunk)
                if stream.tell() % (4 * 2**20) == 0:
                    status(job, f"TripoSR · {stream.tell() // 2**20} MiB scaricati")
        with partial.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != expected:
                partial.unlink()
                raise ValueError("Pesi incompleti o diversi da quelli previsti. Ripeti il download")
        partial.replace(path)
    subprocess.run(
        [str(py), "-I", "-c", "import onnxruntime, numpy, PIL, skimage.measure"], check=True
    )
    (root / "version").write_text(REVISION)
    status(job, "TripoSR pronto")


def prepare(path):
    """Match the 85% foreground occupancy and neutral gray used by TripoSR."""
    import numpy as np
    from PIL import Image, ImageOps
    from scipy.ndimage import binary_propagation

    with Image.open(path) as raw:
        if raw.format not in {"PNG", "JPEG", "WEBP"} or raw.width * raw.height > 32_000_000:
            raise ValueError("Usa PNG, JPG o WebP fino a 32 megapixel")
        rgba = ImageOps.exif_transpose(raw).convert("RGBA")
    rgba.thumbnail((1536, 1536))
    pixels = np.array(rgba)
    alpha = pixels[:, :, 3]
    if alpha.min() >= 245:
        # Remove only a near-uniform backdrop connected to the outside.
        rgb = pixels[:, :, :3].astype(np.float32)
        border = np.concatenate((rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]))
        color = np.median(border, axis=0)
        if np.percentile(np.linalg.norm(border - color, axis=1), 85) > 40:
            raise ValueError("Sfondo complesso. Ritaglia la parte su PNG trasparente")
        match = np.linalg.norm(rgb - color, axis=2) < 30
        seeds = np.zeros_like(match)
        seeds[:, [0, -1]] = True
        seeds[[0, -1], :] = True
        alpha[binary_propagation(seeds & match, mask=match)] = 0
    y, x = np.where(alpha > 60)
    if len(x) < 100 or min(np.ptp(x), np.ptp(y)) < 10:
        raise ValueError("Soggetto assente o troppo piccolo nella reference")
    cut = Image.fromarray(pixels).crop((x.min(), y.min(), x.max() + 1, y.max() + 1))
    ratio = 435 / max(cut.size)
    cut = cut.resize(tuple(max(1, round(n * ratio)) for n in cut.size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (512, 512), (128, 128, 128))
    canvas.paste(cut, ((512 - cut.width) // 2, (512 - cut.height) // 2), cut)
    return np.ascontiguousarray(
        np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    )


def reconstruct(root, job):
    import numpy as np
    import onnxruntime as ort
    from skimage.measure import marching_cubes

    cfg = json.loads((job / "request.json").read_text(encoding="utf-8"))
    n = int(cfg["resolution"])
    if n not in (64, 96, 128, 160):
        raise ValueError("Risoluzione non supportata")
    status(job, "Controllo dei pesi di TripoSR")
    if not all(verified(root / name) for name in HASHES):
        raise ValueError("File ONNX mancanti o modificati. Ripeti l'installazione")
    image = prepare(Path(cfg["image"]))
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    opts.log_severity_level = 3

    def load(name):
        return ort.InferenceSession(
            str(root / name), sess_options=opts, providers=["CPUExecutionProvider"]
        )

    status(job, "TripoSR · Analisi della reference")
    encoder = load(ENCODER)
    codes = encoder.run(None, {encoder.get_inputs()[0].name: image})[0]
    del encoder
    if codes.shape != (1, 3, 40, 64, 64) or not np.isfinite(codes).all():
        raise ValueError("TripoSR non ha prodotto una rappresentazione valida")
    decoder = load(DECODER)
    radius, chunk = 0.87, 32768
    density = np.empty(n**3, dtype=np.float32)
    step = 2 * radius / (n - 1)
    for start in range(0, n**3, chunk):
        idx = np.arange(start, min(start + chunk, n**3))
        pts = np.stack((idx // (n * n), idx // n % n, idx % n), axis=1).astype(np.float32)
        pts = pts * np.float32(step) - np.float32(radius)
        d = decoder.run(["density"], {"scene_codes": codes, "points": pts[None]})[0]
        density[start : start + len(idx)] = d.ravel()
        if start % (chunk * 4) == 0:
            status(job, f"TripoSR · Ricostruzione {int(100 * start / n**3)}%")
    field = density.reshape(n, n, n)
    if not np.isfinite(field).all() or field.max() <= 25 or field.min() >= 25:
        raise ValueError("Nessuna superficie rilevata. Prova un'altra immagine")
    # Pad the field to close any edge touching the sampling cube.
    status(job, "Estrazione della superficie e dei colori")
    verts, faces, _, _ = marching_cubes(np.pad(field, 1), level=25, allow_degenerate=False)
    verts = np.ascontiguousarray((verts - 1) * np.float32(step) - np.float32(radius))
    colors = []
    for pos in range(0, len(verts), chunk):
        colors.append(
            decoder.run(
                ["color"], {"scene_codes": codes, "points": verts[None, pos : pos + chunk]}
            )[0][0]
        )
    colors = np.concatenate(colors).clip(0, 1)
    # Native TripoSR front along +X to Blender front along -Y, Z up.
    verts = np.column_stack((verts[:, 1], -verts[:, 0], verts[:, 2]))
    a, b, c = verts[faces].transpose(1, 0, 2)
    if np.sum(a * np.cross(b, c)) < 0:
        faces = faces[:, ::-1]
    np.savez(job / "result.npz", verts=verts, faces=faces.astype(np.int32), colors=colors)
    status(job, f"TripoSR · {len(faces)} triangoli")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=HOME)
    parser.add_argument("--job", type=Path)
    parser.add_argument("--setup", action="store_true")
    args = parser.parse_args()
    job = args.job or args.root
    job.mkdir(parents=True, exist_ok=True)
    try:
        (setup if args.setup else reconstruct)(args.root, job)
    except Exception as exc:
        (job / "error").write_text(str(exc), encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
