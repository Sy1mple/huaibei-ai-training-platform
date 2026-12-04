"""Evaluate restricted-area events from timestamped person detection records."""
import argparse
import json
import math
from pathlib import Path


def valid_number(value, minimum, maximum):
    return type(value) in (int, float) and minimum <= value <= maximum and math.isfinite(value)


def annotations(value, frames):
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > len(frames):
        raise ValueError('人工区间须为 [{"start_frame":2,"end_frame":6}] 或空数组。')
    order = {frame['frame_id']: i for i, frame in enumerate(frames)}
    result = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError('每个人工区间须包含开始帧和结束帧。')
        start, end = item.get('start_frame'), item.get('end_frame')
        if type(start) is not int or type(end) is not int or start not in order or end not in order or order[start] > order[end]:
            raise ValueError('人工区间必须使用序列中存在的帧号，开始帧不可晚于结束帧。')
        result.append({'start_frame': start, 'end_frame': end})
    result.sort(key=lambda row: order[row['start_frame']])
    for previous, current in zip(result, result[1:]):
        if order[previous['end_frame']] >= order[current['start_frame']]:
            raise ValueError('人工区间不能重叠。多人同时在区内时合并为一个占用区间。')
    return result


def normalize(payload, dimensions=None, fps=None):
    if not isinstance(payload, dict) or not isinstance(payload.get('frames'), list):
        raise ValueError('检测 JSON 须包含 frames 数组。')
    if not 1 <= len(payload['frames']) <= 500:
        raise ValueError('每个序列支持 1–500 帧。')
    width = payload.get('width')
    height = payload.get('height')
    if dimensions:
        width = width if width is not None else dimensions[0]
        height = height if height is not None else dimensions[1]
    if any(type(v) is not int or not 1 <= v <= 8192 for v in (width, height)):
        raise ValueError('画面宽高须为 1–8192 像素的整数。')
    camera = payload.get('camera_id', 'camera-01')
    if not isinstance(camera, str) or not camera.strip() or len(camera) > 80:
        raise ValueError('摄像头标识须为 1–80 字符。')
    rate = payload.get('fps', fps)
    known_times = [isinstance(frame, dict) and 'timestamp_ms' in frame for frame in payload['frames']]
    if any(known_times) and not all(known_times):
        raise ValueError('timestamp_ms 需要逐帧提供，或全部留空并指定采样帧率。')
    explicit_times = all(known_times)
    if not explicit_times and not valid_number(rate, .05, 240):
        raise ValueError('没有逐帧时间戳时，请提供与帧编号对应的 FPS。')

    frames = []
    for index, raw in enumerate(payload['frames']):
        if not isinstance(raw, dict) or not isinstance(raw.get('boxes'), list) or len(raw['boxes']) > 60:
            raise ValueError('每帧须提供 boxes 数组，最多 60 个检测框。')
        frame_id = raw.get('frame_id', index)
        if type(frame_id) is not int or not 0 <= frame_id <= 10000000 or (frames and frame_id <= frames[-1]['frame_id']):
            raise ValueError('frame_id 须使用严格递增的非负整数。')
        timestamp = raw.get('timestamp_ms') if explicit_times else round((frame_id - (frames[0]['frame_id'] if frames else frame_id)) * 1000 / rate, 3)
        if not valid_number(timestamp, 0, 86400000) or (frames and timestamp <= frames[-1]['timestamp_ms']):
            raise ValueError('timestamp_ms 须严格递增，范围为 0–86400000 毫秒。')
        boxes = []
        for box in raw['boxes']:
            if not isinstance(box, dict):
                raise ValueError('检测框须为对象。')
            label, score = box.get('label'), box.get('score')
            coordinates = box.get('coordinate', box.get('bbox'))
            if not isinstance(label, str) or not label.strip() or len(label) > 64 or not valid_number(score, 0, 1):
                raise ValueError('检测框需要 label 与 0–1 的 score。')
            if not isinstance(coordinates, list) or len(coordinates) != 4:
                raise ValueError('检测框须为 [x1,y1,x2,y2] 像素坐标。')
            if not all(valid_number(v, 0, limit) for v, limit in zip(coordinates, (width, height, width, height))):
                raise ValueError(f'第 {frame_id} 帧检测框超出画面，请核对尺寸或裁剪坐标。')
            x1, y1, x2, y2 = coordinates
            if x1 >= x2 or y1 >= y2:
                raise ValueError('检测框宽和高必须大于 0。')
            boxes.append({'label': label.strip().lower(), 'score': score, 'coordinate': coordinates})
        filename = raw.get('image', raw.get('input_path'))
        image = filename.replace('\\', '/').rsplit('/', 1)[-1][:160] if isinstance(filename, str) else None
        frames.append({'frame_id': frame_id, 'timestamp_ms': timestamp, 'boxes': boxes, 'image': image})
    return {'width': width, 'height': height, 'camera_id': camera.strip(), 'frames': frames,
            'truth': annotations(payload.get('truth'), frames), 'time_basis': 'timestamps' if explicit_times else 'fps',
            'fps': None if explicit_times else rate}


