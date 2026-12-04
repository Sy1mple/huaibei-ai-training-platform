"""Task 3 reproducible image algorithms. Requires numpy, Pillow and PaddlePaddle.

Run --help for the same dataset, training and evaluation entry points used by the UI.
The generated shapes and fixed-background algorithms are teaching examples.
"""
import argparse
import base64
from collections import deque
import hashlib
import io
import json
import math
import os
from pathlib import Path
import time

import numpy as np
from PIL import Image, ImageDraw


CLASSES = ['circle', 'square', 'triangle']
LABELS = ['圆形', '方形', '三角形']
BACKGROUND = (245, 247, 250)


def write_json(path, value):
    path = Path(path)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(temporary, path)


def draw_shape(rng, label, size=32):
    image = Image.new('RGB', (size, size), BACKGROUND)
    draw = ImageDraw.Draw(image)
    radius = int(rng.integers(8, 12))
    x, y = int(rng.integers(13, 19)), int(rng.integers(13, 19))
    color = tuple(int(v) for v in rng.integers(35, 180, size=3))
    box = (x - radius, y - radius, x + radius, y + radius)
    if label == 0:
        draw.ellipse(box, fill=color)
    elif label == 1:
        draw.rectangle(box, fill=color)
    else:
        draw.polygon([(x, y - radius), (x - radius, y + radius), (x + radius, y + radius)], fill=color)
    return image


def foreground(image):
    # Fixed pale background; this preprocessing is deliberately visible to students.
    pixels = np.asarray(image.convert('RGB')).astype('int16')
    return np.max(np.abs(pixels - np.array(BACKGROUND)), axis=2) > 45


def preprocess(images):
    masks = np.max(np.abs(images.astype('int16') - np.array(BACKGROUND)), axis=3) > 45
    return masks[:, None, :, :].astype('float32')


