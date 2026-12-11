from pathlib import Path
import numpy as np
import subprocess
import sys
import urllib.request
from unittest.mock import Mock, patch

ROOT = Path('/var/www/sakiglobal')
sys.path.insert(0, str(ROOT))
from services.elevenlabs import synthesize_speech

def ffmpeg(data, *opts):
    return subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', *opts], input=data,
                          capture_output=True, check=True, timeout=5).stdout

tone = (np.sin(np.arange(8000) * 0.09) * 0.25).astype('<f4')
pcm = np.concatenate([tone, np.zeros(16000, dtype='<f4'), tone[:1280]])
mp3 = ffmpeg(pcm.tobytes(), '-f', 'f32le', '-ar', '16000', '-ac', '1', '-i', 'pipe:0',
             '-ar', '44100', '-c:a', 'libmp3lame', '-f', 'mp3', 'pipe:1')
for model, suffix in [('eleven_v3', ' [short pause]'), ('eleven_turbo_v2_5', ' <break time="0.5s" />')]:
    with patch('services.elevenlabs.requests.post', return_value=Mock(status_code=200, content=mp3)) as post:
        result = synthesize_speech('synthetic', voice_id='synthetic', text='试听。', model_id=model, voice_settings={})
        assert post.call_args.kwargs['json']['text'] == '试听。' + suffix
    if model == 'eleven_v3':
        samples = ffmpeg(result, '-f', 'mp3', '-i', 'pipe:0', '-ar', '16000', '-ac', '1', '-f', 'f32le', 'pipe:1')
        waveform = np.frombuffer(samples, dtype='<f4')
        duration = len(waveform) / 16000
        assert 0.72 < duration < 0.92 and np.max(np.abs(waveform[-1600:])) < 0.005, duration
        print('PASS v3 trim + decode', round(duration, 3), 's')
    else:
        assert result == mp3
        print('PASS Turbo original audio')
for lang, phrase in [('zh-CN', '剪去多余的尾音'), ('ja', '余分な音をカット'), ('en', 'trims the remaining audio')]:
    req = urllib.request.Request('https://hellosaki.com/guide?verify=tts-tail-20261211-'+lang, headers={'Accept-Language': lang})
    with urllib.request.urlopen(req, timeout=15) as response:
        html = response.read().decode()
    assert f'lang="{lang}"' in html[:200] and phrase in html.split('id="voice"', 1)[1].split('</section>', 1)[0], lang
    print('PASS public guide', lang)
