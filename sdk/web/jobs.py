"""Bounded in-memory scheduler for one shared inference engine.

No request text or audio is persisted. Cancellation is cooperative between
segments; the provider's current inference call is not interruptible.
"""
import io
import re
import secrets
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor

MAX_DOCUMENT = 4800
MAX_SEGMENT = 240
MAX_AUDIO = 32 * 1024 * 1024
TERMINAL = {"done", "failed", "cancelled"}

class QueueFull(Exception): pass
class NotFound(Exception): pass

def split_text(text, limit=MAX_SEGMENT):
    """Split at sentence/word boundaries, without dropping non-whitespace."""
    remaining = text.strip()
    result = []
    while len(remaining) > limit:
        part = remaining[:limit+1]
        ends = [m.end() for m in re.finditer(r"[.!?…]\s+|\n+", part) if m.end() <= limit]
        cut = ends[-1] if ends else max(part.rfind(" ", 0, limit+1), part.rfind("\t", 0, limit+1))
        if cut <= 0:
            cut = limit
        result.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        result.append(remaining)
    return result

def pcm_bytes(audio):
    with wave.open(io.BytesIO(audio), "rb") as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype()) != (1,2,48000,"NONE"):
            raise ValueError("Unexpected audio format")
        data = w.readframes(w.getnframes())
        if not data or len(data) != 2*w.getnframes():
            raise ValueError("Invalid audio frames")
        return data

def wav_bytes(pcm):
    with io.BytesIO() as dest:
        with wave.open(dest, "wb") as w:
            w.setparams((1,2,48000,0,"NONE","not compressed"))
            w.writeframes(pcm)
        return dest.getvalue()

class Scheduler:
    def __init__(self, engine, capacity=8, retention=300):
        self.engine = engine
        self.capacity, self.retention = capacity, retention
        self.lock = threading.RLock()
        self.jobs = {}
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="backbone-voice")
        self.closed = False

    def _prune(self):
        now = time.monotonic()
        for key, job in list(self.jobs.items()):
            if job["state"] in TERMINAL and now - job["updated"] > self.retention:
                del self.jobs[key]
        # Bounded storage, including completed audio.
        finished = [(job["updated"], key) for key, job in self.jobs.items() if job["state"] in TERMINAL]
        for _, key in sorted(finished)[:max(0, len(self.jobs)-self.capacity-7)]:
            del self.jobs[key]

    def submit(self, owner, text, voice):
        parts = split_text(text)
        if not parts or len(text) > MAX_DOCUMENT:
            raise ValueError("Invalid text")
        with self.lock:
            self._prune()
            if self.closed or sum(j["state"] not in TERMINAL for j in self.jobs.values()) >= self.capacity:
                raise QueueFull()
            key = secrets.token_urlsafe(18)
            job = dict(id=key, owner=owner, state="queued", total=len(parts), completed=0,
                       updated=time.monotonic(), cancel=threading.Event(), audio=None, done=threading.Event())
            self.jobs[key] = job
            self.pool.submit(self._run, job, parts, voice)
            return key

    def _run(self, job, parts, voice):
        try:
            with self.lock:
                if job["cancel"].is_set():
                    job["state"] = "cancelled"
                    return
                job["state"] = "running"
            pcm = bytearray()
            for part in parts:
                if job["cancel"].is_set():
                    break
                data = pcm_bytes(self.engine.synthesize(part, voice))
                if len(pcm)+len(data) > MAX_AUDIO:
                    raise ValueError("Audio limit exceeded")
                pcm.extend(data)
                with self.lock:
                    job["completed"] += 1
            with self.lock:
                if job["cancel"].is_set():
                    job["state"] = "cancelled"
                else:
                    job["audio"] = wav_bytes(pcm)
                    job["state"] = "done"
        except Exception:
            with self.lock:
                job["state"] = "cancelled" if job["cancel"].is_set() else "failed"
        finally:
            with self.lock:
                job["updated"] = time.monotonic()
                job["done"].set()

    def _get(self, key, owner):
        job = self.jobs.get(key)
        if job is None or job["owner"] != owner:
            raise NotFound()
        return job

    def status(self, key, owner):
        with self.lock:
            self._prune()
            job = self._get(key, owner)
            return {k:job[k] for k in ("id","state","completed","total")}

    def audio(self, key, owner):
        with self.lock:
            return self._get(key, owner)["audio"]

    def cancel(self, key, owner):
        with self.lock:
            job = self._get(key, owner)
            if job["state"] not in TERMINAL:
                job["cancel"].set()
            return self.status(key, owner)

    def discard(self, key, owner):
        with self.lock:
            job = self._get(key, owner)
            if job["state"] in TERMINAL:
                del self.jobs[key]

    def wait(self, key, owner, timeout=180):
        with self.lock:
            event = self._get(key, owner)["done"]
        return event.wait(timeout)

    def close(self):
        with self.lock:
            self.closed = True
            for job in self.jobs.values():
                if job["state"] not in TERMINAL:
                    job["cancel"].set()
        self.pool.shutdown(wait=True)