def dataset(args):
    rng = np.random.default_rng(args.seed)
    arrays = {}
    counts = {'train': 60, 'validation': 20, 'test': 20}
    previews = []
    hashes = {}
    for split, per_class in counts.items():
        images, labels = [], []
        for label in range(3):
            for index in range(per_class):
                image = draw_shape(rng, label)
                images.append(np.asarray(image))
                labels.append(label)
                if split == 'train' and index < 4:
                    previews.append(image)
        order = rng.permutation(len(labels))
        arrays[split + '_images'] = np.stack(images)[order]
        arrays[split + '_labels'] = np.array(labels, dtype='int64')[order]
        hashes[split] = hashlib.sha256(arrays[split + '_images'].tobytes()).hexdigest()
    np.savez_compressed('dataset.npz', **arrays)
    grid = Image.new('RGB', (4 * 96, 3 * 96), 'white')
    for index, image in enumerate(previews):
        grid.paste(image.resize((88, 88), Image.Resampling.NEAREST), ((index % 4) * 96 + 4, (index // 4) * 96 + 4))
    grid.save('dataset.png')
    return {'kind': 'dataset', 'seed': args.seed, 'classes': CLASSES, 'labels': LABELS,
            'counts': {key: value * 3 for key, value in counts.items()}, 'per_class': counts,
            'image_size': [32, 32, 3], 'sha256': hashlib.sha256(Path('dataset.npz').read_bytes()).hexdigest(),
            'split_hashes': hashes, 'source': 'generated_teaching_shapes', 'assets': ['dataset.png']}


def paddle_model(device='cpu'):
    import paddle
    if device == 'gpu' and (not paddle.is_compiled_with_cuda() or paddle.device.cuda.device_count() == 0):
        raise ValueError('GPU 不可用。请选 CPU，或在 Jetson 配置支持 GPU 的 PaddlePaddle。')
    paddle.set_device(device)
    model = paddle.nn.Sequential(
        paddle.nn.Conv2D(1, 8, 3, padding=1), paddle.nn.ReLU(), paddle.nn.MaxPool2D(2),
        paddle.nn.Conv2D(8, 16, 3, padding=1), paddle.nn.ReLU(), paddle.nn.MaxPool2D(2),
        paddle.nn.Flatten(), paddle.nn.Linear(16 * 8 * 8, 32), paddle.nn.ReLU(),
        paddle.nn.Linear(32, 3))
    return paddle, model


def accuracy(paddle, model, x, y):
    model.eval()
    with paddle.no_grad():
        logits = model(paddle.to_tensor(x))
        predicted = logits.argmax(axis=1).numpy()
    return float(np.mean(predicted == y))


def train(args):
    paddle, model = paddle_model(args.device)
    paddle.seed(args.seed)
    # Recreate after seeding so checkpoint initialization is reproducible.
    paddle, model = paddle_model(args.device)
    values = np.load(Path(args.dataset) / 'dataset.npz', allow_pickle=False)
    x, y = preprocess(values['train_images']), values['train_labels']
    vx, vy = preprocess(values['validation_images']), values['validation_labels']
    optimizer = paddle.optimizer.Adam(learning_rate=args.learning_rate, parameters=model.parameters())
    loss_function = paddle.nn.CrossEntropyLoss()
    rng = np.random.default_rng(args.seed)
    history = []
    started = time.perf_counter()
    for epoch in range(args.epochs):
        model.train()
        order = rng.permutation(len(y))
        loss_sum = 0.0
        for start in range(0, len(y), 30):
            indexes = order[start:start + 30]
            logits = model(paddle.to_tensor(x[indexes]))
            loss = loss_function(logits, paddle.to_tensor(y[indexes]))
            loss.backward()
            optimizer.step()
            optimizer.clear_grad()
            loss_sum += float(loss.numpy().item()) * len(indexes)
        entry = {'epoch': epoch + 1, 'loss': loss_sum / len(y),
                 'train_accuracy': accuracy(paddle, model, x, y),
                 'validation_accuracy': accuracy(paddle, model, vx, vy)}
        history.append(entry)
        print(json.dumps(entry), flush=True)
        write_json('progress.json', {'epoch': epoch + 1, 'epochs': args.epochs, 'history': history})
    paddle.save(model.state_dict(), 'model.pdparams')
    return {'kind': 'train', 'history': history, 'epochs': args.epochs, 'learning_rate': args.learning_rate,
            'seed': args.seed, 'batch_size': 30, 'device': paddle.get_device(), 'paddle_version': paddle.__version__,
            'seconds': time.perf_counter() - started,
            'model_sha256': hashlib.sha256(Path('model.pdparams').read_bytes()).hexdigest(),
            'architecture': 'Conv(1,8,3) → ReLU → Pool → Conv(8,16,3) → ReLU → Pool → Flatten → Linear(1024,32) → ReLU → Linear(32,3)',
            'preprocessing': '固定浅色背景前景二值化，输入 [N,1,32,32]', 'assets': ['model.pdparams']}


def load_model(args):
    paddle, model = paddle_model('cpu')
    # Only load a locally trained checkpoint selected by the server, never uploads.
    model.set_state_dict(paddle.load(str(Path(args.model) / 'model.pdparams')))
    model.eval()
    return paddle, model


def evaluate(args):
    paddle, model = load_model(args)
    values = np.load(Path(args.dataset) / 'dataset.npz', allow_pickle=False)
    images, labels = values['test_images'], values['test_labels']
    with paddle.no_grad():
        scores = paddle.nn.functional.softmax(model(paddle.to_tensor(preprocess(images))), axis=1).numpy()
    predicted = scores.argmax(axis=1)
    matrix = np.zeros((3, 3), dtype='int64')
    for actual, guess in zip(labels, predicted):
        matrix[int(actual), int(guess)] += 1
    per_class = []
    for i, name in enumerate(LABELS):
        tp = int(matrix[i, i])
        per_class.append({'label': name, 'precision': tp / max(1, int(matrix[:, i].sum())),
                          'recall': tp / max(1, int(matrix[i].sum())), 'support': int(matrix[i].sum())})
    # Show errors first, then successful samples. The selected indices remain auditable.
    indexes = list(np.flatnonzero(predicted != labels)) + list(np.flatnonzero(predicted == labels))
    preview = Image.new('RGB', (6 * 72, 2 * 72), 'white')
    examples = []
    for position, index in enumerate(indexes[:12]):
        image = Image.fromarray(images[index]).resize((64, 64), Image.Resampling.NEAREST)
        preview.paste(image, ((position % 6) * 72 + 4, (position // 6) * 72 + 4))
        examples.append({'index': int(index), 'actual': LABELS[int(labels[index])],
                         'predicted': LABELS[int(predicted[index])], 'score': float(scores[index].max())})
    preview.save('test.png')
    return {'kind': 'evaluate', 'count': len(labels), 'accuracy': float(np.mean(predicted == labels)),
            'confusion_matrix': matrix.tolist(), 'per_class': per_class, 'examples': examples,
            'device': paddle.get_device(), 'assets': ['test.png']}


def read_upload(path):
    payload = json.loads(Path(path).read_text(encoding='utf-8'))
    value = payload.get('image', '')
    if not isinstance(value, str) or ',' not in value:
        raise ValueError('请选择 PNG 或 JPEG 图像。')
    content = base64.b64decode(value.split(',', 1)[1], validate=True)
    with Image.open(io.BytesIO(content)) as image:
        if image.format not in ('PNG', 'JPEG') or image.width * image.height > 4_000_000:
            raise ValueError('请选择不超过 400 万像素的 PNG 或 JPEG 图像。')
        return image.convert('RGB')


def infer(args):
    paddle, model = load_model(args)
    if args.upload:
        image = read_upload(args.upload)
        actual = None
        source = 'uploaded_image'
    else:
        rng = np.random.default_rng(args.seed)
        label = int(rng.integers(0, 3))
        image = draw_shape(rng, label)
        actual = LABELS[label]
        source = 'new_generated_sample'
    image.save('input.png')
    resized = image.resize((32, 32), Image.Resampling.NEAREST)
    mask = foreground(resized)
    Image.fromarray(mask.astype('uint8') * 255).save('input-mask.png')
    started = time.perf_counter()
    with paddle.no_grad():
        logits = model(paddle.to_tensor(mask[None, None].astype('float32')))
        scores = paddle.nn.functional.softmax(logits, axis=1).numpy()[0]
    elapsed = (time.perf_counter() - started) * 1000
    label = int(scores.argmax())
    return {'kind': 'infer', 'predicted': LABELS[label], 'scores': scores.tolist(), 'actual': actual,
            'source': source, 'milliseconds': elapsed, 'device': paddle.get_device(),
            'foreground_ratio': float(mask.mean()), 'assets': ['input.png', 'input-mask.png']}


def components(mask):
    height, width = mask.shape
    visited = np.zeros_like(mask, dtype=bool)
    boxes = []
    for y, x in zip(*np.nonzero(mask)):
        if visited[y, x]:
            continue
        queue = deque([(int(y), int(x))])
        visited[y, x] = True
        pixels = []
        while queue:
            row, col = queue.popleft()
            pixels.append((row, col))
            for nr, nc in ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)):
                if 0 <= nr < height and 0 <= nc < width and mask[nr, nc] and not visited[nr, nc]:
                    visited[nr, nc] = True
                    queue.append((nr, nc))
        if len(pixels) >= 10:
            rows, cols = zip(*pixels)
            boxes.append([min(cols), min(rows), max(cols) + 1, max(rows) + 1])
    return boxes


def compare(args):
    rng = np.random.default_rng(args.seed)
    scene = Image.new('RGB', (192, 64), BACKGROUND)
    truth = np.zeros((64, 192), dtype=bool)
    for label in range(3):
        image = draw_shape(rng, label)
        x, y = label * 64 + 16, 16
        scene.paste(image, (x, y))
        # Ground-truth masks from a white rendering of the known geometry.
        shape_mask = np.any(np.asarray(image) != np.array(BACKGROUND), axis=2)
        truth[y:y + 32, x:x + 32] = shape_mask
    mask = foreground(scene)
    boxes = components(mask)
    scene.save('scene.png')
    detection = scene.copy()
    draw = ImageDraw.Draw(detection)
    for index, (x1, y1, x2, y2) in enumerate(boxes):
        draw.rectangle((x1, y1, x2 - 1, y2 - 1), outline=(35, 93, 220), width=2)
        draw.text((x1, max(0, y1 - 12)), str(index + 1), fill=(35, 93, 220))
    detection.save('detection.png')
    Image.fromarray(mask.astype('uint8') * 255).save('mask.png')
    intersection = int(np.logical_and(mask, truth).sum())
    union = int(np.logical_or(mask, truth).sum())
    return {'kind': 'compare', 'boxes': boxes, 'object_count': len(boxes), 'expected_count': 3,
            'mask_iou': intersection / max(1, union), 'foreground_pixels': int(mask.sum()),
            'method': '固定背景阈值分割 + 四连通域目标定位',
            'scope': '仅用于本教学数据的固定浅色背景，目标需相互分离；不提供通用目标检测或语义分割模型。',
            'assets': ['scene.png', 'detection.png', 'mask.png']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['dataset', 'train', 'evaluate', 'infer', 'compare'])
    parser.add_argument('--dataset')
    parser.add_argument('--model')
    parser.add_argument('--upload')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--epochs', type=int, default=10)
    parser.add_argument('--learning-rate', type=float, default=0.003)
    parser.add_argument('--device', choices=['cpu', 'gpu'], default='cpu')
    args = parser.parse_args()
    if not 1 <= args.epochs <= 30 or not math.isfinite(args.learning_rate) or not 0.0001 <= args.learning_rate <= 0.03:
        parser.error('epochs 应为 1–30，learning-rate 应为 0.0001–0.03。')
    try:
        result = globals()[args.action](args)
        write_json('result.json', {'success': True, **result})
    except Exception as error:
        write_json('result.json', {'success': False, 'error': type(error).__name__ + ': ' + str(error)})
        raise


if __name__ == '__main__':
    main()
