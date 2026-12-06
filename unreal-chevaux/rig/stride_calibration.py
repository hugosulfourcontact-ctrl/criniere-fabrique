"""Read-only gait calibration from evaluated hoof trajectories.
Usage: python stride_calibration.py report.json --duration 0.833333
Outputs are hypotheses, not biomechanical certification. No GLB changes.
"""
import argparse,json,math,statistics
from pathlib import Path

def longest_cycle_run(mask):
    n=len(mask)
    if all(mask):return list(range(n))
    best=[]
    for i in range(n):
        if mask[i] and not mask[(i-1)%n]:
            run=[]
            while len(run)<n and mask[(i+len(run))%n]:run.append((i+len(run))%n)
            if len(run)>len(best):best=run
    return best

def calibrate(report,duration):
    frames=report['frames'];n=len(frames)
    if n<12 or not math.isfinite(duration) or duration<=0:raise ValueError('invalid sampling')
    feet={};speeds=[]
    for key in frames[0]['feet']:
        h=[f['feet'][key]['height_body'] for f in frames]
        x=[f['feet'][key]['forward_body'] for f in frames]
        if not all(map(math.isfinite,h+x)):raise ValueError('nonfinite hoof sample')
        dx=[x[(i+1)%n]-x[i] for i in range(n)]
        low=min(h)+max(.025,.35*(max(h)-min(h)))
        neg=[-v for v in dx if v<0]
        if not neg:raise ValueError('no backward phase '+key)
        floor_speed=.4*statistics.median(neg)
        mask=[max(h[i],h[(i+1)%n])<=low and dx[i]<-floor_speed for i in range(n)]
        run=longest_cycle_run(mask)
        if len(run)<3:raise ValueError('ambiguous stance '+key)
        speed=statistics.median(-dx[i] for i in run)*n/duration
        speeds.append(speed)
        feet[key]={'stance_intervals':run,'relative_height_cutoff':low,
            'speed_body_per_s':speed,'stance_height_min':min(h[i] for i in run),'stance_height_max':max(h[i] for i in run)}
    speed=statistics.median(speeds)
    for k,v in feet.items():
        x=[f['feet'][k]['forward_body'] for f in frames]
        v['estimated_sliding_body']=sum(abs(x[(i+1)%n]-x[i]+speed*duration/n) for i in v['stance_intervals'])
    return {'scope':'provisional calibration from low/backwards hoof motion; validate contact patches visually',
        'source_sha256':report.get('source_sha256'),'duration_s':duration,'samples':n,'speed_body_per_s':speed,
        'stride_body_per_cycle':speed*duration,'foot_speed_range_body_per_s':[min(speeds),max(speeds)],'feet':feet,
        'note':'Convert to game units using measured body length after Babylon normalization; do not assume 1 Blender unit equals 1 game unit.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report');p.add_argument('--duration',type=float,required=True);a=p.parse_args()
    print(json.dumps(calibrate(json.loads(Path(a.report).read_text()),a.duration),indent=2,allow_nan=False))