def config_for(width, height):
    return {'roi': [round(width * x / 640, 2) if i % 2 == 0 else round(height * x / 480, 2)
                    for i, x in enumerate((100, 80, 500, 450))],
            'threshold': .5, 'hold_frames': 3, 'clear_frames': 1, 'max_gap_ms': 1000}


def validate_config(config, width, height):
    if not isinstance(config, dict):
        raise ValueError('规则参数须为对象。')
    roi = config.get('roi')
    if not isinstance(roi, list) or len(roi) != 4 or not all(
            valid_number(v, 0, limit) for v, limit in zip(roi, (width, height, width, height))):
        raise ValueError('警戒区须在画面范围内，坐标为左、上、右、下。')
    if roi[0] >= roi[2] or roi[1] >= roi[3]:
        raise ValueError('警戒区的宽、高必须大于 0。')
    threshold, gap = config.get('threshold'), config.get('max_gap_ms')
    hold, clear = config.get('hold_frames'), config.get('clear_frames')
    if not valid_number(threshold, 0, 1) or type(gap) is not int or not 1 <= gap <= 60000:
        raise ValueError('置信度阈值范围 0–1，最大采样间隔为 1–60000 毫秒。')
    if any(type(v) is not int or not 1 <= v <= 30 for v in (hold, clear)):
        raise ValueError('确认与解除帧数须为 1–30 的整数。')
    return {'roi': roi, 'threshold': threshold, 'hold_frames': hold, 'clear_frames': clear, 'max_gap_ms': gap}


def scene(kind):
    def person(x, y, score=.93):
        return {'label': 'person', 'score': score, 'coordinate': [x - 26, y - 116, x + 26, y]}

    boxes = {}
    if kind == 'basic':
        count = 10
        for index in range(2, 7):
            boxes[index] = [person(205 + index * 18, 344)]
        boxes[1] = [person(80, 325)]
        boxes[7] = [person(535, 352)]
        truth = [(2, 6)]
    elif kind == 'challenge':
        count = 43
        for index in (3, 4, 5):
            boxes[index] = [person(100, 340)]
        for index in (9, 10):
            boxes[index] = [person(208, 370)]
        for index in range(14, 21):
            boxes[index] = [person(280 + (index - 14) * 12, 330, .32 if index == 17 else .93)]
            if index in (15, 16, 19, 20):
                boxes[index].append(person(412, 350))
        for index in range(26, 29):
            boxes[index] = [person(180, 336, .57)]
        for index in range(32, 38):
            boxes[index] = [person(360, 360, .88)]
        boxes[24] = [{'label': 'forklift', 'score': .96, 'coordinate': [360, 180, 460, 320]}]
        truth = [(3, 5), (9, 10), (14, 20), (32, 37)]
    else:
        raise ValueError('请选择基础序列或边界与遮挡场景。')
    return normalize({'camera_id': 'DEMO-01', 'width': 640, 'height': 480, 'fps': 5,
                      'frames': [{'frame_id': i, 'boxes': boxes.get(i, [])} for i in range(count)],
                      'truth': [{'start_frame': a, 'end_frame': b} for a, b in truth]})


