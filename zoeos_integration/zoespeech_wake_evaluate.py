"""Offline candidate-only evaluation of consented, annotated continuous audio."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time
import wave

RATE=16000
HOP=320


def match(detections,events,duration):
    hit=set()
    delays=[]
    false=0
    for end in detections:
        options=[i for i,(start,stop) in enumerate(events) if i not in hit and start<=end<=stop+1.]
        if options:
            index=min(options,key=lambda i:abs(end-events[i][1]))
            hit.add(index)
            delays.append((end-events[index][1])*1000)
        else:
            false+=1
    return {"tp":len(hit),"fn":len(events)-len(hit),"false_activations":false,
            "positive_events":len(events),"duration_seconds":duration,
            "end_relative_delays_ms":delays}


def read_stream(root,row):
    import numpy as np
    if row.get("consent")!="yes" or row.get("split")!="test" or not row.get("group"):
        raise ValueError("independent_consented_test_required")
    path=(root/row["path"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("invalid_stream_path")
    with wave.open(str(path),"rb") as source:
        n=source.getnframes()
        if (source.getframerate(),source.getnchannels(),source.getsampwidth())!=(RATE,1,2) or not RATE<=n<=RATE*1800:
            raise ValueError("expected_16k_mono_pcm16_1_to_1800_seconds")
        pcm=source.readframes(n)
        if len(pcm)!=n*2:
            raise ValueError("truncated_wav")
    duration=n/RATE
    events=[]
    previous=0.
    for start,end in row["events"]:
        if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (start,end)) or not previous<=start<end<=duration:
            raise ValueError("invalid_or_overlapping_events")
        events.append((start,end))
        previous=end
    return np.frombuffer(pcm,dtype="<i2").astype(float)/32768.,events,hashlib.sha256(pcm).hexdigest()


def detect(audio,score,threshold):
    import numpy as np
    from zoeos_integration.zoespeech_mfcc_features import feature
    start=None
    above=quiet=0
    noise=.005
    detections=[]
    for i in range(0,len(audio)-HOP+1,HOP):
        rms=float(np.sqrt(np.mean(audio[i:i+HOP]**2)))
        if start is None:
            voice=rms>max(.017,noise*2.8)
            above=above+1 if voice else 0
            if not voice:
                noise=.99*noise+.01*rms
            if above>=2:
                start=max(0,i-4*HOP)
                quiet=0
        else:
            quiet=quiet+1 if rms<max(.014,noise*2.1) else 0
            if quiet>=13 or i+HOP-start>=RATE*3:
                finish=i+HOP
                if finish-start>=RATE*.25:
                    value=float(score(feature(audio[start:finish])))
                    if not math.isfinite(value) or not 0<=value<=1:
                        raise ValueError("invalid_score")
                    if value>=threshold:
                        detections.append(finish/RATE)
                start=None
                above=quiet=0
    return detections


def evaluator(model,kind,engine):
    import numpy as np
    if engine=="ort":
        import onnxruntime as ort
        net=ort.InferenceSession(str(model),providers=["CPUExecutionProvider"])
        name=net.get_inputs()[0].name
        run=lambda vector:net.run(None,{name:vector})[0]
    else:
        import cv2
        net=cv2.dnn.readNetFromONNX(str(model))
        def run(vector):
            net.setInput(vector)
            return net.forward()
    def score(features):
        vector=np.asarray(features,dtype=np.float32)
        vector=vector[:377].reshape(1,13,1,29) if kind=="temporal" else vector.reshape(1,385)
        return float(run(vector).item())
    return score


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",required=True,type=Path)
    p.add_argument("--training-manifest",required=True,type=Path)
    p.add_argument("--model",required=True,type=Path)
    p.add_argument("--kind",required=True,choices=["mfcc","temporal"])
    p.add_argument("--engine",choices=["ort","opencv"],default="ort")
    p.add_argument("--threshold",required=True,type=float)
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    if not 0<=args.threshold<=1:
        p.error("invalid threshold")
    import csv
    groups=set()
    training_hashes=set()
    with args.training_manifest.open(newline="",encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["split"]!="train":
                continue
            groups.add(row["group"])
            path=(args.training_manifest.resolve().parent/row["path"]).resolve()
            with wave.open(str(path),"rb") as source:
                n=source.getnframes()
                if (source.getframerate(),source.getnchannels(),source.getsampwidth())!=(RATE,1,2) or not 0<n<=RATE*300:
                    raise ValueError("invalid_training_audio")
                data=source.readframes(n)
                if len(data)!=n*2:
                    raise ValueError("truncated_training_audio")
            training_hashes.add(hashlib.sha256(data).hexdigest())
    if not groups:
        p.error("training manifest has no training sources")
    root=args.manifest.resolve().parent
    rows=json.loads(args.manifest.read_text(encoding="utf-8"))
    if not isinstance(rows,list) or not rows:
        p.error("empty test manifest")
    score=evaluator(args.model,args.kind,args.engine)
    results=[]
    seen=set()
    elapsed=0.
    for row in rows:
        if row["group"] in groups:
            raise ValueError("source_group_leakage")
        audio,events,digest=read_stream(root,row)
        if digest in training_hashes:
            raise ValueError("training_audio_leakage")
        if digest in seen:
            raise ValueError("duplicate_stream")
        seen.add(digest)
        begin=time.perf_counter()
        hits=detect(audio,score,args.threshold)
        elapsed+=time.perf_counter()-begin
        results.append(match(hits,events,len(audio)/RATE))
    import numpy as np
    report={key:sum(r[key] for r in results) for key in ("tp","fn","false_activations","positive_events","duration_seconds")}
    report["recall"]=report["tp"]/report["positive_events"] if report["positive_events"] else None
    report["false_activations_per_hour"]=report["false_activations"]*3600/report["duration_seconds"]
    delays=[d for r in results for d in r["end_relative_delays_ms"]]
    report["median_end_relative_delay_ms"]=float(np.median(delays)) if delays else None
    report["real_time_factor"]=elapsed/report["duration_seconds"]
    report.update(model_sha256=hashlib.sha256(args.model.read_bytes()).hexdigest(),engine=args.engine,
                  threshold=args.threshold,stream_count=len(results),candidate_only=True,production_validated=False)
    with args.output.open("x",encoding="utf-8") as handle:
        json.dump(report,handle,indent=2,allow_nan=False)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
