import argparse
import json
import os

import matplotlib.pyplot as plt
import tensorflow as tf
from tensorflow.keras import layers, models
from tensorflow.keras.callbacks import EarlyStopping, ModelCheckpoint, ReduceLROnPlateau

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TRAIN_DIR = os.path.join(BASE_DIR, "dataset", "train")
TEST_DIR = os.path.join(BASE_DIR, "dataset", "test")
MODEL_PATH = os.path.join(BASE_DIR, "waste_classifier.keras")
BEST_MODEL_PATH = os.path.join(BASE_DIR, "waste_classifier_best.h5")
CLASS_NAMES_PATH = os.path.join(BASE_DIR, "class_names.json")
GRAPH_PATH = os.path.join(BASE_DIR, "training_history.png")
SEED = 42


def parse_args():
    parser = argparse.ArgumentParser(description="Train a waste classification model.")
    parser.add_argument("--backbone", choices=["mobilenetv2", "vgg16"], default="mobilenetv2")
    parser.add_argument("--img-size", type=int, default=160)
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--initial-epochs", type=int, default=4)
    parser.add_argument("--fine-tune-epochs", type=int, default=2)
    parser.add_argument("--fine-tune-layers", type=int, default=20)
    return parser.parse_args()


def configure_runtime():
    gpus = tf.config.list_physical_devices("GPU")
    if gpus:
        try:
            for gpu in gpus:
                tf.config.experimental.set_memory_growth(gpu, True)
            tf.keras.mixed_precision.set_global_policy("mixed_float16")
            print("GPU detected. Mixed precision enabled.")
        except Exception as exc:
            print(f"GPU optimization skipped: {exc}")
    else:
        print("No GPU detected. Training will run on CPU.")


def collect_samples(root_dir, class_names):
    image_paths = []
    labels = []
    valid_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp"}

    for class_index, class_name in enumerate(class_names):
        class_dir = os.path.join(root_dir, class_name)
        for file_name in sorted(os.listdir(class_dir)):
            if os.path.splitext(file_name)[1].lower() in valid_extensions:
                image_paths.append(os.path.join(class_dir, file_name))
                labels.append(class_index)

    return image_paths, labels


def decode_image(path, label, img_size):
    image_bytes = tf.io.read_file(path)
    image_tensor = tf.io.decode_image(image_bytes, channels=3, expand_animations=False)
    image_tensor = tf.image.resize(image_tensor, (img_size, img_size))
    image_tensor = tf.cast(image_tensor, tf.float32)
    return image_tensor, label


def build_datasets(img_size, batch_size):
    class_names = sorted(
        entry for entry in os.listdir(TRAIN_DIR) if os.path.isdir(os.path.join(TRAIN_DIR, entry))
    )

    train_paths, train_labels = collect_samples(TRAIN_DIR, class_names)
    test_paths, test_labels = collect_samples(TEST_DIR, class_names)

    train_dataset = tf.data.Dataset.from_tensor_slices((train_paths, train_labels))
    test_dataset = tf.data.Dataset.from_tensor_slices((test_paths, test_labels))

    train_dataset = train_dataset.shuffle(len(train_paths), seed=SEED, reshuffle_each_iteration=True)
    train_dataset = train_dataset.map(
        lambda x, y: decode_image(x, y, img_size), num_parallel_calls=tf.data.AUTOTUNE
    )
    test_dataset = test_dataset.map(
        lambda x, y: decode_image(x, y, img_size), num_parallel_calls=tf.data.AUTOTUNE
    )

    normalization = layers.Rescaling(1.0 / 255.0)
    augmentation = tf.keras.Sequential(
        [
            layers.RandomFlip("horizontal"),
            layers.RandomRotation(0.08),
            layers.RandomZoom(0.08),
            layers.RandomTranslation(0.08, 0.08),
            layers.RandomContrast(0.08),
        ],
        name="augmentation",
    )

    train_dataset = train_dataset.map(
        lambda x, y: (augmentation(normalization(x), training=True), y),
        num_parallel_calls=tf.data.AUTOTUNE,
    )
    test_dataset = test_dataset.map(
        lambda x, y: (normalization(x), y),
        num_parallel_calls=tf.data.AUTOTUNE,
    )

    train_dataset = train_dataset.cache().batch(batch_size).prefetch(tf.data.AUTOTUNE)
    test_dataset = test_dataset.cache().batch(batch_size).prefetch(tf.data.AUTOTUNE)

    return train_dataset, test_dataset, class_names, len(train_paths), len(test_paths)


