"""
Reorganizes training_images/ (flat folder of image + matching .txt label
pairs) into the train/valid split with separate images/ and labels/
subfolders + data.yaml, matching the structure Roboflow's importer
specified as the "safest" layout for bringing in pre-existing YOLO
annotations without needing to redraw them:

    my_dataset/
        data.yaml
        train/
            images/img_000.jpg ...
            labels/img_000.txt ...
        valid/
            images/...
            labels/...

Run from the project root:
    python3 prepare_roboflow_upload.py
"""
import glob
import os
import random
import shutil

SOURCE_DIR = "training_images"
OUTPUT_DIR = "my_dataset"
VALID_FRACTION = 0.15  # ~15% held out for validation
CLASS_NAMES = {0: "tennis_ball"}  # matches Roboflow's specified class mapping exactly

random.seed(42)  # reproducible split


def main():
    image_paths = sorted(glob.glob(os.path.join(SOURCE_DIR, "*.jpg")))
    if not image_paths:
        raise SystemExit(f"No images found in {SOURCE_DIR}/")

    random.shuffle(image_paths)
    n_valid = max(1, int(len(image_paths) * VALID_FRACTION))
    valid_set = set(image_paths[:n_valid])

    dirs = {}
    for split in ("train", "valid"):
        dirs[split] = {
            "images": os.path.join(OUTPUT_DIR, split, "images"),
            "labels": os.path.join(OUTPUT_DIR, split, "labels"),
        }
        os.makedirs(dirs[split]["images"], exist_ok=True)
        os.makedirs(dirs[split]["labels"], exist_ok=True)

    train_count, valid_count, missing_labels = 0, 0, []

    for img_path in image_paths:
        label_path = img_path.rsplit(".", 1)[0] + ".txt"
        if not os.path.exists(label_path):
            missing_labels.append(img_path)
            continue

        split = "valid" if img_path in valid_set else "train"
        shutil.copy(img_path, dirs[split]["images"])
        shutil.copy(label_path, dirs[split]["labels"])

        if split == "valid":
            valid_count += 1
        else:
            train_count += 1

    yaml_path = os.path.join(OUTPUT_DIR, "data.yaml")
    with open(yaml_path, "w") as f:
        f.write(f"nc: {len(CLASS_NAMES)}\n")
        f.write("names:\n")
        for idx, name in CLASS_NAMES.items():
            f.write(f"  {idx}: {name}\n")

    print(f"Done. {train_count} train / {valid_count} valid images copied into {OUTPUT_DIR}/ (images/labels split)")
    print(f"Wrote {yaml_path}")
    if missing_labels:
        print(f"\n{len(missing_labels)} images had no matching .txt label file and were skipped:")
        for p in missing_labels:
            print(" ", p)


if __name__ == "__main__":
    main()
