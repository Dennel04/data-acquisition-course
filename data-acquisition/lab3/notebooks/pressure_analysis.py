"""Labor 2 puhumisimpulsside ja Lab 3 salvestatud rõhukõverate offline-analüüs."""
from pathlib import Path
import argparse
import csv
import hashlib
import json
import os
import sys
import numpy as np

LAB2 = Path(__file__).resolve().parents[2] / 'lab2'
REPO = LAB2.parents[1]
METHODS = ('raw', 'mean5', 'median5')
METHOD_LABELS = dict(raw='Filtrita', mean5='Libisev keskmine (5)', median5='Mediaan (5)')
sys.path.insert(0, str(LAB2 / 'src/python'))
import analyze as da2


def signals(t, pressure):
    t, p = np.asarray(t, float), np.asarray(pressure, float)
    if t.ndim != 1 or t.shape != p.shape or len(t) < 6 or not np.all(np.isfinite(t)) or not np.all(np.isfinite(p)) or np.any(np.diff(t) <= 0):
        raise ValueError('Vigased proovid või ajatemplid')
    windows = np.lib.stride_tricks.sliding_window_view(p, 5)
    curves = {'raw': p, 'mean5': np.r_[np.full(4, np.nan), windows.mean(axis=1)],
              'median5': np.r_[np.full(4, np.nan), np.median(windows, axis=1)]}
    return curves, {k: np.r_[np.nan, np.diff(v)/np.diff(t)] for k,v in curves.items()}


def crossing(t, x, threshold, start=3., end=4.5):
    for i in range(1, len(t)):
        if start <= t[i] <= end and x[i-1] < threshold <= x[i]:
            return float(t[i-1] + (t[i]-t[i-1]) * (threshold-x[i-1])/(x[i]-x[i-1]))
    return None


def analyze_one(t, pressure):
    t, p = np.asarray(t, float), np.asarray(pressure, float)
    t = t-t[0]
    # Lab 2 ametliku analüüsiplaani aknad (15.11).
    base = (t >= 0) & (t < 3)
    quiet = (t >= .1) & (t < 3)
    plateau = (t >= 4.5) & (t < 6.5)
    if min(base.sum(), quiet.sum(), plateau.sum()) < 8:
        raise ValueError('Puuduvad võrdlusaknad')
    p = p-p[base].mean()  # suhteline muutus, mitte manomeetrikalibratsioon
    curves, slopes = signals(t,p)
    level = p[plateau].mean()/2
    if level <= 0:
        raise ValueError('Puudub positiivne tõus')
    ref = crossing(t,p,level)
    if ref is None:
        raise ValueError('Puudub võrdlusristumine')
    results = {}
    for k in METHODS:
        d = slopes[k]
        hit = crossing(t,curves[k],level)
        results[k] = dict(base_std_kpa_s=float(np.std(d[quiet],ddof=1)),
                          plateau_std_kpa_s=float(np.std(d[plateau],ddof=1)),
                          delay_ms=None if hit is None else 1000*(hit-ref))
    return t, curves, slopes, results, plateau


def periodogram(values, fs):
    """Sama Hann PSD kui Lab 2, kuid sisendi ühikut ei muudeta."""
    x = np.asarray(values, float)
    if x.ndim != 1 or len(x) < 8 or not np.isfinite(x).all() or not np.isfinite(fs) or fs <= 0:
        raise ValueError('PSD sisend')
    return da2.spectrum(x * 1000, fs)


def plot_trace(t, curves, slopes, path, label, pressure_label='Rõhu muutus'):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for kind, series, unit, suffix in [(pressure_label,curves,'kPa','pressure'),('Rõhu muutumise kiirus',slopes,'kPa/s','slope')]:
        fig,ax=plt.subplots(figsize=(9,4.5))
        for k in METHODS: ax.plot(t,series[k],label=METHOD_LABELS[k],linewidth=1.0)
        ax.set(xlabel='Aeg (s)',ylabel=unit,title=f'{kind} · {label}')
        ax.legend();ax.grid(alpha=.25);fig.tight_layout()
        fig.savefig(path/f'{suffix}.png',dpi=150);plt.close(fig)


