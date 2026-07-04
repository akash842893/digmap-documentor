import os
from pathlib import Path

os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'

try:
    import numpy as np
    import tensorflow as tf
    from tensorflow.keras.preprocessing import image

    tf.get_logger().setLevel('ERROR')
    MODEL_PATH = Path(__file__).resolve().parent.parent / 'artifact_model.h5'
    model = tf.keras.models.load_model(MODEL_PATH)
    _load_error = None
except Exception as ex:
    tf = None
    image = None
    np = None
    model = None
    _load_error = str(ex)


def extract_text(filepath):
    if model is None or tf is None or image is None:
        return "⚠️ Model unavailable. Install TensorFlow and ensure artifact_model.h5 is available."

    if not Path(filepath).is_file():
        return "⚠️ Uploaded image file not found."

    try:
        img = image.load_img(filepath, target_size=(128, 128))
        img_array = image.img_to_array(img) / 255.0
        img_array = np.expand_dims(img_array, axis=0)
        prediction = float(model.predict(img_array, verbose=0)[0][0])
    except Exception as exc:
        return f"⚠️ Image processing failed: {exc}"

    if not np.isfinite(prediction):
        return "⚠️ Model returned an invalid confidence value."

    return "🟢 GENUINE ARTIFACT" if prediction > 0.5 else "🔴 FAKE ARTIFACT"