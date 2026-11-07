#!/usr/bin/env python3
"""Synthetic acoustic trials: Pi speaker -> Pi mic; never inject robot input."""
import argparse
import array
import math
import random
import tempfile
import wave
import ast
import base64
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'AI ADAM'))
import paho.mqtt.client as mqtt
from websockets.sync.client import connect
from src import config
from src.database_schema import normalize_search_text
from src.speech_terms import render_ipa_text, ENGLISH_TERMS
from src.tts_stream import _azure_speech_config
from src.session_speech_context import capture_pending, verify_comparison_operands, verify_functional_subject
from src.conversation.session_state import SessionState

def native_multilingual_text(text):
    # Native language spans and character spelling; no per-clip phonetic aliases.
    pattern = re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(t) for t in ENGLISH_TERMS)
                         + r'|[A-Z]{2,6})(?!\w)')
    chunks = []
    end = 0
    for match in pattern.finditer(text):
        chunks.append(f'<lang xml:lang="vi-VN">{html.escape(text[end:match.start()])}</lang>')
        term = match.group()
        spoken = html.escape(term)
        if sum(c.isupper() for c in term) >= 2:
            spoken = f'<say-as interpret-as="characters">{spoken}</say-as>'
        chunks.append(f'<lang xml:lang="en-US">{spoken}</lang>')
        end = match.end()
    chunks.append(f'<lang xml:lang="vi-VN">{html.escape(text[end:])}</lang>')
    return ''.join(chunks)

def input_processing_active(capture_log, stt_log):
    capture = re.findall(r'Voice detected!|Phrase finished|Max speech duration reached|Ignored noise burst|dropping partial phrase|dropping in-progress phrase|Microphone muted:|Cleared buffered microphone samples|Discarded phrase', capture_log)
    stt = re.findall(r'Received \d+ bytes of audio via MQTT\. Recognizing speech|STT timing:', stt_log)
    return bool((capture and capture[-1] == 'Voice detected!')
                or (stt and stt[-1] != 'STT timing:'))


def mix_stimulus_noise(path, kind, snr_db, seed=0):
    """Synthetic source SNR only; microphone/room SNR is not inferred."""
    if kind not in {'quiet', 'stationary', 'varying'} or not math.isfinite(snr_db) or not -10 <= snr_db <= 40:
        raise ValueError('Invalid noise kind or SNR outside [-10,40] dB')
    with wave.open(str(path), 'rb') as stream:
        if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate(), stream.getcomptype()) != (1, 2, 16000, 'NONE'):
            raise ValueError('Require mono PCM16 16000Hz stimulus')
        speech = array.array('h', stream.readframes(stream.getnframes()))
    if sys.byteorder != 'little':
        speech.byteswap()
    rms = math.sqrt(sum(v*v for v in speech)/len(speech)) if speech else 0
    if not rms:
        raise ValueError('Empty or silent stimulus')
    rng = random.Random(seed)
    noise = [rng.gauss(0, 1) for _ in speech] if kind != 'quiet' else [0.0]*len(speech)
    if kind == 'varying':
        noise = [v*(0.25+0.375*(1+math.sin(6*math.pi*i/len(noise)))) for i,v in enumerate(noise)]
    raw_rms = math.sqrt(sum(v*v for v in noise)/len(noise))
    scale = rms / (10**(snr_db/20)) / raw_rms if raw_rms else 0
    noise = [v*scale for v in noise]
    noise_rms = math.sqrt(sum(v*v for v in noise)/len(noise))
    values = [round(s+n) for s,n in zip(speech,noise)]
    clipped = sum(v < -32768 or v > 32767 for v in values)
    if clipped:
        raise ValueError(f'Noisy stimulus would clip {clipped} samples; not played')
    if kind != 'quiet':
        data = array.array('h', values)
        if sys.byteorder != 'little':
            data.byteswap()
        with wave.open(str(path), 'wb') as stream:
            stream.setparams((1,2,16000,0,'NONE','not compressed'))
            stream.writeframes(data.tobytes())
    return {'kind':kind, 'seed':seed, 'speech_rms':rms, 'noise_rms':noise_rms,
            'source_snr_db':20*math.log10(rms/noise_rms) if noise_rms else None,
            'clipped_samples':clipped}

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('case', choices=['local', 'cloud'])
parser.add_argument('--attempt', type=int, default=1)
parser.add_argument('--question')
parser.add_argument('--stt-terms', nargs='+')
parser.add_argument('--answer-pattern', action='append', type=re.compile)
parser.add_argument('--keep-session', action='store_true')
parser.add_argument('--expected-provider', choices=['local', 'deepseek', 'database', 'any'])
parser.add_argument('--self-check', action='store_true')
parser.add_argument('--noise', choices=['quiet','stationary','varying'], default='quiet')
parser.add_argument('--snr-db', type=float, default=15)
parser.add_argument('--expect-clarification', action='store_true')
parser.add_argument('--allow-clarification', action='store_true')
parser.add_argument('--previous-turn-id')
parser.add_argument('--pronunciation', choices=['plain', 'catalog', 'native'], default='plain')
args = parser.parse_args()
case = args.case
question = args.question or {
    'local': 'Adam ơi, ngành Công nghệ Kỹ thuật Cơ khí học trong bao lâu? Trả lời một câu.',
    'cloud': 'Adam ơi, so sánh điều khiển vòng hở và điều khiển vòng kín. Trả lời hai câu ngắn.',
}[case]
expected_provider = args.expected_provider or ('local' if case == 'local' else 'deepseek')
stt_terms = args.stt_terms or (('cong nghe ky thuat co khi', 'bao lau') if case == 'local' else ('vong ho', 'vong kin'))

