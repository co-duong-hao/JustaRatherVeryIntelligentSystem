"""Download local speech assets, with resumable ranges and upstream LFS checksums."""

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

BASE = Path(__file__).resolve().parent / "models"
VOICE = "en_GB-jarvis-high.onnx"
VOICE_SIZE = 63516687
CHUNK = 2_000_000


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(folder, repo, name, size, sha=None):
    target = BASE / folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if (
        target.exists()
        and target.stat().st_size == size
        and (not sha or digest(target) == sha)
    ):
        return
    url = "https://huggingface.co/" + repo + "/" + name + "?download=true"
    temp = target.with_suffix(target.suffix + ".part")
    if not temp.exists() and target.exists() and 0 < target.stat().st_size < size:
        target.replace(temp)
    offset = temp.stat().st_size if temp.exists() else 0
    if offset >= size or not sha:
        offset = 0

    def part(start):
        end = min(start + CHUNK, size) - 1 if sha else size - 1
        filename = temp.with_suffix(".part." + str(start))
        if filename.exists() and filename.stat().st_size == end - start + 1:
            return filename
        for attempt in range(10):
            try:
                headers = {"Range": f"bytes={start}-{end}"} if sha else {}
                r = httpx.get(url, headers=headers, timeout=90, follow_redirects=True)
                r.raise_for_status()
                if len(r.content) != end - start + 1 or (
                    sha
                    and not r.headers.get("content-range", "").startswith(
                        f"bytes {start}-"
                    )
                ):
                    raise ValueError("Unexpected range response")
                filename.write_bytes(r.content)
                return filename
            except (ValueError, httpx.HTTPError) as e:
                print(name, start, "retry", attempt, type(e).__name__, flush=True)
                time.sleep(min(12, attempt + 2))
        raise RuntimeError(f"Failed to download {name} at {start}")

    with (
        ThreadPoolExecutor(max_workers=6) as pool,
        temp.open("ab" if offset else "wb") as out,
    ):
        for path in pool.map(part, range(offset, size, CHUNK if sha else size)):
            out.write(path.read_bytes())
            out.flush()
            path.unlink()
            print(name, out.tell(), size, flush=True)
    if temp.stat().st_size != size or (sha and digest(temp) != sha):
        temp.unlink()
        raise RuntimeError("Integrity check failed for " + name)
    temp.replace(target)


def wake_models():
    checks = {
        "hey_jarvis_v0.1": "94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb",
        "melspectrogram": "ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f",
        "embedding_model": "70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f",
    }
    for name, expected in checks.items():
        target = BASE / "wake" / (name + ".onnx")
        target.parent.mkdir(exist_ok=True, parents=True)
        if target.exists() and digest(target) == expected:
            continue
        source = (
            "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"
            + target.name
        )
        data = (
            httpx.get(source, timeout=120, follow_redirects=True)
            .raise_for_status()
            .content
        )
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Model checksum failed: " + name)
        partial = target.with_suffix(".part")
        partial.write_bytes(data)
        partial.replace(target)


if __name__ == "__main__":
    wake_models()
    piper = (
        "vishalrao8/piper-jarvis-high/resolve/1a5b9a7f2608f68d54599df24a89307d44f42145"
    )
    whisper = "Systran/faster-whisper-small/resolve/main"
    fetch("piper", piper, VOICE + ".json", 4860)
    fetch(
        "piper",
        piper,
        VOICE,
        VOICE_SIZE,
        "6cc4ace257f80b04e222ee669f7cd8285e3edbee3c31d40ae7a75f2b8a2a970a",
    )
    for name, size in [
        ("config.json", 2370),
        ("tokenizer.json", 2203239),
        ("vocabulary.txt", 459861),
    ]:
        fetch("whisper", whisper, name, size)
    fetch(
        "whisper",
        whisper,
        "model.bin",
        483546902,
        "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
    )
