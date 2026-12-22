"""Optional CPU-only recall. Read pinned local assets, never a model hub or Python model code."""
from __future__ import annotations

import hashlib
from pathlib import Path

FILES = {
    "tokenizer.json": (439125, "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26"),
    "onnx/model_quantized.onnx": (24010842, "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc"),
}


def load_file(root, name):
    path = Path(root).expanduser() / name
    size, digest = FILES[name]
    if path.is_file() and path.stat().st_size == size:
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() == digest:
            return data
    raise ValueError(f"本地 BGE 文件缺失或版本不符，请核对 {name}")


def scorer(root, query):
    tokenizer = load_file(root, "tokenizer.json")
    model = load_file(root, "onnx/model_quantized.onnx")
    try:
        import numpy as np
        import onnxruntime as rt
        from tokenizers import Tokenizer
        tok = Tokenizer.from_str(tokenizer.decode("utf-8"))
        options = rt.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        session = rt.InferenceSession(model, sess_options=options, providers=["CPUExecutionProvider"])
    except Exception as exc:
        raise ValueError("本机语义模型未启动，请核对可选环境。未切换检索方式。") from exc

    def encode(text):
        try:
            ids = np.asarray([tok.encode(text).ids], dtype=np.int64)
            if ids.shape[1] > 512:
                raise ValueError("输入超过模型长度")
            hidden = session.run(["last_hidden_state"], {
                "input_ids": ids, "attention_mask": np.ones_like(ids), "token_type_ids": np.zeros_like(ids)
            })[0][0, 0]
            length = np.linalg.norm(hidden)
            if not np.isfinite(length) or not length:
                raise ValueError("模型未返回有效向量")
            return hidden / length
        except Exception as exc:
            raise ValueError("本机向量计算失败，请检查模型依赖和输入长度。未返回部分结果。") from exc

    vector = encode(query)
    return lambda text: float(encode(text) @ vector)