def route_matches(text):
    if expected_provider == 'database':
        return bool(re.search(r'\[Retrieval\].*sources=[1-9]', text)) and not re.search(r'\[LLM Router\] provider=(?!local;)', text)
    return expected_provider == 'any' or f'[LLM Router] provider={expected_provider};' in text


def normalize_case_query(text):
    # Numeric equivalence only for the tested joint-count phrase; preserve raw logs.
    return re.sub(r'\bhai\s+khop\b', '2 khop', normalize_search_text(text))

def query_matches(line):
    return line.startswith('[Voice STT] voice_query accepted:') and all(
        normalize_case_query(term) in normalize_case_query(line) for term in stt_terms)

def latest_query_matches(text):
    accepted = [line for line in text.splitlines()
                if line.startswith('[Voice STT] voice_query accepted:')]
    return bool(accepted and query_matches(accepted[-1]))

def target_log(text):
    selected = []
    started = False
    for line in text.splitlines(keepends=True):
        if line.startswith('[Voice STT] voice_query accepted:'):
            if started:
                break
            started = query_matches(line)
        if started:
            selected.append(line)
    return ''.join(selected)

def latest_evidence_turn(text):
    turns = re.findall(r'\[(?:TURN|CLARIFY) EVIDENCE\][^\n]*?\bturn_id=(\S+)', text)
    return turns[-1] if turns else None

def clarification_matches(query, answer):
    first = verify_comparison_operands(query, '') or verify_functional_subject(query, '')
    if not first:
        return False
    second = verify_comparison_operands(query, first)
    pending = capture_pending(SessionState(session_id='observer'), query, answer)
    return bool(pending and pending['heard_term'].casefold() in
                {slot.casefold() for slot in (first, second) if slot})

