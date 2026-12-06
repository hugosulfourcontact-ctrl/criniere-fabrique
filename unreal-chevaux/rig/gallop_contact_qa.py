"""Read-only contact QA for the gallop report. No production modification."""
import argparse,json,math,statistics
from pathlib import Path
def runs(mask):
    n=len(mask)
    if all(mask):return [list(range(n))]
    result=[]
    for i in range(n):
        if mask[i] and not mask[(i-1)%n]:
            run=[]
            while len(run)<n and mask[(i+len(run))%n]:run.append((i+len(run))%n)
            result.append(run)
    return result
def evaluate(r,game_length=None,game_speed=None):
    rows=r['per_frame_hooves'];n=len(rows);duration=float(r['clip_duration_s'])
    if n<12 or not math.isfinite(duration) or duration<=0:raise ValueError('invalid cycle')
    lift=r['lift_body']
    if len(lift)!=n or not all(math.isfinite(x) for x in lift):raise ValueError('invalid lift')
    if any('forward_body' not in v for row in rows for v in row.values()):raise ValueError('forward_body missing: run V2 or newer')
    if (game_length is None)!=(game_speed is None):raise ValueError('supply both measured game body length and game speed')
    if game_length is not None and (not math.isfinite(game_length) or game_length<=0 or not math.isfinite(game_speed) or game_speed<0):raise ValueError('invalid game calibration')
    dt=duration/n;feet={};velocities=[]
    for key in rows[0]:
        x=[float(row[key]['forward_body']) for row in rows]
        h=[float(row[key]['p05'])+lift[i] for i,row in enumerate(rows)]
        m=[float(row[key]['min'])+lift[i] for i,row in enumerate(rows)]
        if not all(math.isfinite(v) for v in x+h+m):raise ValueError('nonfinite hoof sample')
        dx=[x[(i+1)%n]-x[i] for i in range(n)]
        mask=[max(h[i],h[(i+1)%n])<=.03 and dx[i]<-1e-5 for i in range(n)]
        intervals=[run for run in runs(mask) if len(run)>=3];ids=[i for run in intervals for i in run]
        if not ids:
            feet[key]={'status':'UNRESOLVED_CONTACT','minimum_sole_height_body':min(h)}
            continue
        speed=statistics.median(-dx[i]/dt for i in ids);velocities.extend(-dx[i]/dt for i in ids)
        feet[key]={'status':'PROXY_MEASURED','stance_intervals':intervals,'speed_body_per_s':speed,
            'stance_max_abs_height_body':max(abs(h[i]) for i in ids),'penetration_body':max(0.,-min(m)),'_dx':dx}
    common=statistics.median(velocities) if velocities else None
    for v in feet.values():
        if '_dx' not in v:continue
        dx=v.pop('_dx')
        def drift(speed):return max(sum(abs(dx[i]+speed*dt) for i in run) for run in v['stance_intervals'])
        v['sliding_body_at_calibrated_speed']=drift(common)
        if game_speed is not None:v['sliding_body_at_game_speed']=drift(game_speed/game_length)
    resolved=all(v['status']=='PROXY_MEASURED' for v in feet.values())
    return {'scope':'sampled mesh contact proxies only; no visual or anatomical approval','source_sha256':r.get('source_sha256'),
        'duration_s':duration,'samples':n,'calibrated_speed_body_per_s':common,
        'recommended_game_speed':common*game_length if common is not None and game_length is not None else None,
        'all_feet_resolved':resolved,'feet':feet,
        'sliding_proxy_pass':resolved and all(v['sliding_body_at_calibrated_speed']<=.02 for v in feet.values()),
        'game_speed_verified':False,
        'note':'Requires measured Babylon body length, valid sole patches, visual stance review and runtime measurement.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report');p.add_argument('--body-length-game',type=float);p.add_argument('--game-speed',type=float)
    a=p.parse_args()
    print(json.dumps(evaluate(json.loads(Path(a.report).read_text()),a.body_length_game,a.game_speed),indent=2,allow_nan=False))