def evaluate(sequence, config, truth):
    roi = config['roi']
    frames, events = [], []
    active, candidate = None, None
    streak, clear_streak = 0, 0
    previous = None
    for index, frame in enumerate(sequence['frames']):
        time = frame['timestamp_ms']
        gap = previous is not None and time - previous['timestamp_ms'] > config['max_gap_ms']
        if gap:
            if active is not None:
                finish(active, previous, index - 1, 'gap')
            active, candidate = None, None
            streak, clear_streak = 0, 0
        inside = []
        for i, box in enumerate(frame['boxes']):
            x1, _, x2, y2 = box['coordinate']
            foot_x = (x1 + x2) / 2
            if box['label'] == 'person' and box['score'] >= config['threshold'] and roi[0] <= foot_x <= roi[2] and roi[1] <= y2 <= roi[3]:
                inside.append(i)

        raised = None
        if inside:
            clear_streak = 0
            if not streak:
                candidate = index
            streak += 1
            if streak >= config['hold_frames'] and active is None:
                first = sequence['frames'][candidate]
                raised = 'E' + str(len(events) + 1).zfill(3)
                active = {'id': raised, 'event': 'restricted_zone_occupied', 'start_index': candidate,
                          'start_frame': first['frame_id'], 'start_ms': first['timestamp_ms'],
                          'trigger_index': index, 'trigger_frame': frame['frame_id'], 'trigger_ms': time,
                          'rule_delay_ms': round(time - first['timestamp_ms'], 3), 'people_at_trigger': len(inside),
                          'before_index': max(0, index - 1), 'after_index': min(len(sequence['frames']) - 1, index + 1),
                          'close_index': None, 'close_frame': None, 'close_ms': None, 'close_reason': 'sequence_end'}
                events.append(active)
        else:
            streak, candidate = 0, None
            if active is not None:
                clear_streak += 1
                if clear_streak >= config['clear_frames']:
                    finish(active, frame, index, 'clear')
                    active = None
        frames.append({'inside': inside, 'streak': streak, 'clear_streak': clear_streak if active else 0,
                       'state': 'alarm' if active else 'candidate' if inside else 'clear',
                       'event_id': raised, 'gap_reset': gap})
        previous = frame
    scores = score_events(events, truth, sequence['frames'])
    return {'frames': frames, 'events': events, 'metrics': scores}


def finish(event, frame, index, reason):
    event.update(close_index=index, close_frame=frame['frame_id'], close_ms=frame['timestamp_ms'], close_reason=reason)


def score_events(events, truth, frames):
    if truth is None:
        for event in events:
            event['match'] = 'unlabeled'
        return None
    timestamp = {frame['frame_id']: frame['timestamp_ms'] for frame in frames}
    matched = {}
    for event in events:
        detected = event['trigger_frame']
        idx = next((i for i, interval in enumerate(truth)
                    if interval['start_frame'] <= detected <= interval['end_frame']), None)
        if idx is None:
            event['match'] = 'false_alarm'
        elif idx in matched:
            event['match'] = 'duplicate'
        else:
            event['match'] = 'matched'
            event['truth_delay_ms'] = round(event['trigger_ms'] - timestamp[truth[idx]['start_frame']], 3)
            matched[idx] = event
    delays = [event['truth_delay_ms'] for event in matched.values()]
    return {'actual': len(truth), 'alerts': len(events), 'matched': len(matched),
            'false_alarms': len(events) - len(matched), 'missed': len(truth) - len(matched),
            'missed_ranges': [interval for i, interval in enumerate(truth) if i not in matched],
            'mean_delay_ms': round(sum(delays) / len(delays), 3) if delays else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--demo', choices=('basic', 'challenge'))
    source.add_argument('--input', type=Path)
    parser.add_argument('--width', type=int)
    parser.add_argument('--height', type=int)
    parser.add_argument('--fps', type=float)
    parser.add_argument('--roi', nargs=4, type=float, metavar=('LEFT', 'TOP', 'RIGHT', 'BOTTOM'))
    parser.add_argument('--threshold', type=float, default=.5)
    parser.add_argument('--hold-frames', type=int, default=3)
    parser.add_argument('--clear-frames', type=int, default=1)
    parser.add_argument('--max-gap-ms', type=int, default=1000)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    try:
        seq = scene(args.demo) if args.demo else normalize(
            json.loads(args.input.read_text(encoding='utf-8-sig')), (args.width, args.height), args.fps)
        config = config_for(seq['width'], seq['height'])
        if args.roi:
            config['roi'] = args.roi
        config.update(threshold=args.threshold, hold_frames=args.hold_frames,
                      clear_frames=args.clear_frames, max_gap_ms=args.max_gap_ms)
        rules = validate_config(config, seq['width'], seq['height'])
        result = evaluate(seq, rules, seq['truth'])
        args.output.write_text(json.dumps({'camera_id': seq['camera_id'], 'config': rules, **result},
                                          ensure_ascii=False, indent=2), encoding='utf-8')
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
