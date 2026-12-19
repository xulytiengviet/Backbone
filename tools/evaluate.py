"""Real CPU generation smoke; never claims intelligibility or clone quality."""
import argparse
import gc
import json
import math
import sys
import time
import wave
from pathlib import Path
import numpy as np

COCO_REV = "7495899a31db08d5d8d94410de5a3ef47b5d75d3"
TEXT = "Xin chào, đây là thử nghiệm giọng đọc tiếng Việt."
VOICE = "Hải Đăng"
SEED = 2026

def run(coco, model, dest):
    engine_dir = Path(coco)/"studio/engine"
    if str(engine_dir) not in sys.path: sys.path.insert(0,str(engine_dir.resolve()))
    from turbo.runtime import OnnxV3LiteEngine
    from vieneu_utils.core_utils import strip_encoder_pad_frame
    preset = json.loads((engine_dir/"turbo/voices.json").read_text(encoding="utf8"))["presets"][VOICE]
    codes = strip_encoder_pad_frame(np.asarray(preset["codes"],dtype=np.int64))
    np.random.seed(SEED)
    start=time.monotonic()
    e=OnnxV3LiteEngine(model,threads=2)
    loaded=time.monotonic()-start
    e.babble_retries=0
    start=time.monotonic()
    audio=np.asarray(e.infer(text=TEXT,ref_codes=codes,speaker_emb=preset["speaker_emb"],max_new_frames=250)).ravel()
    elapsed=time.monotonic()-start
    sr=e.SAMPLE_RATE
    del e;gc.collect()
    if not len(audio) or not np.all(np.isfinite(audio)):
        raise ValueError("empty or nonfinite waveform")
    rms=float(np.sqrt(np.mean(audio.astype(np.float64)**2)))
    peak=float(np.max(np.abs(audio)))
    if not 0.1<=len(audio)/sr<=30 or rms<0.0001:
        raise ValueError("invalid duration or silent waveform")
    pcm=np.clip(audio,-1,1)*32767
    with wave.open(str(dest),"wb") as w:
        w.setparams((1,2,sr,0,"NONE","not compressed"))
        w.writeframes(pcm.astype("<i2").tobytes())
    return {"status":"PASS waveform smoke only","seconds":len(audio)/sr,"rms":rms,"peak":peak,
            "load_seconds":loaded,"generation_seconds":elapsed,"sample_rate_hz":sr}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("coco",type=Path)
    p.add_argument("baseline",type=Path)
    p.add_argument("ternary",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    report={"text":TEXT,"seed":SEED,"coco_revision":COCO_REV,"voice":VOICE,
         "quality":"NOT VALIDATED: no ASR CER/WER, AB/MOS, speaker similarity or native packed graph test",
         "backend":"ONNX CPU; T5 restored to FP32"}
    for label,model in [("fp32",a.baseline),("t5_reconstructed_fp32",a.ternary)]:
        try:report[label]=run(a.coco,model,a.output/(label+".wav"))
        except Exception as exc:report[label]={"status":"FAIL","error":str(exc)}
    (a.output/"audio-smoke.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if any(report[k]["status"]=="FAIL" for k in ("fp32","t5_reconstructed_fp32")):sys.exit(1)
if __name__=="__main__":main()
