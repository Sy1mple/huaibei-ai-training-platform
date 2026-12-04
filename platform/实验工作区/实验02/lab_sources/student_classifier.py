"""Score the student's preprocessed arrays with the locally trained checkpoint."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from algorithm_runner import load_model, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['evaluate'])
    parser.add_argument('--request', type=Path, required=True)
    args = parser.parse_args()
    options = json.loads(args.request.read_text(encoding='utf-8'))
    with np.load(options['inputs'], allow_pickle=False) as archive:
        data = archive['data']
        labels = archive['labels']
    if data.shape != (len(labels), 1, 32, 32) or data.dtype != np.float32:
        raise ValueError('请返回形状 N×1×32×32 的 float32 预处理结果。')
    paddle, model = load_model(SimpleNamespace(model=options['model']))
    with paddle.no_grad():
        predicted = model(paddle.to_tensor(data)).argmax(axis=1).numpy()
    write_json('result.json', {'success': True, 'count': len(labels),
                              'accuracy': float(np.mean(predicted == labels)),
                              'predicted': predicted.tolist()})


if __name__ == '__main__':
    main()