if args.self_check:
    from xml.etree import ElementTree as ET
    native = native_multilingual_text('IoT và AIoT; ai hỏi Python < 2?')
    node = ET.fromstring('<root>' + native + '</root>')
    assert ''.join(node.itertext()) == 'IoT và AIoT; ai hỏi Python < 2?'
    assert [x.text for x in node.iter('say-as')] == ['IoT', 'AIoT']
    assert latest_evidence_turn('[TURN EVIDENCE] session_id=s turn_id=turn_1 raw=x\n[CLARIFY EVIDENCE] session_id=s turn_id=turn_2 raw=y') == 'turn_2'
    assert latest_evidence_turn('no accepted turn') is None
    assert normalize_case_query('hai khớp') == normalize_case_query('2 khớp')
    assert normalize_case_query('ba khớp') != normalize_case_query('2 khớp')
    assert input_processing_active('Voice detected!', '')
    assert not input_processing_active('Voice detected!\nPhrase finished', '')
    assert not input_processing_active('Voice detected!\nIgnored noise burst', '')
    assert not input_processing_active('Voice detected!\nMax speech duration reached', '')
    assert not input_processing_active('Voice detected!\nMicrophone muted:', '')
    assert input_processing_active('', 'Received 120 bytes of audio via MQTT. Recognizing speech...')
    assert not input_processing_active('', 'Received 120 bytes of audio via MQTT. Recognizing speech...\nSTT timing:')
    assert not input_processing_active('Cleared buffered microphone samples', '')
    with tempfile.TemporaryDirectory() as directory:
        paths = [Path(directory)/f'{i}.wav' for i in range(4)]
        pcm = array.array('h', (round(1000*math.sin(2*math.pi*220*i/16000)) for i in range(1600)))
        if sys.byteorder != 'little': pcm.byteswap()
        for path in paths:
            with wave.open(str(path),'wb') as stream:
                stream.setparams((1,2,16000,0,'NONE','not compressed'))
                stream.writeframes(pcm.tobytes())
        before=paths[0].read_bytes()
        assert mix_stimulus_noise(paths[0],'quiet',15)['source_snr_db'] is None
        assert paths[0].read_bytes()==before
        for path,kind in zip(paths[1:3],('stationary','varying')):
            assert abs(mix_stimulus_noise(path,kind,15)['source_snr_db']-15)<1e-9
        mix_stimulus_noise(paths[3],'stationary',15)
        assert paths[1].read_bytes()==paths[3].read_bytes()
        try: mix_stimulus_noise(paths[0],'stationary',float('nan'))
        except ValueError: pass
        else: raise AssertionError('Nonfinite SNR accepted')
    first = '[Voice STT] voice_query accepted: '+repr(' '.join(stt_terms))+'\n'
    unrelated = '[Voice STT] voice_query accepted: unrelated ambient speech\n'
    assert query_matches(first)
    assert not query_matches('[AI ADAM] response: '+first)
    assert latest_query_matches(first+'response\n')
    assert not latest_query_matches(first+unrelated)
    assert target_log(unrelated+first+'target response\n'+unrelated+'ambient response\n') == first+'target response\n'
    assert target_log(unrelated) == ''
    if expected_provider == 'database':
        assert route_matches('[Retrieval] intent=structured; sources=1')
        assert not route_matches('[Retrieval] sources=1\n[LLM Router] provider=deepseek;')
        assert not route_matches('[Retrieval] sources=0')
    for term in ('rader', 'Cader'):
        query = f'{term} khác plc ở vai trò nào? trả lời 2 câu ngắn'
        assert clarification_matches(query, f'Bạn nói lại giúp Adam "{term}" là gì nhé, nghe chưa rõ thuật ngữ.')
        assert not clarification_matches(query, 'Bạn nói lại giúp Adam "radar" là gì nhé, nghe chưa rõ thuật ngữ.')
        assert not clarification_matches(query, 'Bạn nói lại giúp Adam "khác" là gì nhé, nghe chưa rõ thuật ngữ.')
        assert not clarification_matches(query, f'Adam hiểu "{term}" là thuật ngữ.')
    assert not clarification_matches('rader khác cnc ở vai trò nào?', 'Bạn nói lại giúp Adam "plc" là gì nhé, nghe chưa rõ thuật ngữ.')
    functional = 'thân hỗ trợ lập trình trí tuệ nhân tạo cho robot như thế nào? nói một câu ngắn'
    assert clarification_matches(functional, 'Bạn nói lại giúp Adam "thân" là gì nhé, nghe chưa rõ thuật ngữ.')
    assert not clarification_matches(functional, 'Bạn nói lại giúp Adam "Python" là gì nhé, nghe chưa rõ thuật ngữ.')
    print('PASS: target boundaries and clarification quotes actual comparison operand or functional subject')
    raise SystemExit(0)
out = ROOT / '.ai-flow/artifacts/synthetic_e2e_20261027' / f'{case}_{args.attempt}'
out.mkdir(parents=True, exist_ok=False)
(out / 'question.txt').write_text(question)
key, region = _azure_speech_config() or ('', '')
assert key and region, 'Azure Speech is required to generate the test voice'
speech_text = render_ipa_text(question) if args.pronunciation == 'catalog' else html.escape(question)
assert speech_text is not None, 'Question contains unsupported catalog pronunciation'
voice = 'vi-VN-HoaiMyNeural'
if args.pronunciation == 'native':
    voice = 'en-US-AvaMultilingualNeural'
    speech_text = native_multilingual_text(question)
