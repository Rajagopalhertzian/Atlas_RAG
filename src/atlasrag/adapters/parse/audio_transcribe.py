"""Audio transcription parser adapter.

Transcribes audio content into text with timestamps. Produces ParsedBlock
entries of type "transcript" with the transcribed text and timing metadata
(t_start, t_end) for each segment.

This is a stub implementation: it does not call an external speech-to-text
service. In production, wire this to a real ASR provider (e.g., Amazon Transcribe,
Azure Speech, or OpenAI Whisper).
"""

from __future__ import annotations

from typing import Any

from atlasrag.core.interfaces import DocumentParser
from atlasrag.core.models import ParsedBlock, ParsedDocument


class AudioTranscribeParser(DocumentParser):
    """Parse audio documents by transcribing them to text with timestamps.

    Supported MIME types: audio/mpeg, audio/wav, audio/ogg, audio/flac,
    audio/mp4, audio/aac, audio/webm.

    Each transcript segment becomes a ParsedBlock of type "transcript" with
    t_start/t_end timing metadata.
    """

    def __init__(
        self,
        transcriber: Any | None = None,  # noqa: ANN401
        supported_mimes: list[str] | None = None,
    ) -> None:
        self._transcriber = transcriber
        self._supported_mimes = supported_mimes or [
            "audio/mpeg",
            "audio/wav",
            "audio/ogg",
            "audio/flac",
            "audio/mp4",
            "audio/aac",
            "audio/webm",
        ]

    @property
    def supported_mimes(self) -> list[str]:
        return list(self._supported_mimes)

    def supports(self, mime: str, meta: dict[str, Any]) -> bool:
        return mime in self._supported_mimes

    async def parse(self, blob: bytes, meta: dict[str, Any]) -> ParsedDocument:
        """Parse an audio blob into a ParsedDocument with transcript blocks.

        Args:
            blob: Raw audio bytes.
            meta: Metadata dict. May include 'transcript' override, 'filename',
                  'duration_seconds', 'sample_rate'.

        Returns:
            ParsedDocument with transcript blocks, each carrying timing metadata.
        """
        transcript_text = meta.get("transcript")
        duration = meta.get("duration_seconds", 0.0)
        filename = meta.get("filename", "audio")

        if transcript_text:
            blocks = self._segment_transcript(transcript_text, duration)
        else:
            blocks = self._generate_placeholder_transcript(blob, meta, duration, filename)

        total_confidence = sum(b.confidence for b in blocks) / len(blocks) if blocks else 0.0

        return ParsedDocument(
            blocks=blocks,
            metadata=meta,
            parser_used="audio_transcribe",
            parse_confidence=total_confidence,
        )

    def _segment_transcript(
        self, text: str, duration: float
    ) -> list[ParsedBlock]:
        """Split transcript text into timed segments.

        Splits on sentence boundaries and distributes timing evenly across
        the available duration.
        """
        import re

        # Split into sentences
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        sentences = [s.strip() for s in sentences if s.strip()]

        if not sentences:
            return [
                ParsedBlock(
                    type="transcript",
                    text=text,
                    confidence=0.8,
                    t_start=0.0,
                    t_end=duration,
                    metadata={"segment": 0},
                )
            ]

        segment_duration = duration / len(sentences) if duration > 0 else 0.0
        blocks: list[ParsedBlock] = []
        for i, sentence in enumerate(sentences):
            t_start = i * segment_duration
            t_end = (i + 1) * segment_duration
            blocks.append(
                ParsedBlock(
                    type="transcript",
                    text=sentence,
                    confidence=0.85,
                    t_start=t_start,
                    t_end=t_end,
                    metadata={"segment": i, "filename": ""},
                )
            )
        return blocks

    def _generate_placeholder_transcript(
        self, blob: bytes, meta: dict[str, Any], duration: float, filename: str
    ) -> list[ParsedBlock]:
        """Generate a deterministic placeholder transcript for the audio.

        In production, this calls the ASR service. Here we produce a
        deterministic description based on available metadata.
        """
        mime = meta.get("mime", "audio/unknown")
        text = f"Audio recording: {filename} [{mime}], {duration:.1f}s duration."

        return [
            ParsedBlock(
                type="transcript",
                text=text,
                confidence=0.8,
                t_start=0.0,
                t_end=duration,
                metadata={
                    "segment": 0,
                    "filename": filename,
                    "mime": mime,
                },
            )
        ]

