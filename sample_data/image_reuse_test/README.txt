SocialWatch Image Reuse Controlled Test Dataset

Contents: images/ (30 synthetic JPEGs), image_manifest.csv, ground_truth.json.
Design: 8 source originals, 4 exact copies, 6 resized/compressed copies,
4 cropped/brightness-modified copies, 8 unrelated negative controls.
12 fictional accounts; 30 images total.

Extract `image_reuse_test` into the project's `sample_data` directory.
Run from the SocialWatch project root:
python -m processing.image_similarity --manifest sample_data\\image_reuse_test\\image_manifest.csv

Back up existing exports/image_similarity outputs first; the engine writes to its configured export paths.
Ground-truth image lineage is not proof of coordination. Measure actual detections; not every transformed pair is guaranteed to match.
