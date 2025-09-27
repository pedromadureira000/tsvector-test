import os
import re
import math
from collections import defaultdict
from itertools import groupby
from operator import itemgetter

from sqlalchemy import create_engine, text

DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/yt-data"
#  psql postgres://postgres:postgres@localhost:5432/yt-data
OUTPUT_DIR = "exported_transcripts"
SEARCH_TERMS = ['Tarcísio', 'Tarcisio']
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


def process_large_transcript(channel_dir, channel_title, youtube_video_id, transcription):
    """Splits a large transcript into multiple files."""
    num_parts = math.ceil(len(transcription) / MAX_CHARS_PER_FILE)
    for i in range(num_parts):
        start = i * MAX_CHARS_PER_FILE
        end = start + MAX_CHARS_PER_FILE
        part_content = transcription[start:end]

        file_path = os.path.join(channel_dir, f"{channel_title}_{youtube_video_id}_part_{i+1}.md")
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(part_content)
    print(f"  - Split {youtube_video_id} into {num_parts} parts.")


def process_small_transcripts(channel_dir, channel_title, small_transcripts):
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
            file_path = os.path.join(channel_dir, f"{channel_title}_combined_transcripts_{combined_file_index}.md")
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(combined_content)
            print(f"  - Saved {file_path}")

            combined_file_index += 1
            combined_content = content_to_add
        else:
            combined_content += separator + content_to_add

    if combined_content:
        file_path = os.path.join(channel_dir, f"{channel_title}_combined_transcripts_{combined_file_index}.md")
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(combined_content)
        print(f"  - Saved {file_path}")


def process_channel_transcripts(channel_title, transcripts):
    """Processes and saves all transcripts for a single channel."""
    sanitized_title = sanitize_directory_name(channel_title)
    channel_dir = os.path.join(OUTPUT_DIR, sanitized_title)
    os.makedirs(channel_dir, exist_ok=True)
    print(f"\n\nProcessing channel: {channel_title} -> '{sanitized_title}'")

    large_transcripts = []
    small_transcripts = []

    for transcription, video_id in transcripts:
        if len(transcription) > MAX_CHARS_PER_FILE:
            large_transcripts.append((transcription, video_id))
        else:
            small_transcripts.append((transcription, video_id))

    for transcription, video_id in large_transcripts:
        process_large_transcript(channel_dir, sanitized_title, video_id, transcription)

    process_small_transcripts(channel_dir, sanitized_title, small_transcripts)


def main():
    engine = create_engine(DATABASE_URL)

    print("Connecting to the database...")

    try:
        with engine.connect() as connection:
            search_query = ' | '.join(SEARCH_TERMS)

            print("Counting matching transcripts...")
            count_sql = text("""
                SELECT COUNT(1)
                FROM
                    video_transcript vt
                JOIN
                    video v ON vt.video_id_fk = v.id
                WHERE
                    vt.transcription_tsv @@ to_tsquery('portuguese', :search_query)
            """)
            total_transcripts = connection.execute(count_sql, {"search_query": search_query}).scalar_one()

            if total_transcripts == 0:
                print("No transcripts found. Exiting.")
                return

            print(f"Found {total_transcripts} matching transcripts. Fetching and processing...")

            sql = text("""
                SELECT
                    c.title,
                    v.youtube_video_id,
                    vt.transcription
                FROM
                    video_transcript vt
                JOIN
                    video v ON vt.video_id_fk = v.id
                JOIN
                    channel c ON v.channel_id_fk = c.id
                WHERE
                    vt.transcription_tsv @@ to_tsquery('portuguese', :search_query)
                ORDER BY
                    c.title
            """)

            os.makedirs(OUTPUT_DIR, exist_ok=True)
            print(f"Exporting transcripts to '{OUTPUT_DIR}' directory...")

            streamed_results = connection.execution_options(stream_results=True).execute(sql, {"search_query": search_query})

            processed_count = 0
            for channel_title, group in groupby(streamed_results, key=itemgetter(0)):
                channel_transcripts = []
                for row in group:
                    transcription = row[2]
                    video_id = row[1]
                    if transcription:
                        channel_transcripts.append((transcription, video_id))

                    processed_count += 1
                    progress = (processed_count / total_transcripts) * 100 if total_transcripts > 0 else 0
                    print(f"\rProgress: {processed_count}/{total_transcripts} ({progress:.2f}%)", end="", flush=True)

                if channel_transcripts:
                    process_channel_transcripts(channel_title, channel_transcripts)

            print()

    finally:
        print("\nExport complete.")


if __name__ == "__main__":
    main()
