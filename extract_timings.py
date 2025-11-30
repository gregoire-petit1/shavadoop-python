#!/usr/bin/env python3
import re
import json
from pathlib import Path

results = []
pattern_w = re.compile(r'run_w(\d+)_s(\d+)_i(\d+)\.log')
pattern_map = re.compile(r'Map:\s+(\d+\.?\d*)s')
pattern_shuffle = re.compile(r'Shuffle:\s+(\d+\.?\d*)s')
pattern_reduce = re.compile(r'Reduce:\s+(\d+\.?\d*)s')
pattern_total = re.compile(r'TOTAL:\s+(\d+\.?\d*)s')

log_dir = Path("archive_results")
for log_file in sorted(log_dir.rglob("run_*.log")):
    match = pattern_w.search(log_file.name)
    if not match:
        continue
    
    workers, splits, iteration = map(int, match.groups())
    
    with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()
    
    m_map = pattern_map.search(content)
    m_shuffle = pattern_shuffle.search(content)
    m_reduce = pattern_reduce.search(content)
    m_total = pattern_total.search(content)
    
    if m_map and m_shuffle and m_reduce and m_total:
        results.append({
            'workers': workers,
            'splits': splits,
            'iteration': iteration,
            'map': float(m_map.group(1)),
            'shuffle': float(m_shuffle.group(1)),
            'reduce': float(m_reduce.group(1)),
            'total': float(m_total.group(1)),
            'file': str(log_file)
        })

# Grouper par workers
from collections import defaultdict
import statistics

grouped = defaultdict(list)
for r in results:
    grouped[r['workers']].append(r)

print("Workers | Iter | MAP (s) | SHUFFLE (s) | REDUCE (s) | TOTAL (s)")
print("--------|------|---------|-------------|------------|----------")
for w in sorted(grouped.keys()):
    for r in sorted(grouped[w], key=lambda x: x['iteration']):
        print(f"{r['workers']:7d} | {r['iteration']:4d} | {r['map']:7.2f} | {r['shuffle']:11.2f} | {r['reduce']:10.2f} | {r['total']:8.2f}")

print("\n" + "="*80)
print("\nMOYENNES PAR CONFIGURATION")
print("="*80)
print("Workers | MAP (s) | SHUFFLE (s) | REDUCE (s) | TOTAL (s) | Speedup | Efficiency")
print("--------|---------|-------------|------------|-----------|---------|------------")

t_ref = statistics.mean([r['total'] for r in grouped[1]])

for w in sorted(grouped.keys()):
    totals = [r['total'] for r in grouped[w]]
    maps = [r['map'] for r in grouped[w]]
    shuffles = [r['shuffle'] for r in grouped[w]]
    reduces = [r['reduce'] for r in grouped[w]]
    
    avg_total = statistics.mean(totals)
    avg_map = statistics.mean(maps)
    avg_shuffle = statistics.mean(shuffles)
    avg_reduce = statistics.mean(reduces)
    
    speedup = t_ref / avg_total
    efficiency = speedup / w * 100
    
    print(f"{w:7d} | {avg_map:7.2f} | {avg_shuffle:11.2f} | {avg_reduce:10.2f} | {avg_total:9.2f} | {speedup:7.2f} | {efficiency:9.1f}%")

# Sauvegarder en JSON
with open('results_analysis.json', 'w') as f:
    json.dump({
        'raw_results': results,
        't_ref': t_ref
    }, f, indent=2)

print(f"\n✓ Données sauvegardées dans results_analysis.json")
