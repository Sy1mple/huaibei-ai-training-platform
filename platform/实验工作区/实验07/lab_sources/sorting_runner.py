"""Task 5 classifier evidence for teaching product sorting.

Product classes match the actual task 3/4 CNN: circle, square, triangle.
Business rules and execution feedback live separately in task05.py.
"""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import shutil
import socket
import time

import numpy as np
from PIL import Image, ImageDraw, ImageOps
import algorithm_runner as algorithms


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(options):
    if options.get('model_path'):
        shutil.copyfile(options['model_path'], 'model.pdparams')
        history = options.get('history', [])
        source = options['source']
    else:
        algorithms.dataset(argparse.Namespace(seed=42))
        result = algorithms.train(argparse.Namespace(seed=42, device='cpu', dataset='.', epochs=6, learning_rate=.003))
        history, source = result['history'], 'trained_in_task05'
    return {'source': source, 'labels': algorithms.LABELS, 'classes': algorithms.CLASSES,
            'model_sha256': digest('model.pdparams'), 'history': history, 'assets': ['model.pdparams']}


def load_model(options):
    paddle, model = algorithms.paddle_model('cpu')
    model.set_state_dict(paddle.load(str(Path(options['model_path']))))
    model.eval()
    return paddle, model


def predict(paddle, model, image, index, actual=None, case='uploaded'):
    image.save(f'item{index:03}.png')
    small = image.copy()
    small.thumbnail((128, 128))
    mask = algorithms.foreground(small)
    boxes = algorithms.components(mask)
    resized = image.resize((32, 32), Image.Resampling.NEAREST)
    value = algorithms.foreground(resized)[None, None].astype('float32')
    start = time.perf_counter()
    with paddle.no_grad():
        scores = paddle.nn.functional.softmax(model(paddle.to_tensor(value)), axis=1).numpy()[0]
    order = scores.argsort()
    return {'index': index, 'image': f'item{index:03}.png', 'image_sha256': digest(f'item{index:03}.png'),
            'actual': actual, 'case': case, 'label': algorithms.CLASSES[int(order[-1])],
            'score': float(scores[order[-1]]), 'scores': scores.tolist(),
            'margin': float(scores[order[-1]] - scores[order[-2]]), 'foreground_ratio': float(mask.mean()),
            'components': len(boxes), 'milliseconds': (time.perf_counter() - start) * 1000}


def batch(options):
    role = options['role']
    if role not in ('validation', 'test'):
        raise ValueError('批次应为 validation 或 test。')
    paddle, model = load_model(options)
    seed = options.get('seed', 1701 if role == 'validation' else 2903)
    rng = np.random.default_rng(seed)
    examples = []
    for label in range(3):
        for _ in range(3 if role == 'validation' else 5):
            examples.append((algorithms.draw_shape(rng, label), algorithms.CLASSES[label], 'normal'))
        covered = algorithms.draw_shape(rng, label)
        ImageDraw.Draw(covered).rectangle((0, 21, 32, 32), fill=algorithms.BACKGROUND)
        examples.append((covered, algorithms.CLASSES[label], 'occluded'))
    blank = Image.new('RGB', (32, 32), algorithms.BACKGROUND)
    pair = Image.new('RGB', (64, 32), algorithms.BACKGROUND)
    pair.paste(algorithms.draw_shape(rng, 0), (0, 0))
    pair.paste(algorithms.draw_shape(rng, 1), (32, 0))
    full = Image.new('RGB', (32, 32), (40, 70, 100))
    examples += [(blank, 'unknown', 'empty'), (pair, 'unknown', 'multiple'), (full, 'unknown', 'full_frame')]
    items = [predict(paddle, model, image, index + 1, actual, case)
             for index, (image, actual, case) in enumerate(examples)]
    return {'role': role, 'seed': seed, 'source': 'generated_teaching_products', 'items': items,
            'model_sha256': digest(options['model_path']), 'device': paddle.get_device(),
            'hostname': socket.gethostname(), 'assets': [item['image'] for item in items]}


def single(options):
    raw = base64.b64decode(options['file'].split(',', 1)[1], validate=True)
    if len(raw) > 1_000_000:
        raise ValueError('图片不得超过1MB。')
    with Image.open(io.BytesIO(raw)) as original:
        if original.format not in ('PNG', 'JPEG') or original.width * original.height > 4_000_000:
            raise ValueError('请选择不超过400万像素的PNG或JPEG。')
        image = ImageOps.exif_transpose(original).convert('RGB')
    paddle, model = load_model(options)
    item = predict(paddle, model, image, 1)
    return {'source': 'uploaded_image', 'role': 'single', 'items': [item], 'device': paddle.get_device(),
            'hostname': socket.gethostname(), 'model_sha256': digest(options['model_path']), 'assets': [item['image']]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'batch', 'single'])
    parser.add_argument('--request', required=True, type=Path)
    args = parser.parse_args()
    try:
        options = json.loads(args.request.read_text(encoding='utf-8'))
        result = globals()[args.action](options)
        result.update(success=True)
        algorithms.write_json('result.json', result)
    except Exception as error:
        algorithms.write_json('result.json', {'success': False, 'error': type(error).__name__ + ': ' + str(error)})
        raise


if __name__ == '__main__':
    main()
