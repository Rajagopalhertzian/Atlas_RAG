"""Tests for adapters/parse/audio_transcribe.py - AudioTranscribeParser."""

from __future__ import annotations

import pytest

from atlasrag.adapters.parse.audio_transcribe import AudioTranscribeParser


class FakeTranscriber:
    """Fake ASR transcriber for testing."""

    def __init__(self, model_id: str = "fake-asr") -> None:
        self.model_id = model_id


@pytest.fixture
def parser():
    return AudioTranscribeParser()


class TestAudioTranscribeParser:
    """Test AudioTranscribeParser selection and parsing."""

    def test_supported_mimes(self, parser):
        assert "audio/mpeg" in parser.supported_mimes
        assert "audio/wav" in parser.supported_mimes
        assert "audio/ogg" in parser.supported_mimes
        assert "audio/flac" in parser.supported_mimes
        assert "text/plain" not in parser.supported_mimes

    def test_supports(self, parser):
        assert parser.supports("audio/mpeg", {}) is True
        assert parser.supports("audio/wav", {}) is True
        assert parser.supports("audio/ogg", {}) is True
        assert parser.supports("audio/flac", {}) is True
        assert parser.supports("text/plain", {}) is False
        assert parser.supports("image/png", {}) is False

    @pytest.mark.asyncio
    async def test_parse_returns_transcript_blocks(self, parser):
        blob = b"fake-audio-data"
        meta = {"mime": "audio/mpeg", "filename": "recording.mp3", "duration_seconds": 10.0}
        result = await parser.parse(blob, meta)

        assert result.parser_used == "audio_transcribe"
        assert len(result.blocks) >= 1
        assert all(b.type == "transcript" for b in result.blocks)
        assert all(b.t_start is not None for b in result.blocks)
        assert all(b.t_end is not None for b in result.blocks)

    @pytest.mark.asyncio
    async def test_parse_with_transcript_override(self, parser):
        blob = b"fake-audio"
        transcript = "Hello world. This is a test recording. Goodbye."
        meta = {
            "mime": "audio/wav",
            "filename": "test.wav",
            "transcript": transcript,
            "duration_seconds": 5.0,
        }
        result = await parser.parse(blob, meta)

        # Should segment into multiple blocks
        assert len(result.blocks) >= 2
        full_text = " ".join(b.text for b in result.blocks)
        assert "Hello world" in full_text
        assert "Goodbye" in full_text

    @pytest.mark.asyncio
    async def test_transcript_segments_have_timing(self, parser):
        transcript = "First sentence. Second sentence. Third sentence."
        meta = {
            "mime": "audio/ogg",
            "filename": "segments.ogg",
            "transcript": transcript,
            "duration_seconds": 6.0,
        }
        result = await parser.parse(blob=b"fake", meta=meta)

        assert len(result.blocks) == 3
        # First segment starts at 0
        assert result.blocks[0].t_start == 0.0
        # Last segment ends at duration
        assert result.blocks[-1].t_end == 6.0
        # Segments don't overlap backwards
        for i in range(1, len(result.blocks)):
            assert result.blocks[i].t_start >= result.blocks[i - 1].t_start

    @pytest.mark.asyncio
    async def test_parse_with_transcriber(self):
        transcriber = FakeTranscriber("whisper-stub")
        parser = AudioTranscribeParser(transcriber=transcriber)
        blob = b"fake-audio"
        meta = {"mime": "audio/mp4", "filename": "lecture.mp4", "duration_seconds": 120.0}
        result = await parser.parse(blob, meta)

        assert result.parser_used == "audio_transcribe"
        assert len(result.blocks) >= 1

    @pytest.mark.asyncio
    async def test_parse_confidence(self, parser):
        blob = b"fake-audio"
        meta = {"mime": "audio/aac", "filename": "song.aac", "duration_seconds": 30.0}
        result = await parser.parse(blob, meta)

        assert 0.0 <= result.parse_confidence <= 1.0

    def test_unsupported_mime(self, parser):
        assert parser.supports("image/png", {}) is False
        assert parser.supports("application/pdf", {}) is False

