import cv2
import numpy as np
import pytest
from PIL import Image, ImageFont

from src.video_pipeline.archive import hash_media, write_json
from src.video_pipeline.frame_input import SHEET_NAME, render_sheet, verify_evidence


def test_sheet_keeps_last_frame_and_crops_portrait_padding(tmp_path):
    source = tmp_path / "video.mp4"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"mp4v"), 24, (1280, 720))
    assert writer.isOpened()
    frame = np.empty((720, 1280, 3), dtype=np.uint8)
    frame[:] = (30, 30, 230)
    frame[:, 438:842] = (30, 220, 30)
    try:
        for _ in range(95):
            writer.write(frame)
        frame[:, 438:842] = (230, 30, 30)
        writer.write(frame)
    finally:
        writer.release()

    font = ImageFont.load_default(size=16)
    portrait, times, _ = render_sheet(source, font, crop_portrait=True)
    landscape, landscape_times, _ = render_sheet(source, font, crop_portrait=False)
    assert times == landscape_times == [index / 4 for index in range(16)] + [3.958]
    assert portrait.size == (856, 2015)
    assert landscape.size == (1504, 1175)
    assert portrait.getpixel((5, 50))[1] > 180
    assert landscape.getpixel((5, 50))[0] > 180
    assert portrait.getpixel((100, 4 * 403 + 50))[2] > 180


def test_evidence_matches_the_archived_media_and_description(tmp_path):
    output = tmp_path / "rebuild"
    output.mkdir()
    reference = tmp_path / "evidence"
    reference.mkdir()
    source = tmp_path / "video.mp4"
    source.write_bytes(b"test source video")
    description = tmp_path / "description.txt"
    description.write_text("转身指向白纸。", encoding="utf-8")
    (reference / "description.txt").write_bytes(description.read_bytes())
    Image.new("RGB", (32, 32)).save(output / SHEET_NAME)
    (reference / SHEET_NAME).write_bytes((output / SHEET_NAME).read_bytes())
    video_hash = hash_media(source)
    description_hash = hash_media(description)
    image_hash = hash_media(output / SHEET_NAME)
    record = {
        "video_sha256": video_hash,
        "image_sha256": image_hash,
        "frame_times_seconds": [0.0, 0.25],
    }
    write_json(reference / "input.json", record)
    write_json(reference / "receipt.json", {"input_sha256": image_hash})
    write_json(
        reference / "reviewed.json",
        {"image_sha256": image_hash, "description_sha256": description_hash},
    )
    assert verify_evidence(output, record, reference, description) == description_hash

    # 添加 JPEG 注释可改变文件字节而保持像素值。
    original = (output / SHEET_NAME).read_bytes()
    (output / SHEET_NAME).write_bytes(original[:2] + b"\xff\xfe\x00\x06test" + original[2:])
    altered = {**record, "image_sha256": hash_media(output / SHEET_NAME)}
    with pytest.raises(ValueError, match="解码后 RGB 像素一致"):
        verify_evidence(output, altered, reference, description)

    description.write_text("描述已改变。", encoding="utf-8")
    with pytest.raises(ValueError, match="归档描述.*SHA-256 不一致"):
        verify_evidence(output, record, reference, description)
