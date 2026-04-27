import os

from app import app


def test_class(class_name):
    client = app.test_client()
    sample_image = os.path.join("dataset", "test", class_name, f"{class_name}_0.jpg")
    if not os.path.exists(sample_image):
        print(f"Missing sample image for {class_name}: {sample_image}")
        return False

    with open(sample_image, "rb") as file:
        response = client.post(
            "/predict",
            data={"file": (file, f"{class_name}_0.jpg")},
            content_type="multipart/form-data",
        )

    if response.status_code != 200:
        print(f"{class_name}: request failed with status {response.status_code}")
        return False

    result = response.get_json()
    predicted = result["final_prediction"]["class_key"]
    confidence = result["final_prediction"]["confidence"]
    success = predicted == class_name
    status = "OK" if success else "FAIL"
    print(f"{status} | expected={class_name} predicted={predicted} confidence={confidence}")
    return success


if __name__ == "__main__":
    classes = ["plastic", "paper", "glass", "metal", "organic"]
    passed = 0

    for class_name in classes:
        if test_class(class_name):
            passed += 1

    print(f"\nSummary: {passed}/{len(classes)} sample predictions matched.")
