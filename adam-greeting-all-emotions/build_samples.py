import hashlib
import html
import json
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, '/home/tinle/DATN/robot_service/AI ADAM')
from src import tts_stream
# Export-only timeout for the full greeting; production settings stay unchanged.
tts_stream.EDGE_TTS_TIMEOUT_PER_ATTEMPT = 35.0
from src.tts_stream import download_tts
from src.user_affect import EMOTION_VOICE_STYLES, get_voice_style_for_emotion

OUT = Path(__file__).resolve().parent
CACHE = OUT / '.cache'
CACHE.mkdir(exist_ok=True)
VOICE = 'vi-VN-NamMinhNeural'
TEXT = 'Dạ xin chào! Em là Adam, Trợ lý ảo của Khoa Công nghệ Cơ khí IUH. Em có thể giúp gì cho anh/chị hôm nay ạ?'
LABELS = dict(NORMAL='Bình thường', THINKING='Suy nghĩ', FOCUSED='Tập trung', ATTENTIVE='Chú ý', EXPLAINING='Giải thích', SCRUTINIZING='Xem xét kỹ', SLEEPY='Buồn ngủ', WELCOMING='Chào đón', HAPPY='Vui', BIG_SMILE='Cười tươi', ENCOURAGING='Động viên', CELEBRATING='Chúc mừng', WINKING='Nháy mắt', SURPRISED='Ngạc nhiên', EMPATHETIC='Đồng cảm', REASSURING='Trấn an', SAD='Buồn', CURIOUS='Tò mò', SPEECHLESS='Không nói nên lời', SWEATING='Bối rối', REFUSING='Từ chối', CRYING='Khóc', ANGRY='Giận', SUPER_ANGRY='Rất giận', EYE_ROLL='Đảo mắt', DIZZY='Chóng mặt', GRATEFUL='Biết ơn', HOPEFUL='Hy vọng', ENTHUSIASTIC='Hào hứng', RELIEVED='Nhẹ nhõm', EUREKA='Chợt hiểu', LAUGHING='Cười lớn', MISCHIEVOUS='Tinh nghịch', FRIENDLY='Thân thiện', PLAYFUL='Vui đùa', LISTENING='Lắng nghe', ACKNOWLEDGING='Ghi nhận', SHY='Ngại ngùng', EMBARRASSED='Xấu hổ', FEARFUL='Sợ hãi', DISGUSTED='Khó chịu', PUZZLED='Khó hiểu', DETERMINED='Quyết tâm', SKEPTICAL='Hoài nghi', AMAZED='Kinh ngạc', CALM='Bình tĩnh', PROCESSING='Đang xử lý', BORED='Chán', CAUTIOUS='Thận trọng', OVERLOADED='Quá tải')
order = ['NORMAL', 'HAPPY', 'SAD', 'SURPRISED'] + [x for x in EMOTION_VOICE_STYLES if x not in {'NORMAL', 'HAPPY', 'SAD', 'SURPRISED'}]
assert len(order) == len(set(order)) == len(EMOTION_VOICE_STYLES) == 50
assert set(order) == set(LABELS)
styles = {name: get_voice_style_for_emotion(name) for name in order}
assert all(style.volume == '+0%' for style in styles.values())

def probe(path):
    result = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-show_entries', 'stream=codec_name,sample_rate,channels', '-of', 'json', str(path)], capture_output=True, text=True, check=True)
    info = json.loads(result.stdout)
    assert info['streams'][0]['codec_name'] == 'mp3' and info['streams'][0]['sample_rate'] == '24000' and info['streams'][0]['channels'] == 1
    duration = float(info['format']['duration'])
    assert duration > 0
    return duration

def decoded_duration(path):
    result = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), '-f', 's16le', '-acodec', 'pcm_s16le', '-ar', '24000', '-ac', '1', 'pipe:1'], capture_output=True, check=True)
    assert result.stdout and not result.stderr
    return len(result.stdout) / (24000 * 2)

