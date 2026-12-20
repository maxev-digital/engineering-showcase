"""Image and video generation through Hedra's multi-model API (Seedream stills, Kling image-to-video).

Every job is priced with the estimate endpoint before it runs and reported to the ledger the moment it
is accepted. After that, only a FAILED status from Hedra counts as failure: a dropped connection or a
broken download leaves the job pending, and the next run recovers it by id instead of paying again.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from contentpipe.ledger import JobStillRunning, Ticket
from contentpipe.media.ffmpeg import run as ffmpeg
from contentpipe.spec import Aspect

API = "https://api.hedra.com/v3"
UA = "contentpipe/0.1"
POLL_S, MAX_WAIT_S = 10, 900
DONE, FAILED = {"completed", "succeeded"}, {"failed", "error", "cancelled", "canceled"}
# Per-model input overrides. PixVerse takes its frame shape from the start image and adds audio by default.
MODEL_INPUT: dict[str, dict[str, Any]] = {"pixverse-v6": {"generate_audio": False}}
NO_ASPECT_WITH_IMAGE = {"pixverse-v6"}


class JobFailed(RuntimeError):
    """Hedra reported the job failed: it is not billed and may be retried."""


@dataclass
class HedraVisuals:
    image_model: str = "seedream-55"
    video_models: tuple[str, ...] = ("kling-25-turbo", "pixverse-v6")
    name: str = "hedra"
    key: str = field(default_factory=lambda: os.environ.get("HEDRA_API_KEY", ""))
    uploads: dict[Path, str] = field(default_factory=dict)

    def _req(self, path: str, body: bytes | dict[str, Any] | None = None, ctype: str = "application/json",
             tries: int = 4) -> dict[str, Any]:
        if not self.key:
            raise RuntimeError("HEDRA_API_KEY is not set")
        data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
        is_submit = path.startswith("/models/") and not path.endswith("/estimate") and data is not None
        for attempt in range(tries):
            req = urllib.request.Request(f"{API}{path}", data=data, method="POST" if data is not None else "GET",
                                         headers={"x-api-key": self.key, "User-Agent": UA, "Content-Type": ctype})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    out: dict[str, Any] = json.loads(r.read())
                    return out
            except urllib.error.HTTPError as e:
                # A submit that 5xx'd may have been accepted: never retry it blindly.
                retry = e.code == 429 or (e.code >= 500 and not is_submit)
                if not retry or attempt == tries - 1:
                    raise RuntimeError(f"HTTP {e.code} on {path}: {e.read()[:200]!r}") from e
                time.sleep(float(e.headers.get("Retry-After") or 2 ** (attempt + 2)))
            except (urllib.error.URLError, TimeoutError) as e:
                if is_submit or attempt == tries - 1:
                    raise RuntimeError(f"network error on {path}: {e}") from e
                time.sleep(2 ** (attempt + 2))
        raise RuntimeError(f"unreachable: {path}")

    def _estimate(self, model: str, inp: dict[str, Any]) -> float:
        return float(self._req(f"/models/{model}/estimate", {"input": inp})["cost"])

    def _upload(self, still: Path) -> str:
        """Upload a JPEG copy of the still (Hedra only accepts its own file URLs, max ~10 MB)."""
        if still not in self.uploads:
            jpg = still.with_suffix(".upload.jpg")
            ffmpeg(["-i", still, "-q:v", "3", jpg])
            boundary = "----contentpipe"
            body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{jpg.name}"\r\n'
                    f"Content-Type: image/jpeg\r\n\r\n").encode() + jpg.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
            self.uploads[still] = str(self._req("/files", body, f"multipart/form-data; boundary={boundary}")["url"])
        return self.uploads[still]

    def _make(self, model: str, inp: dict[str, Any], dest: Path, ticket: Ticket) -> None:
        job = ticket.existing
        if job is None:
            cost = self._estimate(model, inp)
            accepted = self._req(f"/models/{model}", {"input": inp})
            job = str(accepted.get("job_id") or accepted.get("id"))
            ticket.submitted(job, cost)                 # billed once accepted
        try:
            self._wait_and_fetch(model, job, dest)
        except JobFailed:
            raise
        except Exception as e:                          # state unknown: keep it pending, never pay again
            raise JobStillRunning(f"{model} job {job}: {str(e)[:200]}") from e

    def _wait_and_fetch(self, model: str, job: str, dest: Path) -> None:
        t0 = time.time()
        while time.time() - t0 < MAX_WAIT_S:
            status = str(self._req(f"/jobs/{job}/status").get("status", "")).lower()
            if status in DONE:
                break
            if status in FAILED:
                raise JobFailed(f"{model} job {job} {status}")
            time.sleep(POLL_S)
        else:
            raise TimeoutError(f"still running after {MAX_WAIT_S}s")
        outs = self._req(f"/jobs/{job}").get("outputs") or []
        url = str(outs[0].get("url", "")) if outs else ""
        if not url.startswith("https://"):
            raise RuntimeError("completed without a file URL")
        part = dest.with_suffix(dest.suffix + ".part")
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r:
            part.write_bytes(r.read())
        part.replace(dest)                              # atomic: a cut-off download never looks finished

    def _image_input(self, prompt: str, aspect: Aspect) -> dict[str, Any]:
        return {"prompt": prompt, "aspect_ratio": aspect.value, "resolution": "2K", "output_format": "png"}

    def estimate_image(self, aspect: Aspect) -> float:
        return self._estimate(self.image_model, self._image_input("estimate", aspect))

    def image(self, prompt: str, aspect: Aspect, dest: Path, ticket: Ticket) -> None:
        self._make(self.image_model, self._image_input(prompt, aspect), dest, ticket)

    def _video_input(self, model: str, prompt: str, aspect: Aspect, seconds: int, url: str) -> dict[str, Any]:
        inp: dict[str, Any] = {"prompt": prompt, "start_image": {"source": "url", "url": url},
                               "resolution": "1080p", "duration_ms": seconds * 1000, **MODEL_INPUT.get(model, {})}
        if model not in NO_ASPECT_WITH_IMAGE:
            inp["aspect_ratio"] = aspect.value
        return inp

    def estimate_video(self, model: str, still: Path, aspect: Aspect, seconds: int) -> float:
        return self._estimate(model, self._video_input(model, "estimate", aspect, seconds, self._upload(still)))

    def video(self, model: str, still: Path, prompt: str, aspect: Aspect, seconds: int,
              dest: Path, ticket: Ticket) -> None:
        url = "" if ticket.existing else self._upload(still)
        self._make(model, self._video_input(model, prompt, aspect, seconds, url), dest, ticket)
