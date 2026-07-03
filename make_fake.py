import os
from PIL import Image, ImageEnhance, ImageFilter
import random

input_folder = "dataset/real"
output_folder = "dataset/fake"

os.makedirs(output_folder, exist_ok=True)

for file in os.listdir(input_folder):
    path = os.path.join(input_folder, file)

    try:
        img = Image.open(path).convert("RGB")

        if random.choice([True, False]):
            img = img.filter(ImageFilter.GaussianBlur(2))

        if random.choice([True, False]):
            enhancer = ImageEnhance.Color(img)
            img = enhancer.enhance(2.0)

        if random.choice([True, False]):
            img = img.rotate(random.randint(10,45))

        if random.choice([True, False]):
            enhancer = ImageEnhance.Brightness(img)
            img = enhancer.enhance(0.6)

        img.save(os.path.join(output_folder, "fake_" + file))

    except:
        pass

print("✅ Fake images created")