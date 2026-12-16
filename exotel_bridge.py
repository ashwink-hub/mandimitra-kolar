import asyncio
import base64
import io
import json
import os
import struct
import subprocess
import wave
from aiohttp import web
import imageio_ffmpeg
import requests

GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
N8N_WEBHOOK_URL = "https://lokiodinsonn.app.n8n.cloud/webhook/mandimitra-farmer"
FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()

SAMPLE_RATE = 8000
CHUNK_BYTES = 3200          # 100 ms of 8kHz 16-bit mono PCM (multiple of 320)
SILENCE_RMS_THRESHOLD = 450
SILENCE_CHUNKS_TO_END = 13  # ~1.3s pause ends farmer's turn
MIN_SPEECH_CHUNKS = 5       # Ignore short clicks/coughs < 0.5s
BARGE_IN_RMS = 900          # Louder threshold while bot speaks so echo doesn't self-interrupt


def rms_16bit(pcm: bytes) -> float:
    count = len(pcm) // 2
    if count == 0:
        return 0.0
    samples = struct.unpack(f"<{count}h", pcm[: count * 2])
    return (sum(s * s for s in samples) / count) ** 0.5


def pcm_to_wav_bytes(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)
    return buf.getvalue()


def mp3_bytes_to_8k_pcm(mp3_bytes: bytes) -> bytes:
    proc = subprocess.run(
        [
            FFMPEG_EXE, "-hide_banner", "-loglevel", "error",
            "-i", "pipe:0",
            "-f", "s16le", "-acodec", "pcm_s16le",
            "-ac", "1", "-ar", str(SAMPLE_RATE),
            "pipe:1",
        ],
        input=mp3_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    pcm = proc.stdout
    rem = len(pcm) % 320
    if rem:
        pcm += b"\x00" * (320 - rem)
    return pcm


def transcribe_pcm_tamil(pcm: bytes) -> str:
    wav_data = pcm_to_wav_bytes(pcm)
    resp = requests.post(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
        files={"file": ("caller.wav", wav_data, "audio/wav")},
        data={
            "model": "whisper-large-v3-turbo",
            "language": "ta",
            "response_format": "json",
        },
        timeout=25,
    )
    resp.raise_for_status()
    return resp.json().get("text", "").strip()


def run_turn_sync(session_id: str, pcm: bytes) -> bytes | None:
    transcript = transcribe_pcm_tamil(pcm)
    print(f"[{session_id}] Farmer: {transcript}", flush=True)
    if not transcript or len(transcript) < 2:
        return None

    res = requests.post(
        N8N_WEBHOOK_URL,
        json={"session_id": session_id, "text": transcript},
        timeout=30,
    )
    res.raise_for_status()
    data = res.json()
    reply = data.get("reply", "")
    tts_url = data.get("tts_url", "")
    print(f"[{session_id}] MandiMitra: {reply}", flush=True)

    if not tts_url:
        return None
    mp3 = requests.get(tts_url, timeout=25).content
    return mp3_bytes_to_8k_pcm(mp3)


def fetch_greeting_pcm() -> bytes:
    url = (
        "https://mandimitra-kolar.onrender.com/demo/api/tts?lang=ta&text="
        + requests.utils.quote("வணக்கம், நான் மண்டிமித்ரா. உங்கள் பயிர், அளவு, மற்றும் ஊர் சொல்லுங்கள்.")
    )
    mp3 = requests.get(url, timeout=25).content
    return mp3_bytes_to_8k_pcm(mp3)


async def stream_pcm(ws: web.WebSocketResponse, stream_sid: str, pcm: bytes):
    try:
        for i in range(0, len(pcm), CHUNK_BYTES):
            if ws.closed:
                break
            chunk = pcm[i : i + CHUNK_BYTES]
            rem = len(chunk) % 320
            if rem:
                chunk += b"\x00" * (320 - rem)
            payload = base64.b64encode(chunk).decode("ascii")
            await ws.send_str(json.dumps({
                "event": "media",
                "stream_sid": stream_sid,
                "media": {"payload": payload},
            }))
            await asyncio.sleep(0.02)
    except asyncio.CancelledError:
        if not ws.closed and stream_sid:
            await ws.send_str(json.dumps({"event": "clear", "stream_sid": stream_sid}))
        raise


async def healthz(_request: web.Request) -> web.Response:
    return web.json_response({"status": "ok", "service": "mandimitra-exotel-bridge"})


async def media_ws(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse(heartbeat=20.0)
    await ws.prepare(request)

    stream_sid = None
    caller_phone = "+910000000000"
    speech_buffer = bytearray()
    speech_chunks = 0
    silent_chunks = 0
    speaking = False
    play_task: asyncio.Task | None = None
    turn_task: asyncio.Task | None = None

    async def process_and_play(utterance: bytes):
        nonlocal play_task
        reply_pcm = await asyncio.to_thread(run_turn_sync, caller_phone, utterance)
        if reply_pcm and not ws.closed:
            play_task = asyncio.create_task(stream_pcm(ws, stream_sid, reply_pcm))
            await play_task

    try:
        async for msg in ws:
            if msg.type != web.WSMsgType.TEXT:
                continue
            ev = json.loads(msg.data)
            etype = ev.get("event")

            if etype == "start":
                start_info = ev.get("start", {})
                stream_sid = start_info.get("stream_sid") or ev.get("stream_sid")
                caller_phone = start_info.get("from") or caller_phone
                print(f"Call started | stream_sid={stream_sid} | caller={caller_phone}", flush=True)
                greeting_pcm = await asyncio.to_thread(fetch_greeting_pcm)
                play_task = asyncio.create_task(stream_pcm(ws, stream_sid, greeting_pcm))

            elif etype == "media":
                b64 = ev.get("media", {}).get("payload", "")
                if not b64:
                    continue
                pcm = base64.b64decode(b64)
                level = rms_16bit(pcm)

                # Barge-in: if farmer speaks clearly while bot is playing, stop playback
                if play_task and not play_task.done():
                    if level >= BARGE_IN_RMS:
                        play_task.cancel()
                    else:
                        continue

                if turn_task and not turn_task.done():
                    continue

                if level >= SILENCE_RMS_THRESHOLD:
                    speaking = True
                    silent_chunks = 0
                    speech_chunks += 1
                    speech_buffer.extend(pcm)
                elif speaking:
                    silent_chunks += 1
                    speech_buffer.extend(pcm)
                    if silent_chunks >= SILENCE_CHUNKS_TO_END:
                        if speech_chunks >= MIN_SPEECH_CHUNKS:
                            utterance = bytes(speech_buffer)
                            turn_task = asyncio.create_task(process_and_play(utterance))
                        speech_buffer.clear()
                        speech_chunks = 0
                        silent_chunks = 0
                        speaking = False

            elif etype == "stop":
                print(f"Call ended | caller={caller_phone}", flush=True)
                break
    finally:
        for t in (play_task, turn_task):
            if t and not t.done():
                t.cancel()
        await ws.close()

    return ws


def create_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/", healthz)
    app.router.add_get("/healthz", healthz)
    app.router.add_get("/media", media_ws)
    return app


if __name__ == "__main__":
    if not GROQ_API_KEY:
        raise RuntimeError("Set GROQ_API_KEY environment variable first.")
    port = int(os.environ.get("PORT", "5001"))
    print(f"MandiMitra Exotel bridge running on port {port}", flush=True)
    web.run_app(create_app(), host="0.0.0.0", port=port)