def plot_spectra(f, spectra, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for j, unit, name, title in ((0, 'kPa²/Hz', 'pressure', 'Rõhk'),
                                (1, '(kPa/s)²/Hz', 'slope', 'Rõhutuletis')):
        fig, axes = plt.subplots(2, 2, figsize=(10, 7), sharex=True, sharey=True)
        for row, (window, label) in enumerate((('baseline', 'Baasjoon, 0,10–3 s'),
                                               ('plateau', 'Platoo, 4,5–6,5 s'))):
            for col, config in enumerate(('raw', 'opamp')):
                ax = axes[row, col]
                freq = f[window]
                for method in METHODS:
                    power = spectra[config][window][method][j]
                    ax.semilogy(freq[1:], np.maximum(power[1:], 1e-30), label=METHOD_LABELS[method])
                ax.set(title=f'{config} · {label}', xlabel='Sagedus (Hz)', ylabel=unit)
                ax.legend()
                ax.grid(alpha=.25)
        fig.suptitle(f'{title} · 30 jooksu keskmine PSD seadistuse kohta')
        fig.tight_layout()
        fig.savefig(path / f'{name}_psd.png', dpi=150)
        plt.close(fig)


def analyze_curve(curve_path, calibration_path, out, window_ms=None):
    """Analüüsi ühe offline-impordi valideeritud ADC kõverat."""
    with curve_path.open(newline='', encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) < 13:
        raise ValueError('Võrdluseks on vaja vähemalt 13 proovi')
    config = rows[0]['config']
    elapsed = np.array([int(row['elapsed_ms']) for row in rows])
    adc = [int(row['adc']) for row in rows]
    gaps = np.diff(elapsed)
    if (config not in ('raw', 'opamp') or not np.all((9 <= gaps) & (gaps <= 11))
            or any(row['config'] != config or int(row['seq']) != i or int(row['missed']) != 0
                   or not 0 < adc[i] < 4095 for i, row in enumerate(rows))):
        raise ValueError('Vigased, puuduvad või küllastunud proovid')
    calibration = json.loads(calibration_path.read_text(encoding='utf-8'))
    p_pa, _ = da2.calibration(calibration, adc, config)
    t = elapsed / 1000
    pressure, slopes = signals(t, np.asarray(p_pa) / 1000)
    mask = np.isfinite(slopes['mean5'])
    if window_ms is not None:
        start, end = window_ms
        if not elapsed[0] <= start < end <= elapsed[-1]:
            raise ValueError('Võrdlusaken peab jääma kõvera ajavahemikku')
        mask &= (start <= elapsed) & (elapsed < end)
    if mask.sum() < 8:
        raise ValueError('Võrdlusaknas on vaja vähemalt kaheksat kehtivat tuletise proovi')
    window = elapsed[mask]
    resampled = np.any(np.diff(window) != np.diff(window)[0])
    grid = np.arange(window[0], window[-1] + 1, 10) if resampled else window
    if len(grid) < 8:
        raise ValueError('Spektri ühtlasel ajateljel on vaja vähemalt kaheksat proovi')
    fs = 1000 / (grid[1] - grid[0])
    spectra, metrics = {}, {}
    for method in METHODS:
        p, d = pressure[method][mask], slopes[method][mask]
        metrics[method] = dict(pressure_std_kpa=float(p.std(ddof=1)),
                               derivative_std_kpa_s=float(d.std(ddof=1)))
        if resampled:
            p, d = np.interp(grid, window, p), np.interp(grid, window, d)
        freq, power = periodogram(p, fs)
        _, slope_power = periodogram(d, fs)
        spectra[method] = (power, slope_power)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise FileExistsError('Väljundkaust peab olema tühi')
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'signals.csv').open('x', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['elapsed_ms', *[f'{method}_{unit}' for method in METHODS
                                        for unit in ('pressure_kpa', 'derivative_kpa_s')]])
        writer.writerows((ms, *[v if np.isfinite(v) else '' for v in values]) for ms, *values in
                         zip(elapsed, *(v for method in METHODS for v in (pressure[method], slopes[method]))))
    with (out / 'spectra.csv').open('x', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(('method', 'frequency_hz', 'pressure_kpa2_per_hz', 'derivative_kpa_per_s_squared_per_hz'))
        for method, (power, slope_power) in spectra.items():
            writer.writerows((method, *values) for values in zip(freq, power, slope_power))
    summary = dict(config=config, samples=len(rows), spectrum_rate_hz=fs,
                   spectrum_interpolated=bool(resampled), window_sample_ms=window[[0, -1]].tolist(),
                   calibration_source=calibration['source'],
                   curve_sha256=hashlib.sha256(curve_path.read_bytes()).hexdigest(),
                   calibration_sha256=hashlib.sha256(calibration_path.read_bytes()).hexdigest(),
                   metrics=metrics)
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                                      encoding='utf-8')
    plot_trace(t, pressure, slopes, out, config, pressure_label='Rõhk kalibratsiooni järgi')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv',type=Path,default=LAB2/'data/pulses_2026-11-15.csv')
    parser.add_argument('--plan',type=Path,default=LAB2/'notebooks/plan_2026-11-15.json')
    parser.add_argument('--curve', type=Path, help='Offline-impordi Lab 3 curve CSV')
    parser.add_argument('--calibration', type=Path, help='Lab 2 plaani kujul ühe kõvera kalibratsioon')
    parser.add_argument('--window-ms', type=int, nargs=2, metavar=('ALGUS', 'LÕPP'),
                        help='Müra ja spektri aken kõvera elapsed_ms teljel')
    parser.add_argument('--out',type=Path,required=True,help='Uus tühi tulemuste kaust')
    args=parser.parse_args()
    if args.curve:
        if not args.calibration:
            parser.error('--curve vajab --calibration faili')
        analyze_curve(args.curve, args.calibration, args.out, args.window_ms)
        return
    if args.calibration or args.window_ms:
        parser.error('--calibration ja --window-ms vajavad --curve faili')
    plan=json.loads(args.plan.read_text())
    runs=da2.load([args.csv]); selected=plan['calibration']
    if not selected or set(selected)-set(runs): raise ValueError('Puuduvad plaani seeriad')
    # Selle ajaloolise seeria võrdlusprotokoll, mitte universaalne tilgalogija.
    if any(plan['windows'][rid] != {'baseline_s':[0.,3.], 'plateau_s':[4.5,6.5]} for rid in selected):
        raise ValueError('Võrdlusaknad erinevad 15.11 protokollist')
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        raise FileExistsError('Väljundkaust peab olema tühi')
    rows, spectra, examples, frequencies = [], {}, {}, {}
    for rid,cal in selected.items():
        item=runs[rid]; config=item['meta'][0]
        if not item['capture_complete'] or not item['validator'].summary()['timing_ok']:
            raise ValueError(f'Vigane salvestus {rid}')
        dt=np.asarray(item['validator'].gaps,float)
        if len(dt) != 1000 or not np.all(dt == 10) or item['meta'][1] != 'pulse':
            raise ValueError(f'Jooks ei vasta ajaloolisele protokollile: {rid}')
        if min(item['adc']) == 0 or max(item['adc']) == 4095:
            raise ValueError(f'ADC küllastus: {rid}')
        fs = 1000 / dt[0]
        p_pa, step = da2.calibration(cal, item['adc'], config)
        p = np.asarray(p_pa) / 1000
        windows = plan['windows'][rid]
        base_idx = da2.window(item, windows['baseline_s'])
        plateau_idx = da2.window(item, windows['plateau_s'])
        t, curves, slopes, metrics, plateau = analyze_one(item['t'], p)
        quiet = (t >= .1) & (t < 3)
        snr = da2.snr(item, windows, p_pa)['snr_db']
        for method, metric in metrics.items():
            if metric['delay_ms'] is None:
                raise ValueError(f'Puuduv filtreeritud ristumine: {rid}/{method}')
            pressure, slope = curves[method], slopes[method]
            rows.append(dict(run_id=rid, config=config, trial=item['meta'][2], samples=len(t),
                             fs_hz=fs, method=method, pa_per_code=step, snr_db=snr,
                             baseline_abs_kpa=float(p[base_idx].mean()),
                             plateau_abs_kpa=float(p[plateau_idx].mean()),
                             pulse_delta_kpa=float(p[plateau_idx].mean() - p[base_idx].mean()),
                             base_pressure_std_kpa=float(np.std(pressure[quiet], ddof=1)),
                             plateau_pressure_std_kpa=float(np.std(pressure[plateau], ddof=1)),
                             **metric))
            for window, mask in (('baseline', quiet), ('plateau', plateau)):
                freq, pressure_psd = periodogram(pressure[mask], fs)
                _, slope_psd = periodogram(slope[mask], fs)
                if window in frequencies and not np.array_equal(freq, frequencies[window]):
                    raise ValueError('PSD teljed erinevad')
                frequencies[window] = freq
                spectra.setdefault(config, {}).setdefault(window, {}).setdefault(method, []).append(
                    (pressure_psd, slope_psd))
        if item['meta'][2] == 1:
            examples[config] = (t, curves, slopes)

    for config in ('raw', 'opamp'):
        trials = sorted(r['trial'] for r in rows if r['config'] == config and r['method'] == 'raw')
        if trials != list(range(1, 31)):
            raise ValueError(f'{config}: oodati katseid 1–30')
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out/'metrics.csv').open('x',newline='') as fh:
        w=csv.DictWriter(fh,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    inputs = (args.csv, args.csv.with_suffix(args.csv.suffix + '.runs.jsonl'), args.plan)
    summary = dict(inputs={os.path.relpath(p.absolute(), REPO): hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in inputs},
                   pressure='Andmelehe mudel. Graafikutel muutus baasjoone suhtes.',
                   scope='Lab 2 pumba puhumisimpulsid',
                   input_runs=len(runs), input_samples=sum(len(item['t']) for item in runs.values()),
                   retained_runs=len(selected), filter_samples=5, sample_rate_hz=100,
                   samples=sum(r['samples'] for r in rows if r['method'] == 'raw'),
                   excluded=sorted(set(runs) - set(selected)), groups={})
    means = {}
    with (args.out / 'spectra.csv').open('x', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(('config', 'window', 'method', 'frequency_hz', 'pressure_kpa2_per_hz',
                         'derivative_kpa_per_s_squared_per_hz'))
        for config in ('raw', 'opamp'):
            folder = args.out / config
            folder.mkdir()
            plot_trace(*examples[config], folder, f'Lab 2 {config}, katse 1')
            summary['groups'][config] = {}
            means[config] = {}
            for window, group in spectra[config].items():
                means[config][window] = {method: np.mean(values, axis=0)
                                         for method, values in group.items()}
                for method, (pressure_psd, slope_psd) in means[config][window].items():
                    writer.writerows((config, window, method, *values) for values in
                                     zip(frequencies[window], pressure_psd, slope_psd))
            for method in METHODS:
                group = [r for r in rows if r['config'] == config and r['method'] == method]
                delays = [r['delay_ms'] for r in group]
                keys = ('base_std_kpa_s', 'plateau_std_kpa_s', 'base_pressure_std_kpa',
                        'plateau_pressure_std_kpa', 'baseline_abs_kpa', 'plateau_abs_kpa',
                        'pulse_delta_kpa', 'pa_per_code', 'snr_db')
                metrics = {f'mean_{k}': float(np.mean([r[k] for r in group])) for k in keys}
                summary['groups'][config][method] = dict(
                    n=len(group), **metrics, mean_delay_ms=float(np.mean(delays)),
                    median_delay_ms=float(np.median(delays)), min_delay_ms=min(delays),
                    max_delay_ms=max(delays))
    plot_spectra(frequencies, means, args.out)
    (args.out / 'summary.json').write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')

if __name__=='__main__': main()