def synthesize(style):
    key = hashlib.sha256(json.dumps([VOICE, TEXT, asdict(style)], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]
    target = CACHE / f'{key}.mp3'
    if target.exists():
        try:
            probe(target)
            return target
        except (subprocess.CalledProcessError, AssertionError, ValueError):
            target.unlink()
    for attempt in range(2):
        audio, meta = download_tts(TEXT, voice_style=style, provider='edge_tts', allow_fallback=False, return_meta=True)
        if audio:
            assert meta['voice'] == VOICE and meta['provider'] == 'edge_tts' and meta['status'] == 'success'
            target.write_bytes(audio)
            assert probe(target) > 2
            return target
        print(f'RETRY PROFILE {style.rate} {style.pitch}: {attempt + 1}/2', flush=True)
    raise RuntimeError(f'Edge synthesis failed: {style}')

unique = list(dict.fromkeys(styles.values()))
print(f'Start: 50 emotions, {len(unique)} unique profiles; voice={VOICE}', flush=True)
cache = {}
failures = []
with ThreadPoolExecutor(max_workers=2) as pool:
    futures = {pool.submit(synthesize, style): style for style in unique}
    for future in as_completed(futures):
        style = futures[future]
        try:
            cache[style] = future.result()
            print(f'PROGRESS {len(cache)}/{len(unique)}: {style.rate} {style.pitch}', flush=True)
        except Exception as exc:
            failures.append({'style': asdict(style), 'error': type(exc).__name__})
            print(f'PROFILE FAILED: {style}', flush=True)
if failures:
    (OUT / 'failures.json').write_text(json.dumps(failures, ensure_ascii=False, indent=2) + '\n')
    raise RuntimeError('Profiles missing; rerun reuses completed cache')

samples = []
for index, emotion in enumerate(order, 1):
    style = styles[emotion]
    target = OUT / f'{index:02d}-{emotion}.mp3'
    shutil.copyfile(cache[style], target)
    probe(target)
    duration = decoded_duration(target)
    samples.append({'index': index, 'emotion': emotion, 'label_vi': LABELS[emotion], 'file': target.name, 'voice': VOICE, 'provider': 'edge_tts', 'style': asdict(style), 'duration_seconds': duration, 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()})
assert len(samples) == 50 and len({x['file'] for x in samples}) == 50
assert len({x['sha256'] for x in samples}) == len(unique)

gap = CACHE / 'gap.mp3'
subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'anullsrc=r=24000:cl=mono', '-t', '0.7', '-c:a', 'libmp3lame', '-b:a', '48k', str(gap)], check=True)
probe(gap)
gap_seconds = decoded_duration(gap)
concat = []
position = 0.0
for sample in samples:
    sample['combined_start_seconds'] = round(position, 3)
    concat.append(f"file '{(OUT / sample['file']).as_posix()}'")
    position += sample['duration_seconds']
    if sample is not samples[-1]:
        concat.append(f"file '{gap.as_posix()}'")
        position += gap_seconds
(CACHE / 'concat.txt').write_text('\n'.join(concat) + '\n')
combined = OUT / 'ADAM-50-cam-xuc.mp3'
subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(CACHE / 'concat.txt'), '-af', 'asetpts=N/SR/TB', '-c:a', 'libmp3lame', '-b:a', '128k', str(combined)], check=True)
probe(combined)
combined_duration = decoded_duration(combined)
assert abs(combined_duration - position) < 1 / 24000
manifest = {'voice': VOICE, 'provider': 'edge_tts', 'text': TEXT, 'context': 'Base robot emotion profiles, no user-affect override; preview only, no robot playback.', 'emotion_count': 50, 'unique_voice_styles': len(unique), 'combined_file': combined.name, 'combined_duration_seconds': combined_duration, 'samples': samples}
(OUT / 'samples.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
esc = html.escape
cards = []
for sample in samples:
    style = sample['style']
    cards.append(f'<section><h2>{sample["index"]:02d}. {esc(sample["label_vi"])} <small>{sample["emotion"]}</small></h2><p>Tốc độ {style["rate"]}; cao độ {style["pitch"]}; âm lượng {style["volume"]}.</p><audio controls preload="none" aria-label="{esc(sample["label_vi"])}" src="{sample["file"]}"></audio> <a href="{sample["file"]}" download>Tải MP3</a></section>')
page = f'''<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Adam — 50 biểu cảm</title><style>body{{font:17px system-ui;max-width:850px;margin:32px auto;padding:0 16px;background:#f6f7fa;color:#17202a}}section{{background:white;padding:16px;margin:14px 0;border-radius:12px}}h2{{font-size:20px}}small{{font-size:13px;color:#52606d}}audio{{width:min(100%,560px)}}a{{color:#0759b7}}</style><h1>Adam — câu chào với 50 biểu cảm</h1><p>Giọng duy nhất: <strong>{VOICE}</strong>. 50 biểu cảm dùng 25 profile giọng; profile trùng nhau có cùng audio. Nhãn như “khóc”, “cười” là tên biểu cảm, không có thêm tiếng khóc/cười trong bản ghi.</p><blockquote>{esc(TEXT)}</blockquote><h2>Nghe toàn bộ, theo thứ tự 01–50</h2><audio controls preload="none" src="{combined.name}" aria-label="Toàn bộ 50 biểu cảm"></audio><p><a href="{combined.name}" download>Tải bản ghép MP3</a> · <a href="samples.json">Xem thông số và mốc thời gian</a></p>{''.join(cards)}</html>'''
(OUT / 'index.html').write_text(page, encoding='utf-8')
zip_path = OUT.parent / 'adam-greeting-all-emotions.zip'
with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as archive:
    for path in [OUT / 'index.html', OUT / 'samples.json', combined, *[OUT / s['file'] for s in samples]]:
        archive.write(path, arcname=OUT.name + '/' + path.name)
(OUT / 'failures.json').unlink(missing_ok=True)
print(json.dumps({'status': 'complete', 'samples': len(samples), 'unique_profiles': len(unique), 'combined_seconds': combined_duration, 'html': str(OUT / 'index.html'), 'zip': str(zip_path)}, ensure_ascii=False), flush=True)
