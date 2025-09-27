# get backup
sudo docker exec -t postgres_container_test_vector_db pg_dump -U admin_user test_vector_db > ~/backup_file.sql

# restore db
cat backup_file.sql | sudo docker exec -i postgres_container_test_vector_db psql -U admin_user -d test_vector_db;

# sql
## word
SELECT COUNT(*) FROM video_transcript WHERE transcription_tsv @@ to_tsquery('portuguese', 'Tarcísio');
SELECT COUNT(*) FROM video_transcript WHERE transcription_tsv @@ to_tsquery('portuguese', 'Tarcisio');

## match exato
SELECT COUNT(*) FROM video_transcript WHERE transcription_tsv @@ phraseto_tsquery('portuguese', 'Ratinho Júnior');
SELECT COUNT(*) FROM video_transcript WHERE transcription_tsv @@ phraseto_tsquery('portuguese', 'eleitorado Catarinense por refrescada');
SELECT COUNT(*) FROM video_transcript WHERE transcription_tsv @@ phraseto_tsquery('portuguese', 'Michel Temer');


## term1 && term2
SELECT COUNT(*) FROM video_transcript WHERE transcription_tsv @@ plainto_tsquery('portuguese', 'primeira-palavra segunda-palavra');
