#!/usr/bin/env python3
"""Summarize one contiguous Unity frame export. Python standard library only."""
import argparse
import csv
import json
import math
from pathlib import Path

MARKERS = ('playerloop_ms', 'editorloop_ms', 'physics_ms', 'render_ms', 'gc_collect_ms')
MEMORY = ('used_bytes', 'reserved_bytes', 'gc_used_bytes')
COUNTERS = ('gc_alloc_bytes', 'draw_calls', 'setpass_calls', 'triangles')


def percentile(values, proportion):
    return sorted(values)[math.ceil(len(values) * proportion) - 1] if values else None


def describe(values):
    return dict(valid_samples=len(values), median=percentile(values, .5),
                p95=percentile(values, .95), p99=percentile(values, .99),
                maximum=max(values) if values else None)


def number(row, key):
    text = row.get(key, '').strip()
    if text in ('', '-1'):
        return None
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f'{key}: expected a finite non-negative value or blank/-1')
    return value


def summarize(source, target_fps, drop_first=1, exclude_gpu=()):
    if not math.isfinite(target_fps) or target_fps <= 0 or drop_first < 0:
        raise ValueError('target FPS must be finite/positive; drop-first must be non-negative')
    with Path(source).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)) or not {'profiler_frame', 'start_ns'} <= set(fields):
            raise ValueError('unique columns profiler_frame,start_ns required')
        rows = list(reader)
    if len(rows) < drop_first + 2:
        raise ValueError('not enough frames to produce a complete start interval')
    for i, row in enumerate(rows):
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f'row {i}: inconsistent column count')
        row['_frame'] = int(row['profiler_frame'])
        row['_start'] = int(row['start_ns'])
        if row['_frame'] < 0 or row['_start'] < 0:
            raise ValueError('negative frame index/time')
        if i and (row['_frame'] != rows[i-1]['_frame'] + 1 or row['_start'] <= rows[i-1]['_start']):
            raise ValueError('non-contiguous frame indices or non-increasing clock; split captures')
        for key in ('gpu_ms',) + MARKERS + MEMORY + COUNTERS:
            if key in fields:
                number(row, key)  # validate boundary values too
    excluded = set(exclude_gpu)
    known_frames = {r['_frame'] for r in rows}
    if not excluded <= known_frames:
        raise ValueError('GPU exclusion frame not present in source')
    selected = rows[drop_first:-1]
    intervals = [(b['_start'] - a['_start']) / 1e6 for a, b in zip(selected, rows[drop_first+1:])]
    budget = 1000 / target_fps
    duration = sum(intervals) / 1000
    result = dict(source=str(Path(source).resolve()), source_frames=len(rows),
                  first_frame=rows[0]['_frame'], last_frame=rows[-1]['_frame'],
                  dropped_first=drop_first, dropped_terminal=1, intervals=len(intervals),
                  duration_seconds=duration, target_fps=target_fps, budget_ms=budget,
                  average_fps=len(intervals)/duration, interval_ms=describe(intervals),
                  over_budget_percent=100*sum(v > budget for v in intervals)/len(intervals),
                  percentile_method='nearest-rank', gpu_excluded_frames=sorted(excluded))
    metrics = {}
    for key in ('gpu_ms',) + MARKERS + MEMORY + COUNTERS:
        if key not in fields:
            continue
        values = []
        missing = 0
        excluded_count = 0
        for row in selected:
            if key == 'gpu_ms' and row['_frame'] in excluded:
                excluded_count += 1
                continue
            value = number(row, key)
            if value is None or (key == 'gpu_ms' and value == 0):
                missing += 1
            else:
                values.append(value)
        if key in MEMORY:
            metric = dict(valid_samples=len(values), first=values[0] if values else None,
                          maximum=max(values) if values else None, last=values[-1] if values else None)
        else:
            metric = describe(values)
            if key in ('gc_alloc_bytes', 'gc_collect_ms'):
                metric['total'] = sum(values) if values else None
                metric['positive_frames'] = sum(v > 0 for v in values)
        metric['missing_samples'] = missing
        if key == 'gpu_ms':
            metric['explicitly_excluded_samples'] = excluded_count
        metrics[key] = metric
    result['metrics'] = metrics
    result['limits'] = 'Start intervals include waits. Marker values may overlap. Counters can include Editor. GPU positives are not automatically validated. Missing is not zero.'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--target-fps', type=float, required=True)
    parser.add_argument('--drop-first', type=int, default=1)
    parser.add_argument('--exclude-gpu-frame', type=int, action='append', default=[])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.csv.resolve() == args.output.resolve():
            raise ValueError('output cannot replace input')
        result = summarize(args.csv, args.target_fps, args.drop_first, args.exclude_gpu_frame)
        with args.output.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write('\n')
    except (ValueError, OSError) as error:
        parser.exit(2, f'error: {error}\n')
    print(f'Wrote {args.output}: {result["average_fps"]:.2f} FPS, {result["intervals"]} intervals')


if __name__ == '__main__':
    main()
