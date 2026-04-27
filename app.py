import json
import os
import shutil
import time
import warnings

import numpy as np
from flask import Flask, jsonify, render_template, request, url_for
from PIL import Image
from tensorflow.keras.models import load_model
from tensorflow.keras.preprocessing import image
from werkzeug.utils import secure_filename

warnings.filterwarnings("ignore")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
TRAIN_DIR = os.path.join(DATASET_DIR, "train")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
BIN_FOLDER = os.path.join(UPLOAD_FOLDER, "bins")
CLASS_NAMES_FILE = os.path.join(BASE_DIR, "class_names.json")

DEFAULT_CLASSES = ["glass", "metal", "organic", "paper", "plastic"]
CLASS_DETAILS = {
    "plastic": {"label": "Plastic", "bin_name": "Plastic Bin", "icon": "🧴"},
    "paper": {"label": "Paper", "bin_name": "Paper Bin", "icon": "📄"},
    "metal": {"label": "Metal", "bin_name": "Metal Bin", "icon": "🥫"},
    "glass": {"label": "Glass", "bin_name": "Glass Bin", "icon": "🍾"},
    "organic": {"label": "Organic", "bin_name": "Organic Bin", "icon": "🍃"},
}

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "bmp", "webp"}
DEFAULT_IMG_SIZE = 224

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(BIN_FOLDER, exist_ok=True)


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def dataset_classes():
    if os.path.exists(CLASS_NAMES_FILE):
        try:
            with open(CLASS_NAMES_FILE, "r", encoding="utf-8") as file:
                names = json.load(file)
            if isinstance(names, list) and names:
                return names
        except Exception:
            pass

    if os.path.isdir(TRAIN_DIR):
        folder_names = sorted(
            entry
            for entry in os.listdir(TRAIN_DIR)
            if os.path.isdir(os.path.join(TRAIN_DIR, entry))
        )
        if folder_names:
            return folder_names

    return DEFAULT_CLASSES


CLASSES = dataset_classes()

for class_name in CLASSES:
    os.makedirs(os.path.join(BIN_FOLDER, class_name), exist_ok=True)


def load_optional_model(filename):
    model_path = os.path.join(BASE_DIR, filename)
    if os.path.exists(model_path):
        return load_model(model_path), model_path
    return None, None


print("Loading comparison models...")
smart_model, smart_model_path = load_optional_model("waste_classifier.keras")
resnet_model, resnet_model_path = load_optional_model("resnet_model.h5")
vgg_model, vgg_model_path = load_optional_model("vgg_model.h5")

if smart_model_path:
    print(f"Smart waste model loaded from: {smart_model_path}")
else:
    print("Smart waste model not found.")

if resnet_model_path:
    print(f"ResNet50 model loaded from: {resnet_model_path}")
else:
    print("ResNet50 model not found.")

if vgg_model_path:
    print(f"VGG16 model loaded from: {vgg_model_path}")
else:
    print("VGG16 model not found.")


def get_model_target_size(model):
    if model is None:
        return (DEFAULT_IMG_SIZE, DEFAULT_IMG_SIZE)

    try:
        input_shape = model.input_shape
        if isinstance(input_shape, list):
            input_shape = input_shape[0]
        height = int(input_shape[1]) if input_shape[1] else DEFAULT_IMG_SIZE
        width = int(input_shape[2]) if input_shape[2] else DEFAULT_IMG_SIZE
        return (width, height)
    except Exception:
        return (DEFAULT_IMG_SIZE, DEFAULT_IMG_SIZE)


def load_image_rgb(img_path, target_size):
    with Image.open(img_path) as img:
        img = img.convert("RGBA")
        background = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(background, img).convert("RGB")
        img = img.resize(target_size)
        return img


def predict_with_model(img_path, model):
    if model is None:
        return None

    target_size = get_model_target_size(model)
    img = load_image_rgb(img_path, target_size)
    img_array = image.img_to_array(img).astype("float32") / 255.0
    img_array = np.expand_dims(img_array, axis=0)

    prediction = model.predict(img_array, verbose=0)[0]
    predicted_index = int(np.argmax(prediction))
    class_key = CLASSES[predicted_index]
    confidence = float(prediction[predicted_index]) * 100.0
    probabilities = []

    for index, score in enumerate(prediction[: len(CLASSES)]):
        key = CLASSES[index]
        details = CLASS_DETAILS.get(key, {})
        probabilities.append(
            {
                "class_key": key,
                "label": details.get("label", key.title()),
                "icon": details.get("icon", "♻"),
                "confidence": f"{float(score) * 100.0:.1f}%",
                "confidence_value": float(score) * 100.0,
                "bin_name": details.get("bin_name", f"{key.title()} Bin"),
            }
        )

    probabilities.sort(key=lambda item: item["confidence_value"], reverse=True)
    return {
        "class_key": class_key,
        "label": CLASS_DETAILS.get(class_key, {}).get("label", class_key.title()),
        "confidence": f"{confidence:.2f}%",
        "confidence_value": confidence,
        "bin_name": CLASS_DETAILS.get(class_key, {}).get("bin_name", f"{class_key.title()} Bin"),
        "icon": CLASS_DETAILS.get(class_key, {}).get("icon", "♻"),
        "probabilities": probabilities,
    }


