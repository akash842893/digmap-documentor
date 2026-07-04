import os
import random
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

input_folder = Path("dataset/real")
output_folder = Path("dataset/fake")

if not input_folder.exists():
    raise FileNotFoundError(f"Input folder not found: {input_folder}")

output_folder.mkdir(parents=True, exist_ok=True)

for file in input_folder.iterdir():
    if not file.is_file():
        continue

    try:
        img = Image.open(file).convert("RGB")

        if random.choice([True, False]):
            img = img.filter(ImageFilter.GaussianBlur(2))

        if random.choice([True, False]):
            enhancer = ImageEnhance.Color(img)
            img = enhancer.enhance(2.0)

        if random.choice([True, False]):
            img = img.rotate(random.randint(10, 45))

        if random.choice([True, False]):
            enhancer = ImageEnhance.Brightness(img)
            img = enhancer.enhance(0.6)

        img.save(output_folder / f"fake_{file.name}")
    except Exception as exc:
        print(f"Skipped {file.name}: {exc}")

print("✅ Fake images created")