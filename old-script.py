import os
import re
import math
from collections import defaultdict

from sqlalchemy import create_engine, or_
from sqlalchemy.orm import sessionmaker

from models import Channel, Video, VideoTranscript

DATABASE_URL = "postgres://postgres:postgres@localhost:5432/yt-data"
#  psql postgres://postgres:postgres@localhost:5432/yt-data
OUTPUT_DIR = "exported_transcripts"
SEARCH_TERMS = ['Ratinho Júnior', 'Ratinho Junior', 'Ratinho Jr']
MAX_CHARS_PER_FILE = 1_500_000


def sanitize_directory_name(name: str) -> str:
    """Sanitizes a string to be used as a valid directory name."""
    if not name:
        return "Unnamed_Channel"
    sanitized = re.sub(r'[<>:"/\\|?*]', '_', name)
    sanitized = sanitized.strip('. ')
    if sanitized.upper() in ['CON', 'PRN', 'AUX', 'NUL', 'COM1', 'LPT1']:
        sanitized += '_'
    return sanitized[:240]


def process_large_transcript(channel_dir, youtube_video_id, transcription):
    """Splits a large transcript into multiple files."""
    num_parts = math.ceil(len(transcription) / MAX_CHARS_PER_FILE)
    for i in range(num_parts):
        start = i * MAX_CHARS_PER_FILE
        end = start + MAX_CHARS_PER_FILE
        part_content = transcription[start:end]

        file_path = os.path.join(channel_dir, f"{youtube_video_id}_part_{i+1}.txt")
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(part_content)
    print(f"  - Split {youtube_video_id} into {num_parts} parts.")


def process_small_transcripts(channel_dir, small_transcripts):
    """Combines small transcripts into files, respecting the size limit."""
    if not small_transcripts:
        return

    small_transcripts.sort(key=lambda x: x[1])

    combined_content = ""
    combined_file_index = 1
    separator = "\n\n" + "="*80 + "\n\n"

    for transcription, youtube_video_id in small_transcripts:
        header = f"--- TRANSCRIPT FOR VIDEO ID: {youtube_video_id} ---\n\n"
        content_to_add = header + transcription

        if not combined_content:
            combined_content = content_to_add
            continue

        if len(combined_content) + len(separator) + len(content_to_add) > MAX_CHARS_PER_FILE:
            file_path = os.path.join(channel_dir, f"combined_transcripts_{combined_file_index}.txt")
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(combined_content)
            print(f"  - Saved {file_path}")

            combined_file_index += 1
            combined_content = content_to_add
        else:
            combined_content += separator + content_to_add

    if combined_content:
        file_path = os.path.join(channel_dir, f"combined_transcripts_{combined_file_index}.txt")
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(combined_content)
        print(f"  - Saved {file_path}")


def main():
    engine = create_engine(DATABASE_URL)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()

    print("Connecting to the database and fetching transcripts...")

    try:
        query_conditions = [
            VideoTranscript.transcription_tsv.match(term, postgresql_regconfig='portuguese')
            for term in SEARCH_TERMS
        ]

        results = session.query(
            VideoTranscript.transcription,
            Video.youtube_video_id,
            Channel.title
        ).join(Video, VideoTranscript.video_id_fk == Video.id)\
         .join(Channel, Video.channel_id_fk == Channel.id)\
         .filter(or_(*query_conditions))\
         .distinct()\
         .all()

        print(f"Found {len(results)} matching transcripts.")

        if not results:
            print("No transcripts found. Exiting.")
            return

        transcripts_by_channel = defaultdict(list)
        for transcription, video_id, channel_title in results:
            if transcription:
                transcripts_by_channel[channel_title].append((transcription, video_id))

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        print(f"Exporting transcripts to '{OUTPUT_DIR}' directory...")

        for channel_title, transcripts in transcripts_by_channel.items():
            sanitized_title = sanitize_directory_name(channel_title)
            channel_dir = os.path.join(OUTPUT_DIR, sanitized_title)
            os.makedirs(channel_dir, exist_ok=True)
            print(f"\nProcessing channel: {channel_title} -> '{sanitized_title}'")

            large_transcripts = []
            small_transcripts = []

            for transcription, video_id in transcripts:
                if len(transcription) > MAX_CHARS_PER_FILE:
                    large_transcripts.append((transcription, video_id))
                else:
                    small_transcripts.append((transcription, video_id))

            for transcription, video_id in large_transcripts:
                process_large_transcript(channel_dir, video_id, transcription)

            process_small_transcripts(channel_dir, small_transcripts)

    finally:
        session.close()
        print("\nExport complete.")


if __name__ == "__main__":
    main()
