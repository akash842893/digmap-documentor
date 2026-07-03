import os

# Suppress TensorFlow and related warnings
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'

try:
    import tensorflow as tf
    from tensorflow.keras.preprocessing import image
    import numpy as np

    # Suppress TensorFlow logging
    tf.get_logger().setLevel('ERROR')

    MODEL_PATH = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', 'artifact_model.h5'))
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

    img = image.load_img(filepath, target_size=(128, 128))
    img_array = image.img_to_array(img) / 255.0
    img_array = np.expand_dims(img_array, axis=0)

    prediction = model.predict(img_array)[0][0]

    if prediction > 0.5:
        return "🟢 GENUINE ARTIFACT"
    else:
        return "🔴 FAKE ARTIFACT"