ssml = f'<speak version="1.0" xml:lang="vi-VN"><voice name="{voice}">{speech_text}</voice></speak>'
(out / 'question.ssml').write_text(ssml)
mp3_data = None
for download_attempt in range(5):
    try:
        request = urllib.request.Request(
            f'https://{region}.tts.speech.microsoft.com/cognitiveservices/v1',
            data=ssml.encode(), method='POST', headers={
                'Ocp-Apim-Subscription-Key': key, 'Content-Type': 'application/ssml+xml',
                'X-Microsoft-OutputFormat': 'audio-16khz-128kbitrate-mono-mp3',
            })
        with urllib.request.urlopen(request, timeout=30) as response:
            mp3_data = response.read()
            if mp3_data:
                break
    except Exception as synth_err:
        if download_attempt == 4:
            raise
        time.sleep(1.0)
(out / 'question.mp3').write_bytes(mp3_data)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(out / 'question.mp3'), '-af', 'volume=0.5', '-ar', '16000', '-ac', '1', str(out / 'question.wav')], check=True)
noise_metadata = mix_stimulus_noise(out/'question.wav', args.noise, args.snr_db)
(out/'stimulus_noise.json').write_text(json.dumps(noise_metadata, indent=2))
log_path = ROOT / '.ai-flow/artifacts/live_setup_20261027/backend.log'
log_start = log_path.stat().st_size
voice_log_path = ROOT / 'log/voice_listener.log'
voice_log_start = voice_log_path.stat().st_size if voice_log_path.exists() else 0
if not args.keep_session:
    subprocess.run(['systemctl', '--user', 'restart', 'adam-backend'], check=True)
for _ in range(90):
    try:
        with urllib.request.urlopen('http://127.0.0.1:8008/status', timeout=1) as response:
            state = json.load(response)
        if not state.get('speaking') and not state.get('thinking'): break
    except OSError:
        pass
    time.sleep(1)
else:
    raise RuntimeError('Backend did not become ready')

started = time.monotonic()
started_epoch = time.time()
lock = threading.Lock()
stop = threading.Event()
subscribed = threading.Event()
events = []
outputs = {}
acks = {}
ws_events = []
mic_count = 0
vision_count = 0
target_message_ids = set()
output_count = 0

def record(kind, data):
    with lock:
        events.append({'elapsed_s': round(time.monotonic()-started, 3), 'kind': kind, 'data': data})

def on_connect(client, userdata, flags, reason, properties):
    client.subscribe([(topic, 1) for topic in (
        'robot/audio/input', 'robot/audio/output', 'robot/audio/ack', 'robot/vision/detections')])

def on_message(client, userdata, message):
    global mic_count, vision_count, output_count
    try:
        if message.topic == 'robot/audio/input':
            mic_count += 1
            (out / f'microphone_{mic_count}.wav').write_bytes(message.payload)
            record('mic', {'bytes': len(message.payload), 'file': f'microphone_{mic_count}.wav'})
        elif message.topic == 'robot/vision/detections':
            vision_count += 1
        else:
            data = json.loads(message.payload)
            message_id = data.get('message_id', '')
            if message.topic == 'robot/audio/output':
                audio = base64.b64decode(data.pop('audio_b64'), validate=True)
                data['audio_sha256'] = hashlib.sha256(audio).hexdigest()
                data['bytes'] = len(audio)
                outputs[message_id] = data
                output_count += 1
                (out / f'output_{output_count}.mp3').write_bytes(audio)
                current_log = log_path.read_bytes()[log_start:].decode(errors='replace')
                data['target_turn'] = latest_query_matches(current_log)
                if data['target_turn']:
                    target_message_ids.add(message_id)
                record('output', data)
            else:
                acks.setdefault(message_id, []).append(data.get('status'))
                record('ack', data)
    except Exception as exc:
        record('observer_error', {'type': type(exc).__name__})

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.on_subscribe = lambda *unused: subscribed.set()
client.on_message = on_message
client.connect(config.MQTT_BROKER_IP, config.MQTT_PORT, 30)
client.loop_start()
assert subscribed.wait(10), 'MQTT observer subscription timed out'

def observe_ws():
    try:
        with connect('ws://127.0.0.1:8765', open_timeout=8) as ws:
            while not stop.is_set():
                try:
                    data = json.loads(ws.recv(timeout=1))
                except TimeoutError:
                    continue
                ws_events.append(data)
                record('ws', data)
    except Exception as exc:
        record('observer_error', {'type': type(exc).__name__})