def get_backbone(name, img_size):
    input_shape = (img_size, img_size, 3)

    if name == "mobilenetv2":
        base_factory = tf.keras.applications.MobileNetV2
        preprocess = tf.keras.applications.mobilenet_v2.preprocess_input
        dense_units = 160
        dropout = 0.25
    else:
        base_factory = tf.keras.applications.VGG16
        preprocess = tf.keras.applications.vgg16.preprocess_input
        dense_units = 256
        dropout = 0.35

    try:
        base_model = base_factory(include_top=False, weights="imagenet", input_shape=input_shape)
        print(f"Using ImageNet weights for {name}.")
    except Exception:
        base_model = base_factory(include_top=False, weights=None, input_shape=input_shape)
        print(f"ImageNet weights unavailable for {name}. Training from scratch.")

    return base_model, preprocess, dense_units, dropout


def build_model(backbone_name, img_size, num_classes):
    base_model, preprocess_fn, dense_units, dropout = get_backbone(backbone_name, img_size)
    base_model.trainable = False

    inputs = layers.Input(shape=(img_size, img_size, 3))
    x = layers.Lambda(preprocess_fn, name="preprocess")(inputs)
    x = base_model(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dense(dense_units, activation="relu")(x)
    x = layers.Dropout(dropout)(x)
    x = layers.Dense(96, activation="relu")(x)
    x = layers.Dropout(0.18)(x)
    outputs = layers.Dense(num_classes, activation="softmax", dtype="float32")(x)

    model = models.Model(inputs, outputs)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=3e-4),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model, base_model


def plot_history(history):
    accuracy = history.history.get("accuracy", [])
    val_accuracy = history.history.get("val_accuracy", [])
    loss = history.history.get("loss", [])
    val_loss = history.history.get("val_loss", [])

    plt.figure(figsize=(12, 5))

    plt.subplot(1, 2, 1)
    plt.plot(accuracy, label="Train Accuracy", linewidth=2)
    plt.plot(val_accuracy, label="Validation Accuracy", linewidth=2)
    plt.xlabel("Epoch")
    plt.ylabel("Accuracy")
    plt.title("Training Accuracy")
    plt.legend()
    plt.grid(alpha=0.3)

    plt.subplot(1, 2, 2)
    plt.plot(loss, label="Train Loss", linewidth=2)
    plt.plot(val_loss, label="Validation Loss", linewidth=2)
    plt.xlabel("Epoch")
    plt.ylabel("Loss")
    plt.title("Training Loss")
    plt.legend()
    plt.grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(GRAPH_PATH, dpi=200, bbox_inches="tight")
    plt.close()


def merge_histories(first, second):
    history = {}
    for key, values in first.history.items():
        history[key] = list(values)
    for key, values in second.history.items():
        history.setdefault(key, [])
        history[key].extend(values)

    merged = type("MergedHistory", (), {})()
    merged.history = history
    return merged


def main():
    args = parse_args()
    configure_runtime()

    print("=" * 60)
    print("Training waste classification model")
    print("=" * 60)
    print(
        f"Backbone={args.backbone} | ImageSize={args.img_size} | "
        f"BatchSize={args.batch_size} | InitialEpochs={args.initial_epochs} | "
        f"FineTuneEpochs={args.fine_tune_epochs}"
    )

    train_dataset, test_dataset, class_names, train_count, test_count = build_datasets(
        args.img_size, args.batch_size
    )
    print(f"Classes: {class_names}")
    print(f"Train samples: {train_count}")
    print(f"Test samples: {test_count}")

    with open(CLASS_NAMES_PATH, "w", encoding="utf-8") as file:
        json.dump(class_names, file, indent=2)

    model, base_model = build_model(args.backbone, args.img_size, len(class_names))
    callbacks = [
        EarlyStopping(monitor="val_accuracy", patience=3, restore_best_weights=True),
        ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=1, min_lr=1e-6),
        ModelCheckpoint(BEST_MODEL_PATH, monitor="val_accuracy", save_best_only=True),
    ]

    history_initial = model.fit(
        train_dataset,
        validation_data=test_dataset,
        epochs=args.initial_epochs,
        callbacks=callbacks,
        verbose=1,
    )

    base_model.trainable = True
    if args.fine_tune_layers > 0:
        for layer in base_model.layers[:-args.fine_tune_layers]:
            layer.trainable = False

    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=1e-5),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )

    history_fine = model.fit(
        train_dataset,
        validation_data=test_dataset,
        initial_epoch=args.initial_epochs,
        epochs=args.initial_epochs + args.fine_tune_epochs,
        callbacks=callbacks,
        verbose=1,
    )

    model = tf.keras.models.load_model(BEST_MODEL_PATH)
    model.save(MODEL_PATH)
    loss, accuracy = model.evaluate(test_dataset, verbose=1)

    plot_history(merge_histories(history_initial, history_fine))

    print(f"Final validation accuracy: {accuracy * 100:.2f}%")
    print(f"Final validation loss: {loss:.4f}")
    print(f"Saved trained model to: {MODEL_PATH}")
    print(f"Saved class names to: {CLASS_NAMES_PATH}")
    print(f"Saved training graph to: {GRAPH_PATH}")


if __name__ == "__main__":
    main()
