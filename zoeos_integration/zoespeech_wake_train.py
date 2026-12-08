"""Offline baseline training for the custom Zoe wake-word classifier.

Input manifest CSV: path,label,split,group,consent
Paths are relative to the manifest. group is a pseudonymous speaker/source
identifier, shared across all derived recordings; split is train or test.
No audio, model or report is uploaded.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import wave


RATE = 16000
FRAME = 1280


def manifest(path):
    path = Path(path).resolve()
    rows, groups, hashes = [], {}, set()
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if not {"path", "label", "split", "group", "consent"} <= set(reader.fieldnames or []):
            raise ValueError("manifest_columns_missing")
        for row in reader:
            audio = (path.parent / row["path"]).resolve()
            label, split, group = row["label"], row["split"], row["group"].strip()
            if label not in {"positive", "negative"} or split not in {"train", "test"} or not group or row["consent"] != "yes":
                raise ValueError("invalid_or_unconsented_row")
            if groups.setdefault(group, split) != split:
                raise ValueError("source_group_leakage")
            if not audio.is_file() or audio.stat().st_size > RATE*2*300+4096:
                raise ValueError("invalid_audio_file")
            digest = hashlib.sha256(audio.read_bytes()).hexdigest()
            if digest in hashes:
                raise ValueError("duplicate_audio")
            hashes.add(digest)
            rows.append((audio, label, split, group))
    for split in ("train", "test"):
        for label in ("positive", "negative"):
            if not any(r[1:3] == (label, split) for r in rows):
                raise ValueError("missing_split_class")
    return rows


def read_pcm(path):
    import numpy as np
    with wave.open(str(path), "rb") as source:
        n = source.getnframes()
        if (source.getframerate(), source.getnchannels(), source.getsampwidth()) != (RATE, 1, 2):
            raise ValueError("expected_16k_mono_pcm16")
        if not RATE//2 <= n <= RATE*300:
            raise ValueError("invalid_duration")
        data = source.readframes(n)
        if len(data) != n*2:
            raise ValueError("truncated_wav")
    return np.frombuffer(data, dtype="<i2").astype(np.int16, copy=False)


def frontend(directory):
    from openwakeword.utils import AudioFeatures
    return AudioFeatures(melspec_model_path=str(directory/"melspectrogram.onnx"),
                         embedding_model_path=str(directory/"embedding_model.onnx"),
                         inference_framework="onnx", device="cpu", ncpu=1)


def features(rows, directory):
    import numpy as np
    model = frontend(directory)
    rng = np.random.default_rng(42)
    np.random.seed(42)
    x, y = [], []
    for path, label, split, _group in rows:
        if split != "train":
            continue
        pcm = read_pcm(path)
        # Positive clips must be tightly trimmed to the actual phrase, not arbitrary conversation.
        if label == "positive" and len(pcm) > RATE*2:
            raise ValueError("trim_positive_to_two_seconds")
        chunks = [pcm] if label == "positive" else [
            pcm[i:i+RATE*2] for i in range(0, len(pcm), RATE*2) if len(pcm[i:i+RATE*2]) >= RATE//2]
        for chunk in chunks:
            for variant in range(3):
                # Vary trailing context by 0/80/160 ms so successive frames
                # can score positively rather than just one fixed endpoint.
                trailing = variant * FRAME if label == "positive" else 0
                padded = np.zeros(RATE*2 + 2*FRAME, dtype=np.float32)
                end = len(padded) - trailing
                padded[end-len(chunk):end] = chunk
                if variant:
                    padded *= rng.uniform(.65, 1.15)
                    padded += rng.normal(0, 80 if variant == 1 else 250, padded.size)
                audio = np.clip(padded, -32768, 32767).astype(np.int16)
                # Use the identical streaming feature path as the live model.
                model.reset()
                context = np.concatenate([np.zeros(RATE*2,dtype=np.int16),audio])
                for offset in range(0,len(context),FRAME):
                    model(context[offset:offset+FRAME])
                result = model.get_features(16)
                if result.shape != (1,16,96):
                    raise ValueError("unexpected_frontend_shape")
                vector = result[0].astype(np.float32)
                if not np.isfinite(vector).all():
                    raise ValueError("invalid_features")
                x.append(vector)
                y.append(int(label == "positive"))
    return np.stack(x), np.asarray(y)


def export(x, y, output):
    """Train a simple regularised baseline; not a claim of production accuracy."""
    import numpy as np
    import onnx
    from onnx import helper, TensorProto, numpy_helper
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    flat = x.reshape(len(x), -1)
    scaler = StandardScaler().fit(flat)
    classifier = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)
    classifier.fit(scaler.transform(flat), y)
    # Fold feature normalisation into the affine layer.
    weights = (classifier.coef_[0] / scaler.scale_).astype(np.float32)
    bias = np.asarray([classifier.intercept_[0] - np.dot(scaler.mean_, weights)], dtype=np.float32)
    graph = helper.make_graph([
        helper.make_node("Flatten", ["input"], ["flat"], axis=1),
        helper.make_node("Gemm", ["flat", "W", "b"], ["logit"]),
        helper.make_node("Sigmoid", ["logit"], ["score"]),
    ], "hey_zoe", [helper.make_tensor_value_info("input", TensorProto.FLOAT, [1,16,96])],
        [helper.make_tensor_value_info("score", TensorProto.FLOAT, [1,1])],
        [numpy_helper.from_array(weights.reshape(-1,1), "W"), numpy_helper.from_array(bias, "b")])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)], ir_version=8)
    onnx.checker.check_model(model)
    # Verify classifier export parity, before writing the candidate.
    import onnxruntime as ort
    session = ort.InferenceSession(model.SerializeToString(), providers=["CPUExecutionProvider"])
    for row in x[:min(32,len(x))]:
        actual = session.run(None, {"input":row[None,:,:]})[0][0,0]
        expected = classifier.predict_proba(scaler.transform(row.reshape(1,-1)))[0,1]
        if abs(actual-expected) > 1e-4:
            raise ValueError("onnx_export_parity_failed")
    onnx.save(model, str(output))


def evaluate(rows, directory, candidate, thresholds=(.5,.65,.8,.9)):
    import time
    import numpy as np
    from openwakeword.model import Model
    from zoeos_integration.zoespeech_keyword import Gate
    model = Model(wakeword_models=[str(candidate)], inference_framework="onnx",
                  melspec_model_path=str(directory/"melspectrogram.onnx"),
                  embedding_model_path=str(directory/"embedding_model.onnx"))
    np.random.seed(42)
    scores = {str(t): {"tp":0,"fn":0,"fp":0,"tn":0} for t in thresholds}
    seconds, inference = 0., 0.
    for path,label,split,_group in rows:
        if split != "test":
            continue
        model.reset()
        pcm = read_pcm(path)
        # Simulate armed microphone with a warm-up period and trailing silence.
        pcm = np.concatenate([np.zeros(RATE*2,dtype=np.int16),pcm,np.zeros(RATE//2,dtype=np.int16)])
        gates = {str(t):Gate(t) for t in thresholds}
        begin = time.perf_counter()
        for i in range(0,len(pcm),FRAME):
            frame = pcm[i:i+FRAME]
            if len(frame)<FRAME:
                frame=np.pad(frame,(0,FRAME-len(frame)))
            prediction=model.predict(frame)
            score=float(prediction["hey_zoe"])
            for gate in gates.values():
                gate.push(score)
        inference += time.perf_counter()-begin
        seconds += len(pcm)/RATE
        for t,gate in gates.items():
            key=("tp" if gate.fired else "fn") if label=="positive" else ("fp" if gate.fired else "tn")
            scores[t][key]+=1
    for result in scores.values():
        result["false_reject_fraction"]=result["fn"]/(result["fn"]+result["tp"])
        result["false_activation_clip_fraction"]=result["fp"]/(result["fp"]+result["tn"])
    return {"thresholds":scores,"audio_seconds":seconds,"inference_seconds":inference,
            "real_time_factor":inference/seconds,"production_validated":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",required=True,type=Path)
    p.add_argument("--frontend",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path,help="New candidate directory, not live model directory")
    args=p.parse_args()
    rows=manifest(args.manifest)
    args.output.mkdir(parents=True,exist_ok=False)
    candidate=args.output/"hey_zoe.onnx"
    x,y=features(rows,args.frontend)
    export(x,y,candidate)
    report=evaluate(rows,args.frontend,candidate)
    report["training_examples"]=len(y)
    report["candidate_sha256"]=hashlib.sha256(candidate.read_bytes()).hexdigest()
    (args.output/"evaluation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
