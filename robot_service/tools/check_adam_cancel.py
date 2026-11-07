"""Probe actual tablet stop action against Pi playback; stimulus uses Pi speaker/mic."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import threading
import time
import urllib.request
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'AI ADAM'))
from src import config
from src.database_schema import normalize_search_text
import paho.mqtt.client as mqtt
from websockets.sync.client import connect

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--attempt', type=int, required=True)
parser.add_argument('--stop-delay', type=float, default=0.8)
args = parser.parse_args()
assert 0 < args.stop_delay <= 10
out = ROOT/'.ai-flow/artifacts/checklist_closure_20261027'/f'cancel_{args.attempt}'
out.mkdir(exist_ok=False)
log = ROOT/'.ai-flow/artifacts/live_setup_20261027/backend.log'
offset = log.stat().st_size
started = time.monotonic()
events, outputs, acks = [], {}, {}
playing = threading.Event()
subscribed = threading.Event()
stop = threading.Event()

def record(kind, data):
    events.append({'elapsed_s':time.monotonic()-started, 'kind':kind, 'data':data})

def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload)
        mid = data.get('message_id')
        if msg.topic == 'robot/audio/output':
            audio = base64.b64decode(data.pop('audio_b64'), validate=True)
            data['audio_sha256'] = hashlib.sha256(audio).hexdigest()
            text = normalize_search_text(log.read_bytes()[offset:].decode(errors='replace'))
            if 'vong ho' in text and 'vong kin' in text:
                outputs[mid] = data
        elif mid in outputs:
            acks.setdefault(mid, []).append(data.get('status'))
            if data.get('status') == 'playing':
                playing.set()
        record(msg.topic, data)
    except Exception as exc:
        record('observer_error', type(exc).__name__)

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = lambda c,*unused: c.subscribe([('robot/audio/output',1),('robot/audio/ack',1)])
client.on_subscribe = lambda *unused: subscribed.set()
client.on_message = on_message
client.connect(config.MQTT_BROKER_IP, config.MQTT_PORT, 30)
client.loop_start()
assert subscribed.wait(10)
ssh = ['ssh','-i',str(Path.home()/'.ssh/adam_pi5_ed25519'),'-o','BatchMode=yes',
       '-o','ConnectTimeout=8','-o','StrictHostKeyChecking=yes','-o','HostKeyAlias=robot-pi5',
       '-o','UserKnownHostsFile='+str(ROOT/'.ai-flow/artifacts/live_setup_20261027/known_hosts')]
adb = str(Path.home()/'.local/share/android-sdk/platform-tools/adb')
remote_video = f'/sdcard/adam_cancel_{args.attempt}.mp4'
video = None
ws = connect('ws://127.0.0.1:8765', open_timeout=8)

def observe_ws():
    while not stop.is_set():
        try:
            record('ws', json.loads(ws.recv(timeout=1)))
        except TimeoutError:
            pass
        except Exception as exc:
            record('observer_error', type(exc).__name__)
            return

thread = threading.Thread(target=observe_ws, daemon=True)
thread.start()
try:
    deadline = time.monotonic()+60
    quiet_since = time.monotonic()
    output_count = 0
    while time.monotonic()<deadline:
        with urllib.request.urlopen('http://127.0.0.1:8008/status',timeout=5) as response:
            state=json.load(response)
        current_count = sum(e['kind']=='robot/audio/output' for e in events)
        if state['thinking'] or state['speaking'] or current_count != output_count:
            quiet_since = time.monotonic()
        output_count = current_count
        face_ready = state['face_detected'] or not getattr(config, 'REQUIRE_FACE_FOR_WAKEUP', False)
        if face_ready and state['camera_active'] and time.monotonic()-quiet_since >= 6:
            record('readiness', {'face_detected':state['face_detected'],
                                'require_face':getattr(config, 'REQUIRE_FACE_FOR_WAKEUP', False),
                                'camera_active':state['camera_active']})
            break
        time.sleep(1)
    else:
        raise RuntimeError('Production wake policy or idle readiness unavailable; no fake face injected')
    video = subprocess.Popen([adb,'shell','screenrecord','--size','1280x800','--bit-rate','4000000','--time-limit','180',remote_video],stdout=subprocess.DEVNULL,stderr=(out/'screenrecord.log').open('w'))
    source = ROOT/'.ai-flow/artifacts/synthetic_e2e_20261027/cloud_4/question.wav'
    remote = f'/tmp/adam_cancel_{args.attempt}.wav'
    subprocess.run(['scp',*ssh[1:],str(source),f'pi5@192.168.1.121:{remote}'],check=True,timeout=20)
    record('stimulus', {'source':'Pi speaker','source_file':str(source)})
    subprocess.run([*ssh,'pi5@192.168.1.121','aplay -q -D plughw:CARD=sndrpigooglevoi,DEV=0 '+remote],check=True,timeout=40)
    assert playing.wait(90), 'No target speaker playing ACK'
    time.sleep(args.stop_delay)
    stop_time = time.monotonic()-started
    record('stop_requested', {'action':'stop_speaking','target_message_ids':list(outputs)})
    ws.send(json.dumps({'action':'stop_speaking'}))
    deadline = time.monotonic()+40
    while time.monotonic()<deadline:
        if outputs and all(set(acks.get(mid,[])) & {'played','failed','cancelled'} for mid in list(outputs)):
            break
        time.sleep(0.2)
    time.sleep(2)
finally:
    stop.set()
    thread.join(timeout=3)
    ws.close()
    client.disconnect()
    client.loop_stop()
    if video is not None:
        pids=subprocess.run([adb,'shell','pidof','screenrecord'],capture_output=True,text=True,timeout=10).stdout.split()
        for pid in pids:
            assert pid.isdigit()
            subprocess.run([adb,'shell','kill','-2',pid],check=True,timeout=10)
        video.wait(timeout=15)
        subprocess.run([adb,'pull',remote_video,str(out/'tablet.mp4')],check=True,timeout=30)
    (out/'events.json').write_text(json.dumps(events,ensure_ascii=False,indent=2))
    (out/'backend.log').write_bytes(log.read_bytes()[offset:])

after_stop = [e for e in events if e['elapsed_s'] >= stop_time]
checks={'actual_target_audio':bool(outputs),
        'all_target_audio_cancelled':bool(outputs) and all('cancelled' in acks.get(mid,[]) and 'played' not in acks.get(mid,[]) for mid in outputs),
        'mouth_closed_after_stop':any(e['kind']=='ws' and e['data'].get('type')=='mouth' and e['data'].get('active') is False for e in after_stop),
        'no_late_mouth_reopen':not any(e['kind']=='ws' and e['data'].get('type')=='mouth' and e['data'].get('active') is True for e in after_stop),
        'caption_cleared':bool(outputs) and all(any(e['kind']=='ws' and e['data'].get('type')=='subtitle' and e['data'].get('message_id')==mid and e['data'].get('text')=='' for e in after_stop) for mid in outputs),
        'native_timeline_hash_matches':bool(outputs) and all(any(e['kind']=='ws' and e['data'].get('type')=='subtitle' and e['data'].get('message_id')==mid and e['data'].get('timing',{}).get('audio_sha256')==data['audio_sha256'] and e['data'].get('timing',{}).get('visemes') for e in events) for mid,data in outputs.items()),
        'no_observer_errors':not any(e['kind']=='observer_error' for e in events)}
result={'verdict':'PASS' if all(checks.values()) else 'CHANGES_REQUIRED','checks':checks,'message_ids':list(outputs),'acks':acks,'stop_time_s':stop_time,'scope':'Pi speaker stimulus and actual MQTT ACK; tablet stop action; no physical AV offset claim'}
(out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
raise SystemExit(not all(checks.values()))
