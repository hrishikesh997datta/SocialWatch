
import csv
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


BASE_DIR = Path(__file__).resolve().parent.parent
IMAGE_DIR = BASE_DIR / "sample_data" / "images"
MANIFEST = BASE_DIR / "sample_data" / "image_test_manifest.csv"

IMAGE_DIR.mkdir(parents=True, exist_ok=True)

random.seed(42)


def create_original():
    image = Image.new("RGB", (512, 512), "white")
    draw = ImageDraw.Draw(image)

    draw.rectangle((40, 40, 472, 472), fill="#dceaf7")
    draw.ellipse((130, 90, 380, 340), fill="#2471a3")
    draw.rectangle((170, 300, 340, 420), fill="#17202a")
    draw.polygon(
        [(256, 130), (310, 240), (202, 240)],
        fill="#f4d03f"
    )

    draw.text((150, 445), "SOCIALWATCH TEST", fill="black")

    return image


def create_unrelated():
    image = Image.new("RGB", (512, 512), "#f5b7b1")
    draw = ImageDraw.Draw(image)

    for _ in range(25):
        x1 = random.randint(0, 450)
        y1 = random.randint(0, 450)
        x2 = x1 + random.randint(20, 60)
        y2 = y1 + random.randint(20, 60)

        draw.rectangle(
            (x1, y1, x2, y2),
            fill=(
                random.randint(0, 255),
                random.randint(0, 255),
                random.randint(0, 255)
            )
        )

    return image


original = create_original()

# 1. Original PNG
original_path = IMAGE_DIR / "account_A_original.png"
original.save(original_path)

# 2. Exact copy: same bytes, different filename
exact_path = IMAGE_DIR / "account_B_exact_copy.png"
exact_path.write_bytes(original_path.read_bytes())

# 3. Resized image
resized_path = IMAGE_DIR / "account_C_resized.png"
original.resize((256, 256)).save(resized_path)

# 4. JPEG recompressed image
jpeg_path = IMAGE_DIR / "account_D_compressed.jpg"
original.save(jpeg_path, quality=55)

# 5. Slightly modified image
modified_path = IMAGE_DIR / "account_E_modified.png"
modified = original.filter(ImageFilter.GaussianBlur(radius=1))
modified.save(modified_path)

# 6. Unrelated image
unrelated_path = IMAGE_DIR / "account_F_unrelated.png"
create_unrelated().save(unrelated_path)


manifest_rows = [
    ("A", "X", "account_A", "profile", original_path),
    ("B", "Telegram", "account_B", "profile", exact_path),
    ("C", "YouTube", "account_C", "profile", resized_path),
    ("D", "X", "account_D", "profile", jpeg_path),
    ("E", "Telegram", "account_E", "profile", modified_path),
    ("F", "YouTube", "account_F", "profile", unrelated_path),
]

with open(MANIFEST, "w", encoding="utf-8-sig", newline="") as file:
    writer = csv.writer(file)
    writer.writerow([
        "account_id",
        "platform",
        "username",
        "image_type",
        "image_path"
    ])

    for account_id, platform, username, image_type, path in manifest_rows:
        writer.writerow([
            account_id,
            platform,
            username,
            image_type,
            str(path.relative_to(BASE_DIR))
        ])

print("Image test dataset created successfully.")
print(f"Images: {IMAGE_DIR}")
print(f"Manifest: {MANIFEST}")
print("Total test images:", len(manifest_rows))
