
from pathlib import Path

from PIL import Image, ImageEnhance, ImageDraw

from processing.image_similarity import calculate_phash


BASE_DIR = Path(__file__).resolve().parent.parent
IMAGE_DIR = BASE_DIR / "sample_data" / "images"

original_path = IMAGE_DIR / "account_A_original.png"

with Image.open(original_path) as image:
    original = image.convert("RGB")

original_hash = calculate_phash(original_path)

tests = {}

# 1. Horizontal flip
tests["horizontal_flip"] = original.transpose(
    Image.Transpose.FLIP_LEFT_RIGHT
)

# 2. Cropped image
width, height = original.size
tests["cropped"] = original.crop((
    width // 8,
    height // 8,
    width * 7 // 8,
    height * 7 // 8
))

# 3. Rotated image
tests["rotated_15_degrees"] = original.rotate(
    15,
    expand=False,
    fillcolor="white"
)

# 4. Colour adjustment
tests["colour_adjusted"] = ImageEnhance.Color(
    original
).enhance(0.3)

# 5. Text overlay
overlay = original.copy()
draw = ImageDraw.Draw(overlay)
draw.rectangle((20, 20, 250, 65), fill="black")
draw.text((30, 30), "SHARED IMAGE", fill="white")
tests["text_overlay"] = overlay

# 6. Unrelated image
unrelated_path = IMAGE_DIR / "account_F_unrelated.png"

tests["unrelated"] = Image.open(
    unrelated_path
).convert("RGB")


print("=" * 65)
print("SOCIALWATCH - IMAGE TRANSFORMATION EVALUATION")
print("=" * 65)

print(f"Original pHash: {original_hash}\n")

for name, image in tests.items():

    test_path = IMAGE_DIR / f"evaluation_{name}.png"
    image.save(test_path)

    test_hash = calculate_phash(test_path)
    distance = int(original_hash - test_hash)

    print(
        f"{name:25} | "
        f"Distance: {distance:2} | "
        f"Bit similarity: {1 - distance / 64:.4f}"
    )

print("\nEvaluation completed.")