def save_to_bin(class_key, source_path, filename):
    if class_key not in CLASSES:
        return None

    bin_dir = os.path.join(BIN_FOLDER, class_key)
    os.makedirs(bin_dir, exist_ok=True)

    final_path = os.path.join(bin_dir, filename)
    if os.path.exists(final_path):
        name, ext = os.path.splitext(filename)
        final_path = os.path.join(bin_dir, f"{name}_{np.random.randint(1000, 9999)}{ext}")

    shutil.copy2(source_path, final_path)
    return final_path


def build_upload_filename(filename):
    safe_name = secure_filename(filename)
    name, ext = os.path.splitext(safe_name)
    return f"{name}_{int(time.time() * 1000)}{ext.lower()}"


def choose_final_prediction(smart_prediction, resnet_prediction, vgg_prediction):
    available = [item for item in [smart_prediction, resnet_prediction, vgg_prediction] if item is not None]
    if not available:
        return None
    return max(available, key=lambda item: item["confidence_value"])


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/predict", methods=["POST"])
def predict():
    try:
        if "file" not in request.files:
            return jsonify({"error": "No file uploaded"}), 400

        file = request.files["file"]
        if file.filename == "":
            return jsonify({"error": "No file selected"}), 400

        if not allowed_file(file.filename):
            return jsonify({"error": "Invalid file type. Allowed: jpg, jpeg, png, gif, bmp, webp"}), 400

        filename = build_upload_filename(file.filename)
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)

        smart_prediction = predict_with_model(filepath, smart_model)
        resnet_prediction = predict_with_model(filepath, resnet_model)
        vgg_prediction = predict_with_model(filepath, vgg_model)
        final_prediction = choose_final_prediction(smart_prediction, resnet_prediction, vgg_prediction)

        if final_prediction is None:
            return jsonify({"error": "No model is available for prediction."}), 500

        save_to_bin(final_prediction["class_key"], filepath, filename)

        agreement = (
            resnet_prediction is not None
            and vgg_prediction is not None
            and resnet_prediction["class_key"] == vgg_prediction["class_key"]
        )

        return jsonify(
            {
                "success": True,
                "image_path": url_for("static", filename=f"uploads/{filename}"),
                "smart": smart_prediction,
                "resnet": resnet_prediction,
                "vgg": vgg_prediction,
                "final_prediction": final_prediction,
                "agreement": agreement,
                "available_classes": CLASSES,
            }
        )
    except Exception as exc:
        return jsonify({"error": f"Error processing image: {exc}"}), 500


@app.route("/bin_contents", methods=["GET"])
def bin_contents():
    bin_name = request.args.get("bin", "").lower()
    if bin_name not in CLASSES:
        return jsonify({"error": "Invalid bin name"}), 400

    bin_path = os.path.join(BIN_FOLDER, bin_name)
    files = []
    if os.path.isdir(bin_path):
        for fname in sorted(os.listdir(bin_path)):
            if allowed_file(fname):
                files.append(url_for("static", filename=f"uploads/bins/{bin_name}/{fname}"))

    return jsonify({"bin": bin_name, "count": len(files), "files": files})


@app.route("/health", methods=["GET"])
def health():
    return jsonify(
        {
            "status": "running" if (resnet_model or vgg_model) else "model_missing",
            "smart_loaded": smart_model is not None,
            "resnet_loaded": resnet_model is not None,
            "vgg_loaded": vgg_model is not None,
            "classes": CLASSES,
        }
    )


if __name__ == "__main__":
    print("=" * 60)
    print("Starting Waste Classification Web App")
    print("=" * 60)
    print("Open browser: http://127.0.0.1:5000/")
    print("=" * 60)
    app.run(debug=True, host="127.0.0.1", port=5000)