thread = threading.Thread(target=observe_ws, daemon=True)
thread.start()
time.sleep(1)
print(f'PLAY on Pi ALSA {case}: {question}', flush=True)
ssh_options = ['-i', str(Path.home()/'.ssh/adam_pi5_ed25519'),
    '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', '-o', 'StrictHostKeyChecking=yes',
    '-o', 'HostKeyAlias=robot-pi5', '-o', 'UserKnownHostsFile='+str(ROOT/'.ai-flow/artifacts/live_setup_20261027/known_hosts')]
remote = f'/tmp/adam_synthetic_{case}_{args.attempt}.wav'
b64_content = base64.b64encode((out/'question.wav').read_bytes()).decode('ascii')
chunk_size = 65536
for i in range(0, len(b64_content), chunk_size):
    chunk = b64_content[i:i+chunk_size]
    op = '>' if i == 0 else '>>'
    subprocess.run(['ssh', '-tt', *ssh_options, 'pi5@'+config.MQTT_BROKER_IP,
        f'echo -n "{chunk}" | base64 -d {op} {remote}'], check=True, timeout=30)
# Direct ALSA playback keeps the audio-service microphone running. Publishing
# this stimulus to robot/audio/output would mute it and invalidate the trial.
# Start an independent acoustic trial with a fresh production mic stream;
# otherwise an ambient phrase begun before backend restart can swallow the prompt.
if not args.keep_session:
    subprocess.run(['ssh', '-tt', *ssh_options, 'pi5@'+config.MQTT_BROKER_IP,
        'sudo -n systemctl restart audio-service'], check=True, timeout=30)
    time.sleep(4)
# A prior ambient packet may still be in STT while HTTP reports idle.
# Wait for a quiet window so the stimulus cannot overlap that response.
quiet_since = time.monotonic()
activity_count = (mic_count, output_count)
ready_deadline = quiet_since + 90
readiness_failure = 'No six-second idle window before stimulus'
while time.monotonic() < ready_deadline:
    with urllib.request.urlopen('http://127.0.0.1:8008/status', timeout=5) as response:
        state = json.load(response)
    current_count = (mic_count, output_count)
    capture_log = subprocess.check_output(['ssh', '-tt', *ssh_options, 'pi5@'+config.MQTT_BROKER_IP,
        'journalctl -u audio-service -n 100 --no-pager -o cat'], text=True, timeout=10)
    stt_log = voice_log_path.read_bytes()[-32768:].decode(errors='replace') if voice_log_path.exists() else ''
    if (state.get('thinking') or state.get('speaking') or current_count != activity_count
            or input_processing_active(capture_log, stt_log)):
        quiet_since = time.monotonic()
        ready_deadline = max(ready_deadline, quiet_since + 90)
    activity_count = current_count
    if time.monotonic() - quiet_since >= 6:
        latest_turn = latest_evidence_turn(stt_log)
        readiness_failure = (
            f'Previous turn changed: expected {args.previous_turn_id}, observed {latest_turn}'
            if args.previous_turn_id and latest_turn != args.previous_turn_id else None
        )
        break
    time.sleep(0.5)
if readiness_failure:
    stop.set()
    client.disconnect()
    client.loop_stop()
    thread.join(timeout=3)
    (out/'readiness_failure.json').write_text(json.dumps({'verdict':'INVALID_TRIAL',
        'reason':readiness_failure, 'events':events}, ensure_ascii=False, indent=2))
    raise RuntimeError(readiness_failure + '; stimulus not played')
dependency_log_start = voice_log_path.stat().st_size if voice_log_path.exists() else 0
record('stimulus', {'source':'Pi ALSA speaker', 'remote_file':remote, 'software_gain':0.5})
subprocess.run(['ssh', '-tt', *ssh_options, 'pi5@'+config.MQTT_BROKER_IP,
    'aplay -q -D plughw:CARD=sndrpigooglevoi,DEV=0 '+remote], check=True, timeout=40)
