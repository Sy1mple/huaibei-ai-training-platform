"""Product inspection with a reference image and a supervised pixel classifier."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path

# This small model runs faster without a BLAS thread pool.
os.environ['OPENBLAS_NUM_THREADS'] = '1'
import numpy as np
from PIL import Image, ImageDraw


SIZE = (192, 128)
DEMO_ROI = [24, 27, 168, 101]


def uploaded(value, formats=('PNG', 'JPEG')):
    raw = base64.b64decode(value.split(',', 1)[1], validate=True)
    if len(raw) > 700_000:
        raise ValueError('每张图片须在 700 KB 以内。')
    with Image.open(io.BytesIO(raw)) as image:
        if image.format not in formats or not (16 <= image.width and 16 <= image.height
                                               and image.width * image.height <= 1_000_000):
            raise ValueError('请检查图片格式和尺寸（至少 16×16，最多 100 万像素）。')
        return image.convert('RGB')


def reference_image():
    rng = np.random.default_rng(24)
    array = np.full((SIZE[1], SIZE[0], 3), [40, 48, 60], dtype=np.float32)
    x = np.arange(152)
    y = np.arange(80)[:, None]
    brushed = (156 + (y - 40) * .21 + np.sin(y * 1.7) * 2.2 + np.sin(x / 37) * 7
               + rng.normal(0, 1.3, (80, 152)))
    array[24:104, 20:172] = brushed[:, :, None] + [0, 6, 13]
    image = Image.fromarray(array.clip(0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 24, 171, 103), outline=(203, 211, 219), width=2)
    for start in (29, 150):
        draw.ellipse((start, 36, start + 13, 49), fill=(64, 72, 82), outline=(218, 227, 236), width=2)
    return image


def demo_sample(reference, case, rng):
    source = np.asarray(reference).astype(np.int16)
    truth = Image.new('L', reference.size)
    draw = ImageDraw.Draw(truth)
    x, y = int(rng.integers(51, 115)), int(rng.integers(52, 71))
    change = np.zeros(3)
    if case in ('scratch', 'fine'):
        draw.line((x, y, x + int(rng.integers(18, 35)), y + 12), fill=255,
                  width=1 if case == 'fine' else 3)
        change[:] = -int(rng.integers(23, 32)) if case == 'fine' else -int(rng.integers(49, 91))
    elif case == 'stain':
        draw.ellipse((x, y, x + 18, y + 11), fill=255)
        change[:] = [19, -30, -48]
    elif case == 'chip':
        draw.polygon([(x, 99), (x + 15, 99), (x + 9, 88), (x + 4, 92)], fill=255)
        change[:] = -90
    mask = np.asarray(truth) > 0
    if case == 'shift':
        source = np.roll(source, 4, axis=1)
    light = int(rng.integers(27, 38)) if case == 'light' else int(rng.integers(-8, 9))
    values = source + rng.integers(-3, 4, source.shape) + light
    values = values.astype(np.float32)
    values[mask] += change
    return Image.fromarray(values.clip(0, 255).astype(np.uint8)), mask


def region(size, percentages):
    width, height = size
    if percentages is None:
        return np.ones((height, width), dtype=bool)
    left, top, right, bottom = percentages
    x0, y0 = width * left // 100, height * top // 100
    x1, y1 = (width * right + 99) // 100, (height * bottom + 99) // 100
    mask = np.zeros((height, width), dtype=bool)
    mask[y0:y1, x0:x1] = True
    return mask


def demo_region():
    x0, y0, x1, y1 = DEMO_ROI
    mask = np.zeros((SIZE[1], SIZE[0]), dtype=bool)
    mask[y0:y1, x0:x1] = True
    return mask


def features(reference, sample, roi):
    delta = np.asarray(sample, dtype=np.float32) - np.asarray(reference, dtype=np.float32)
    raw = np.max(np.abs(delta), axis=2)
    # Estimate shared exposure change from the median RGB residual inside the region.
    median = np.median(delta[roi], axis=0)
    adjusted = np.abs(delta - median)
    vector = np.concatenate((adjusted, adjusted.mean(axis=2, keepdims=True),
                             adjusted.max(axis=2, keepdims=True)), axis=2) / 64
    return raw, vector, median.tolist()


def sigmoid(values):
    return 1 / (1 + np.exp(-np.clip(values, -40, 40)))


def train(_options):
    reference = reference_image()
    roi = demo_region()
    rng = np.random.default_rng(601)
    xs, ys = [], []
    cases = ['scratch', 'fine', 'stain', 'chip'] * 6 + ['ok', 'light'] * 4
    for case in cases:
        sample, truth = demo_sample(reference, case, rng)
        _, vector, _ = features(reference, sample, roi)
        positives = vector[truth & roi]
        negatives = vector[~truth & roi]
        count = min(320, len(positives))
        xs.extend((positives[rng.choice(len(positives), count, replace=False)],
                   negatives[rng.choice(len(negatives), 600, replace=False)]))
        ys.extend((np.ones(count), np.zeros(600)))
    x = np.concatenate(xs).astype(np.float64)
    y = np.concatenate(ys)
    weight = np.where(y == 1, .5 / y.mean(), .5 / (1 - y.mean()))
    coef = np.zeros(x.shape[1])
    bias = 0.
    history = []
    for epoch in range(180):
        logits = x @ coef + bias
        predicted = sigmoid(logits)
        residual = (predicted - y) * weight
        coef -= .65 * ((x.T @ residual) / len(x) + .0002 * coef)
        bias -= .65 * residual.mean()
        if epoch in (0, 59, 119, 179):
            loss = np.mean(weight * (np.logaddexp(0, logits) - y * logits))
            history.append({'epoch': epoch + 1, 'loss': float(loss)})
    model = {'algorithm': 'logistic_pixel_classifier', 'features': ['abs_r', 'abs_g', 'abs_b', 'mean', 'max'],
             'coefficients': coef.tolist(), 'bias': float(bias), 'pixel_cutoff': .5,
             'seed': 601, 'training_images': len(cases), 'sampled_pixels': len(x), 'loss': history}
    Path('pixel_model.json').write_text(json.dumps(model, indent=2), encoding='utf-8')
    return {**model, 'sha256': sha('pixel_model.json'), 'assets': ['pixel_model.json']}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def create_reference(options):
    demo = options['source'] == 'demo'
    image = reference_image() if demo else uploaded(options['file'])
    image.save('reference.png')
    return {'width': image.width, 'height': image.height, 'source': options['source'],
            'sha256': sha('reference.png'), 'assets': ['reference.png']}


def write_mask(image, mask, prefix):
    mask_file = f'{prefix}-mask.png'
    overlay = f'{prefix}-overlay.png'
    Image.fromarray(mask.astype(np.uint8) * 255).save(mask_file)
    rgb = np.asarray(image).copy()
    rgb[mask] = np.rint(rgb[mask] * .35 + np.array([246, 70, 50]) * .65).astype(np.uint8)
    preview = Image.fromarray(rgb)
    y, x = np.nonzero(mask)
    bbox = [int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1] if len(x) else None
    if bbox:
        x0, y0, x1, y1 = bbox
        ImageDraw.Draw(preview).rectangle((x0, y0, x1 - 1, y1 - 1), outline=(255, 135, 94))
    preview.save(overlay)
    return mask_file, overlay, bbox


def evaluate(image, mask, roi, truth, config, prefix):
    changed = int(mask.sum())
    pixels = int(roi.sum())
    mask_file, overlay, bbox = write_mask(image, mask, prefix)
    iou = None
    if truth is not None:
        union = np.count_nonzero(mask | truth)
        if union:
            iou = float(np.count_nonzero(mask & truth) / union)
    return {'decision': 'NG' if changed / pixels * 100 >= config['area_percent'] else 'OK',
            'changed_pixels': changed, 'roi_pixels': pixels, 'changed_ratio': changed / pixels,
            'bbox': bbox, 'mask': mask_file, 'overlay': overlay, 'iou': iou}


def detect(reference, sample, roi, config, model, truth, case, label, key):
    original = f'{key}.png'
    sample.save(original)
    raw, vector, median = features(reference, sample, roi)
    methods = {'difference': evaluate(sample, (raw >= config['pixel_delta']) & roi,
                                       roi, truth, config, key + '-diff')}
    if model:
        probabilities = sigmoid(vector @ np.asarray(model['coefficients'], dtype=np.float32) + model['bias'])
        methods['segmentation'] = evaluate(sample, (probabilities >= model['pixel_cutoff']) & roi,
                                           roi, truth, config, key + '-seg')
    truth_file = None
    if truth is not None:
        truth_file = key + '-truth.png'
        Image.fromarray(truth.astype(np.uint8) * 255).save(truth_file)
    return {'key': key, 'case': case, 'label': label, 'image': original, 'truth': truth_file,
            'image_sha256': sha(original), 'truth_pixels': int(truth.sum()) if truth is not None else None,
            'median_rgb_change': median, 'methods': methods}


def run_inspection(options):
    config = options['config']
    job = options['action']
    with Image.open(options['reference_path']) as stored:
        reference = stored.convert('RGB')
    roi = demo_region() if options['reference_source'] == 'demo' and config['roi'] is None else region(reference.size, config['roi'])
    roi_file = 'roi.png'
    Image.fromarray(roi.astype(np.uint8) * 255).save(roi_file)
    model = json.loads(Path(options['model_path']).read_text(encoding='utf-8')) if options.get('model_path') else None
    if job == 'sample':
        sample = uploaded(options['file'])
        if sample.size != reference.size:
            raise ValueError(f'待测图尺寸须与参考图一致（{reference.width}×{reference.height}）。')
        truth = None
        if options.get('mask'):
            truth_image = uploaded(options['mask'], ('PNG',))
            if truth_image.size != reference.size:
                raise ValueError('人工掩码须与参考图尺寸一致。')
            full_mask = np.asarray(truth_image.convert('L')) >= 128
            truth = full_mask & roi
            if options['label'] == 'OK' and full_mask.any():
                raise ValueError('标为 OK 的样本应使用全黑掩码，或省略掩码。')
            if options['label'] == 'NG' and not truth.any():
                raise ValueError('标为 NG 的人工掩码在当前 ROI 内须含缺陷像素。')
        samples = [(sample, truth, options['sample_id'], options['label'])]
    else:
        cases, seed = {
            'baseline': (['ok', 'scratch', 'chip'], 602),
            'stress': (['ok', 'light', 'shift', 'fine', 'stain'], 603),
            'test': (['ok', 'ok', 'light', 'shift', 'ok', 'ok',
                      'scratch', 'scratch', 'fine', 'fine', 'stain', 'chip'], 604),
        }[job]
        rng = np.random.default_rng(seed)
        samples = []
        for case in cases:
            sample, truth = demo_sample(reference, case, rng)
            label = 'OK' if case in ('ok', 'light', 'shift') else 'NG'
            samples.append((sample, truth & roi, case, label))
    rows, assets = [], [roi_file]
    for index, (sample, truth, case, label) in enumerate(samples, 1):
        row = detect(reference, sample, roi, config, model, truth, case, label, f'sample-{index:02}')
        rows.append(row)
        assets += [row['image']]
        if row['truth']:
            assets.append(row['truth'])
        for method in row['methods'].values():
            assets.extend((method['mask'], method['overlay']))
    return {'rows': rows, 'roi': roi_file, 'assets': assets}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['reference', 'model', 'baseline', 'stress', 'test', 'sample'])
    parser.add_argument('--request', type=Path)
    args = parser.parse_args()
    options = json.loads(args.request.read_text(encoding='utf-8')) if args.request else {'source': 'demo'}
    options['action'] = args.action
    try:
        if args.action == 'reference':
            result = create_reference(options)
        elif args.action == 'model':
            result = train(options)
        else:
            result = run_inspection(options)
        result['success'] = True
    except Exception as error:
        result = {'success': False, 'error': str(error)}
        Path('result.json').write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
        raise
    Path('result.json').write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding='utf-8')


if __name__ == '__main__':
    main()
