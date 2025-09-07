"""Text-to-Speech integration.
Supports Azure (default), AWS Polly, Google TTS, and ElevenLabs.
Admin can override voices/personas at runtime via a JSON config persisted on disk.
"""
from .config import settings
from fastapi import HTTPException
import io, json, pathlib

# Where admin-managed TTS overrides are stored
TTS_CONFIG_PATH = pathlib.Path("tts_config.json")

def get_persona_voices():
    """Return current persona->voice mapping and provider.
    Reads env defaults first, then applies any admin overrides saved in TTS_CONFIG_PATH.
    """
    provider = settings.TTS_PROVIDER
    voices = {"parvati": settings.TTS_VOICE_PARVATI, "aavash": settings.TTS_VOICE_AAVASH}
    if TTS_CONFIG_PATH.exists():
        try:
            data = json.loads(TTS_CONFIG_PATH.read_text())
            provider = data.get("provider", provider)
            vmap = data.get("voices", {})
            voices.update({k: v for k, v in vmap.items() if k in voices and v})
        except Exception:
            pass
    return provider, voices

def set_persona_voices(new_provider: str | None, voices: dict[str, str] | None):
    """Persist provider and/or voices to the config file. Admin-only call."""
    provider, current_voices = get_persona_voices()
    if new_provider:
        provider = new_provider
    if voices:
        current_voices.update({k: v for k, v in voices.items() if k in current_voices})
    TTS_CONFIG_PATH.write_text(json.dumps({"provider": provider, "voices": current_voices}, indent=2))
    return {"provider": provider, "voices": current_voices}

# ---- Providers ----
def _synthesize_azure(text: str, voice: str) -> bytes:
    import azure.cognitiveservices.speech as speechsdk
    if not settings.AZURE_SPEECH_KEY or not settings.AZURE_SPEECH_REGION:
        raise HTTPException(500, "Azure Speech credentials missing.")
    speech_config = speechsdk.SpeechConfig(subscription=settings.AZURE_SPEECH_KEY, region=settings.AZURE_SPEECH_REGION)
    speech_config.speech_synthesis_voice_name = voice
    audio_config = speechsdk.audio.AudioOutputConfig(use_default_speaker=False)  # get raw bytes
    synthesizer = speechsdk.SpeechSynthesizer(speech_config, audio_config)
    ssml = f"""<speak version='1.0' xml:lang='en-US'>
      <voice name='{voice}'>
        <prosody rate='0%'>{text}</prosody>
      </voice>
    </speak>"""
    result = synthesizer.speak_ssml_async(ssml).get()
    if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
        raise HTTPException(500, f"TTS failed: {result.reason}")
    return result.audio_data

def _synthesize_polly(text: str, voice: str) -> bytes:
    import boto3
    polly = boto3.client("polly")
    r = polly.synthesize_speech(Text=text, VoiceId=voice, OutputFormat="mp3")
    return r["AudioStream"].read()

def _synthesize_gcloud(text: str, voice: str) -> bytes:
    from google.cloud import texttospeech
    client = texttospeech.TextToSpeechClient()
    input_text = texttospeech.SynthesisInput(text=text)
    lang = "en-IN" if "en-IN" in (voice or "") else "en-US"
    voice_params = texttospeech.VoiceSelectionParams(language_code=lang, name=voice or None)
    audio_config = texttospeech.AudioConfig(audio_encoding=texttospeech.AudioEncoding.MP3)
    response = client.synthesize_speech(input=input_text, voice=voice_params, audio_config=audio_config)
    return response.audio_content

def _synthesize_elevenlabs(text: str, voice_id: str) -> bytes:
    import requests
    if not settings.ELEVENLABS_API_KEY:
        raise HTTPException(500, "ELEVENLABS_API_KEY missing.")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {"xi-api-key": settings.ELEVENLABS_API_KEY, "accept": "audio/mpeg", "content-type": "application/json"}
    payload = {"text": text, "model_id": "eleven_multilingual_v2"}
    resp = requests.post(url, json=payload, headers=headers, timeout=60)
    if resp.status_code != 200:
        raise HTTPException(500, f"ElevenLabs error: {resp.text}")
    return resp.content

def synthesize(text: str, persona: str) -> bytes:
    """Synthesize speech for a persona using the configured provider + voice."""
    persona = (persona or "").lower()
    provider, voices = get_persona_voices()
    if persona not in voices:
        raise HTTPException(400, "Unknown persona. Use 'parvati' or 'aavash'.")
    voice = voices[persona]
    p = (provider or "azure").lower()
    if p == "azure":
        return _synthesize_azure(text, voice)
    elif p == "polly":
        return _synthesize_polly(text, voice)
    elif p == "gcloud":
        return _synthesize_gcloud(text, voice)
    elif p == "elevenlabs":
        return _synthesize_elevenlabs(text, voice)  # here 'voice' is VOICE_ID
    else:
        raise HTTPException(400, "Unknown TTS_PROVIDER")