print('Pi playback finished; waiting for microphone/STT/answer/ACK', flush=True)
completed = False
captured_screen = False
try:
    deadline = time.monotonic() + 210
    while time.monotonic() < deadline:
        text = log_path.read_bytes()[log_start:].decode(errors='replace')
        if not captured_screen and any('playing' in acks.get(mid, []) for mid in list(target_message_ids)):
            time.sleep(1)
            adb_path = str(Path.home()/'.local/share/android-sdk/platform-tools/adb')
            with (out/'tablet_during_speech.png').open('wb') as screenshot:
                subprocess.run([adb_path, 'exec-out', 'screencap', '-p'], stdout=screenshot, check=True, timeout=10)
            captured_screen = True
        target_text = target_log(text)
        route_ok = route_matches(target_text)
        turn_done = 'Pi đã phát xong toàn bộ các segment âm thanh trong turn.' in target_text
        if route_ok and turn_done and target_message_ids and all('played' in acks.get(mid, []) for mid in list(target_message_ids)):
            time.sleep(3)
            if all('played' in acks.get(mid, []) for mid in list(target_message_ids)):
                completed = True
                break
        time.sleep(0.5)
finally:
    stop.set()
    client.disconnect()
    client.loop_stop()
    thread.join(timeout=3)

backend = log_path.read_bytes()[log_start:].decode(errors='replace')
(out / 'backend.log').write_text(backend)
backend = target_log(backend)
(out / 'target_backend.log').write_text(backend)
voice_log = voice_log_path.read_bytes()[voice_log_start:].decode(errors='replace')
(out / 'voice_listener.log').write_text(voice_log)
evidence_lines = [line for line in voice_log.splitlines()
                  if ('[TURN EVIDENCE]' in line or '[CLARIFY EVIDENCE]' in line)
                  and all(normalize_case_query(term) in normalize_case_query(line) for term in stt_terms)]
turn_ids = sorted(set(re.findall(r'\bturn_id=(\S+)', '\n'.join(evidence_lines))))
session_ids = sorted(set(re.findall(r'\bsession_id=(\S+)', '\n'.join(evidence_lines))))
observed_message_ids = list(outputs)
outputs = {mid: data for mid, data in outputs.items() if mid in target_message_ids}
(out / 'events.json').write_text(json.dumps(events, ensure_ascii=False, indent=2))
adb = str(Path.home() / '.local/share/android-sdk/platform-tools/adb')
pid = subprocess.check_output([adb, 'shell', 'pidof', 'com.example.apptest'], text=True).strip().split()[0]
tablet = subprocess.check_output([adb, 'logcat', '-d', '--pid='+pid, '-s', 'flutter:I'], text=True)
(out / 'tablet.log').write_text(tablet)
pi_journal = subprocess.check_output(['ssh', '-tt', *ssh_options, 'pi5@'+config.MQTT_BROKER_IP,
    'sudo -n journalctl -u audio-service --since @'+str(int(started_epoch))+' --no-pager -o short-iso'], text=True, timeout=20)
(out/'pi_audio.log').write_text(pi_journal)
pi_health = subprocess.run(['ssh', '-tt', *ssh_options, 'pi5@'+config.MQTT_BROKER_IP,
    'systemctl is-active audio-service adam-vision mosquitto; vcgencmd get_throttled'], capture_output=True, text=True, timeout=15)
(out/'pi_health.log').write_text(pi_health.stdout)

