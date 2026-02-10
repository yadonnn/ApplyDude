"""
image_processor.py — 뷰포트 스크린샷 합성 (merge) 로직
"""

from io import BytesIO

from PIL import Image


def merge_screenshots_by_position(
    screenshots: list[bytes], positions: list[int]
) -> bytes:
    """뷰포트 스크린샷들을 scrollY 위치 기반으로 합성.

    Args:
        screenshots: 각 뷰포트의 PNG 바이트 리스트.
        positions: 각 스크린샷의 scrollY 위치 리스트.

    Returns:
        합성된 PNG 이미지 바이트.
    """
    if len(screenshots) == 1:
        return screenshots[0]

    images: list[Image.Image] = []
    for data in screenshots:
        img = Image.open(BytesIO(data))
        img.load()
        images.append(img)

    max_width = max(img.width for img in images)

    # 합성 높이 계산
    merged_height = images[0].height
    for i in range(1, len(images)):
        merged_height += positions[i] - positions[i - 1]

    merged = Image.new("RGB", (max_width, merged_height), (255, 255, 255))

    current_y = 0
    merged.paste(images[0], (0, current_y))
    current_y += images[0].height

    for i in range(1, len(images)):
        step = positions[i] - positions[i - 1]
        overlap = images[i].height - step
        if overlap > 0:
            cropped = images[i].crop((0, overlap, images[i].width, images[i].height))
        else:
            cropped = images[i]
        merged.paste(cropped, (0, current_y))
        current_y += cropped.height

    buf = BytesIO()
    merged.save(buf, format="PNG")
    buf.seek(0)
    return buf.read()
