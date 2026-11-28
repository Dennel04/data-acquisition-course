"""Lab 3 offline-import ja pildimõõtmine. Ei ava jadaporti ega juhi seadet.

Sisend: JSON manifest + JSONL salvestus kavandatud DA3 liidese järgi. Vt src/README.md.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
import uuid
import numpy as np
from PIL import Image, ImageOps
from scipy.ndimage import binary_dilation, binary_erosion, label

DROP_FIELDS='drop_id,plate_id,grid_row,grid_column,nozzle,pressure_kpa,pulse_ms,area_px,mm_per_pixel,area_mm2,layer_height_mm,volume_ul,image_file,contour_image_file,scale_image_file,curve_file,measurement_uncertainty_pct,pause_before_s,note'.split(',')
PLACEMENT_FIELDS='model_id,drop_id,pulse_ms,spot_area_mm2,offset_x_mm,offset_y_mm,reached_edge,mm_per_pixel,image_file,contour_image_file,scale_image_file,measurement_method,note'.split(',')


def number(v, name, positive=False):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or (positive and v<=0):
        raise ValueError(f'Vigane {name}')
    return float(v)


def ident(v):
    if not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',v): raise ValueError('Vigane ID')
    return v


def operation_id(value):
    if isinstance(value, str) and re.fullmatch(r'[1-9][0-9]{0,19}', value):
        value = int(value)
    if type(value) != int or not 0 < value < 2**64:
        raise ValueError('Operatsiooni ID peab olema positiivne uint64')
    return value


def image_measure(image, scale_image, calibration, roi, threshold, layer_height=None):
    """Käsitsi valitud ROI ja lävi; kontrollkontuur tuleb visuaalselt kinnitada."""
    with Image.open(image) as im: original=ImageOps.exif_transpose(im).convert('RGB')
    with Image.open(scale_image) as im:
        scale=ImageOps.exif_transpose(im)
        if scale.size!=original.size: raise ValueError('Skaalafoto mõõtmed erinevad')
    points=calibration['points_px']
    if len(points)!=2 or any(len(p)!=2 for p in points): raise ValueError('Skaalapunktid')
    pts = np.array([[number(value, 'skaalapunkti koordinaat') for value in point]
                    for point in points])
    if not np.isfinite(pts).all() or np.any(pts<0) or np.any(pts>=np.asarray(original.size)): raise ValueError('Skaalapunktid väljaspool pilti')
    dist=float(np.linalg.norm(pts[1]-pts[0])); mm=number(calibration['distance_mm'],'skaala mm',True)
    if dist<=0: raise ValueError('Skaalapunktid kattuvad')
    scale_mm=mm/dist
    scale_unc=number(calibration['distance_uncertainty_mm'],'skaala määramatus')
    point_unc=number(calibration.get('point_uncertainty_px',1),'pikslimääramatus')
    if not 0<=scale_unc<mm or not 0<=point_unc<dist/2: raise ValueError('Skaala määramatus')
    if len(roi)!=4 or any(type(i)!=int for i in roi): raise ValueError('ROI')
    x0,y0,x1,y1=roi
    if not (0<=x0<x1<=original.width and 0<=y0<y1<=original.height): raise ValueError('ROI väljaspool pilti')
    gray=np.asarray(original.convert('L'))[y0:y1,x0:x1]
    if type(threshold)!=int or not 0<=threshold<=255: raise ValueError('Lävi')
    labels,n=label(gray<=threshold)
    if n!=1: raise ValueError('ROI-s peab olema üks seotud tume piirkond; täpsusta ROI/läve')
    mask=labels==1
    if mask[0].any() or mask[-1].any() or mask[:,0].any() or mask[:,-1].any(): raise ValueError('Laik ulatub ROI piirini; suurenda ROI-d')
    pixels=int(mask.sum()); yy,xx=np.nonzero(mask)
    erosion=binary_erosion(mask); dilation=binary_dilation(mask)
    area=pixels*scale_mm**2
    scale_lo=(mm-scale_unc)/(dist+2*point_unc); scale_hi=(mm+scale_unc)/(dist-2*point_unc)
    area_lo=int(erosion.sum())*scale_lo**2; area_hi=int(dilation.sum())*scale_hi**2
    unc=100*max(area-area_lo,area_hi-area)/area
    out=np.asarray(original).copy(); crop=out[y0:y1,x0:x1];crop[mask & ~erosion]=[255,0,0]
    result=dict(area_px=pixels,mm_per_pixel=scale_mm,area_mm2=area,measurement_uncertainty_pct=unc,
                centroid_px=[float(xx.mean()+x0),float(yy.mean()+y0)])
    if layer_height is not None:
        h=number(layer_height,'kihi kõrgus',True); result.update(layer_height_mm=h,volume_ul=area*h)
    return result,Image.fromarray(out)


def validate_stream(path, boot, op, pulse_ms, allow_alarm=False):
    """Kavandatud protokolli replay. Säilitab sündmuste ja ADC algfaili."""
    records=[json.loads(s) for s in path.read_text().splitlines() if s.strip()]
    if not records: raise ValueError('Tühi salvestus')
    events=[];samples=[];previous=None;elapsed=0
    alarm_reason = None
    for row in records:
        if not isinstance(row,dict) or row.get('boot_id')!=boot or operation_id(row.get('operation_id'))!=op: raise ValueError('Seansi/operatsiooni ID ei klapi')
        t=row.get('t_ms')
        if type(t)!=int or not 0<=t<=0xffffffff: raise ValueError('Ajatempel')
        if previous is not None:
            dt=(t-previous)&0xffffffff
            if dt>0x7fffffff: raise ValueError('Ajatempel tagurpidi')
            elapsed+=dt
        previous=t
        kind=row.get('event')
        if kind=='sample':
            if type(row.get('seq'))!=int or row['seq']!=len(samples) or type(row.get('adc'))!=int or not 0<row['adc']<4095 or type(row.get('missed'))!=int or row['missed']!=0: raise ValueError('Puuduv, vigane või küllastunud ADC proov')
            if row.get('config') not in ('raw','opamp'): raise ValueError('ADC seadistus')
            if samples and (row['config']!=samples[-1]['config'] or elapsed<=samples[-1]['elapsed_ms']): raise ValueError('Proovide aeg/seadistus')
            samples.append(dict(t_ms=t,elapsed_ms=elapsed,seq=row['seq'],adc=row['adc'],config=row['config'],missed=0))
        elif kind in ('dispense_start','dispense_end','alarm'):
            events.append((kind,elapsed))
            if kind=='dispense_start' and (type(row.get('pulse_ms'))!=int or row['pulse_ms']!=pulse_ms): raise ValueError('Impulss ei klapi')
            if kind == 'alarm':
                alarm_reason = row.get('why')
                if not has_text(alarm_reason):
                    raise ValueError('Alarmi allikapõhjus puudub')
        else: raise ValueError('Tundmatu sündmus')
    kinds = tuple(kind for kind, _ in events)
    permitted = [('dispense_start', 'dispense_end')]
    if allow_alarm:
        permitted += [('dispense_start', 'alarm'), ('dispense_start', 'alarm', 'dispense_end'),
                      ('dispense_start', 'dispense_end', 'alarm')]
    times = dict(events)
    if (kinds not in permitted or len(samples) < 2
            or samples[0]['elapsed_ms'] > times['dispense_start']
            or (alarm_reason is None and times['dispense_start'] == events[1][1])
            or events[-1][1] > samples[-1]['elapsed_ms']):
        raise ValueError('Salvestus ei sisalda tervet rõhukõverat ega lubatud sündmusi')
    gaps=np.diff([s['elapsed_ms'] for s in samples])
    if np.any(gaps<9) or np.any(gaps>11): raise ValueError('Proovide ajastus erineb kavandatud 100 Hz protokollist')
    timing = dict(rate_hz=(len(samples)-1)*1000/(samples[-1]['elapsed_ms']-samples[0]['elapsed_ms']),
                  event_start_ms=times['dispense_start'], event_end_ms=times.get('dispense_end'))
    if alarm_reason is not None:
        timing.update(alarm_ms=times['alarm'], alarm_reason=alarm_reason)
    return samples, timing


def sha256(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def write_csv(path, fields, rows):
    with path.open('x',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)


def import_drop(manifest_path, out, curve_only=False):
    """Uus iseseisev pakett iga tilga kohta. Ühtegi ametlikku CSV-d ei muudeta."""
    manifest_path=Path(manifest_path);out=Path(out); m=json.loads(manifest_path.read_text())
    kind=m.get('source_kind')
    if kind not in ('synthetic','recorded'): raise ValueError('Märgi andmete päritolu')
    boot=ident(m['boot_id']);op=operation_id(m['operation_id']);pulse=m['pulse_ms']
    if type(pulse)!=int or not 0<pulse<2**31: raise ValueError('Impulss; riistvarapiirid kinnitamata')
    drop=ident(m.get('drop_id',f'drop_{uuid.uuid4().hex}'))
    file_keys = ('stream_file',) if curve_only else ('stream_file', 'image_file', 'scale_image_file')
    src = {key: manifest_path.parent / m[key] for key in file_keys}
    for p in src.values():
        if not p.is_file() or p.stat().st_size==0: raise ValueError(f'Puuduv/tühi fail: {p}')
    if kind == 'recorded' and not has_text(m.get('source_note')):
        raise ValueError('Päris salvestuse päritolu puudub')
    if m.get('pause_before_s') is not None and number(m['pause_before_s'], 'paus') < 0:
        raise ValueError('Paus ei saa olla negatiivne')
    sources = {**src, 'manifest': manifest_path}
    source_hashes = {key: sha256(path) for key, path in sources.items()}
    samples, timing = validate_stream(src['stream_file'], boot, op, pulse, allow_alarm=curve_only)
    if not curve_only:
        if len(m.get('grid', [])) != 2 or any(type(i) != int or not 1 <= i <= 5 for i in m['grid']):
            raise ValueError('Võrgu asukoht')
        if m.get('scale_session_confirmed') is not True:
            raise ValueError('Kinnita sama töökõrgus, fookus ja seansi skaala')
        measured, overlay = image_measure(src['image_file'], src['scale_image_file'],
                                          m['calibration'], m['roi'], m['threshold'], m.get('layer_height_mm'))
    if m.get('pressure_kpa') is not None:
        if not has_text(m.get('pressure_source')):
            raise ValueError('Suhtelise rõhu allikas puudub')
        number(m['pressure_kpa'], 'suhteline rõhk')
    out.mkdir(parents=True,exist_ok=True)
    final=out/drop
    if final.exists(): raise FileExistsError('drop_id juba olemas')
    for existing in out.glob('*/metadata.json'):
        old=json.loads(existing.read_text())
        if (old['boot_id'],operation_id(old['operation_id']))==(boot,op): raise ValueError('Korduv operatsioon')
    temp=Path(tempfile.mkdtemp(prefix='.drop-',dir=out))
    try:
        names={k:f'{k}_{drop}{p.suffix.lower()}' for k,p in src.items()}
        for k,p in src.items(): shutil.copyfile(p,temp/names[k])
        curve=f'curve_{drop}.csv'
        write_csv(temp/curve,list(samples[0]),samples)
        names['manifest'] = 'input_manifest.json'
        shutil.copyfile(manifest_path, temp / names['manifest'])
        if any(sha256(temp / name) != source_hashes[key] for key, name in names.items()):
            raise ValueError('Algfail muutus impordi ajal')
        replay = dict(m, **{key: names[key] for key in src})
        replay['drop_id'] = drop
        (temp / 'replay_manifest.json').write_text(
            json.dumps(replay, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        meta = dict(source_kind=kind, drop_id=drop, boot_id=boot, operation_id=str(op), curve_only=curve_only,
                    pulse_ms=pulse, source_sha256=source_hashes, **timing, review_required=True)
        (temp/'metadata.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
        if curve_only:
            temp.rename(final)
            return final
        contour=f'contour_{drop}.png';overlay.save(temp/contour)
        note=f'{kind}; kontuur vajab visuaalset kinnitust; rõhk: {m.get("pressure_source","määramata")}; {m.get("source_note","")}'
        row=dict(drop_id=drop,plate_id=ident(m['plate_id']),grid_row=m['grid'][0],grid_column=m['grid'][1],nozzle=ident(m['nozzle']),pulse_ms=pulse,
                 pressure_kpa=m.get('pressure_kpa',''),pause_before_s=m.get('pause_before_s',''),note=note,
                 image_file=names['image_file'],scale_image_file=names['scale_image_file'],curve_file=curve,contour_image_file=contour,
                 **{k:v for k,v in measured.items() if k in DROP_FIELDS})
        # CSV-d on kavandid, mitte kinnitatud mõõtetabelid. Kasutaja kontrollib kontuuri.
        write_csv(temp/'drops_candidate.csv',DROP_FIELDS,[row])
        placement=[]
        if 'placement' in m:
            q=m['placement']; center=q['screen_center_px'];cx,cy=measured['centroid_px'];s=measured['mm_per_pixel']
            if len(center)!=2 or not all(0<=number(v,'ekraani keskpunkt')<lim for v,lim in zip(center,overlay.size)): raise ValueError('Ekraani keskpunkt')
            edge=q.get('reached_edge','')
            if edge not in ('','yes','no'): raise ValueError('Serva vaatlus')
            placement.append(dict(model_id=ident(q['model_id']),drop_id=drop,pulse_ms=pulse,spot_area_mm2=measured['area_mm2'],offset_x_mm=(cx-center[0])*s,offset_y_mm=(cy-center[1])*s,reached_edge=edge,mm_per_pixel=s,image_file=names['image_file'],contour_image_file=contour,scale_image_file=names['scale_image_file'],measurement_method='ROI/lävi; x paremale, y alla; keskpunkt käsitsi',note=note))
        write_csv(temp/'placement_candidate.csv',PLACEMENT_FIELDS,placement)
        temp.rename(final)
    except BaseException:
        shutil.rmtree(temp,ignore_errors=True);raise
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--curve-only', action='store_true', help='Salvesta kõver ka ilma pildi või alarmiga')
    args = parser.parse_args()
    print(import_drop(args.manifest, args.out, curve_only=args.curve_only))

if __name__=='__main__': main()