subtitles = [e for e in ws_events if e.get('type') == 'subtitle' and e.get('message_id') in outputs and e.get('text')]
answer = ' '.join(dict.fromkeys(e['text'] for e in subtitles))
providers_seen = sorted(set(re.findall(r'\[LLM Router\] provider=(\w+);', backend)))
(out / 'answer.txt').write_text(answer)
checks = {
    'acoustic_mic_input': mic_count > 0,
    'no_observer_errors': not any(event['kind']=='observer_error' for event in events),
    'stt_query_accepted': 'voice_query accepted:' in backend,
    'stt_matches_case_intent': any(
        all(normalize_case_query(term) in normalize_case_query(line) for term in stt_terms)
        for line in backend.splitlines() if 'voice_query accepted:' in line),
    'no_cloud_fallback': 'fallback về Qwen local' not in backend,
    'vision_packets': vision_count > 0,
    'pi_services_healthy': pi_health.returncode == 0 and pi_health.stdout.splitlines()[:3] == ['active'] * 3 and 'throttled=0x0' in pi_health.stdout,
    'answer_audio_present': bool(outputs),
    'target_outputs_logged': bool(outputs) and all(mid in backend for mid in outputs),
    'target_terminal_before_next_query': 'Pi đã phát xong toàn bộ các segment âm thanh trong turn.' in backend,
    'all_speaker_acks': bool(outputs) and all({'queued','playing','played'} <= set(acks.get(mid, [])) for mid in outputs),
    'all_native_azure_timelines': bool(subtitles) and all(
        e.get('timing', {}).get('source') == 'azure' and e['timing'].get('words') and e['timing'].get('visemes')
        and e['timing'].get('audio_sha256') == outputs[e['message_id']]['audio_sha256'] for e in subtitles),
    'tablet_completed_all_segments': bool(outputs) and all(
        any('Subtitle completed:' in line and mid in line for line in tablet.splitlines()) for mid in outputs),
    'tablet_native_playback_all_segments': bool(outputs) and all(
        any('Subtitle timed playback started:' in line and mid in line for line in tablet.splitlines()) for mid in outputs),
    'mouth_open_and_closed': bool(outputs) and all(
        {True, False} <= {e.get('active') for e in ws_events if e.get('type')=='mouth' and e.get('message_id')==mid} for mid in outputs),
    'answer_content': (all(pattern.search(answer) for pattern in args.answer_pattern) if args.answer_pattern else
        bool(re.search(r'4[,.]5|bốn.*(?:rưỡi|nửa)', answer, re.I)) if case=='local'
        else all(term in answer.lower() for term in ('vòng hở','vòng kín','phản hồi'))),
    'completed_before_timeout': completed,
}
if args.previous_turn_id:
    dependency_log = voice_log_path.read_bytes()[dependency_log_start:].decode(errors='replace')
    accepted_after_precheck = [line for line in dependency_log.splitlines()
                              if 'voice_query accepted:' in line]
    checks['dependent_first_accepted_query_matches'] = bool(
        accepted_after_precheck and all(
            normalize_case_query(term) in normalize_case_query(accepted_after_precheck[0])
            for term in stt_terms
        )
    )
    (out/'dependency_voice.log').write_text(dependency_log)
clarified = False
if args.expect_clarification or args.allow_clarification:
    accepted = next((line.split('accepted:', 1)[1].strip() for line in backend.splitlines()
                     if query_matches(line)), None)
    actual_query = ast.literal_eval(accepted) if accepted else ''
    clarified = clarification_matches(actual_query, answer)
    if args.expect_clarification or not checks['answer_content']:
        checks['answer_content'] = clarified
    if args.expect_clarification or clarified:
        checks['clarifies_actual_comparison_operand'] = clarified
if expected_provider != 'any':
    checks['expected_route'] = route_matches(backend) if expected_provider == 'database' else providers_seen == [expected_provider]
    if expected_provider in ('local', 'database'):
        checks['local_has_db_sources'] = bool(re.search(r'\[Retrieval\].*sources=[1-9]', backend))
        checks['no_deepseek_answer_for_db'] = 'deepseek' not in providers_seen
    else:
        checks['cloud_internal_context_excluded'] = 'internal_context_sent=false' in backend
segmented_ids = [mid for mid in outputs if mid.startswith('seg_turn_')]
if segmented_ids:
    checks['audio_request_ids_match'] = all(any(mid.startswith('seg_'+tid+'_') for tid in turn_ids) for mid in segmented_ids)
result = {'case': case, 'label':'SYNTHETIC_ACOUSTIC', 'stimulus_source':'Pi ALSA speaker', 'question':question, 'answer':answer,
          'pronunciation': args.pronunciation,
          'stimulus_noise': noise_metadata,
          'expected_provider': expected_provider, 'providers_seen': providers_seen,
          'session_ids': session_ids,
          'turn_ids': turn_ids,
          'expect_clarification': args.expect_clarification,
          'allow_clarification': args.allow_clarification,
          'disposition': 'clarification' if clarified else 'answer',
          'answer_patterns': [pattern.pattern for pattern in args.answer_pattern or []],
          'microphone_packets':mic_count, 'vision_packets':vision_count,
          'observed_message_ids': observed_message_ids,
          'message_ids':list(outputs), 'checks':checks,
          'verdict':'PASS' if all(checks.values()) else 'CHANGES_REQUIRED'}
(out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
sys.exit(0 if all(checks.values()) else 1)
