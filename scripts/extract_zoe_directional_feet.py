"""Extract review-only foot cutouts from the registered three-quarter reference."""
import argparse
import hashlib
import io
import json
from pathlib import Path

from PIL import Image

SOURCE = Path('zoeos_ui/assets/approved/zoeos-character-full-body-three-quarter-white-background.jpg')
SOURCE_BLOB = 'af43f27730598ee005190337ab0634d6e2b00c41'
# Disjoint, visually estimated crop boxes in the original reference pixels.
FEET = {
    'screen_left': ((295, 1120, 445, 1245), (400, 1146), (425, 1194), (313, 1217)),
    'screen_right': ((450, 1130, 590, 1245), (540, 1155), (570, 1198), (469, 1224)),
}


def git_blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def white_matte(image):
    """Draft alpha estimate for a white background; opaque colours stay unchanged."""
    rgba = []
    for rgb in image.convert('RGB').getdata():
        distance = 255 - min(rgb)
        alpha = max(0, min(255, round((distance - 8) * 255 / 40)))
        if alpha == 0:
            rgba.append((0, 0, 0, 0))
        else:
            colour = tuple(max(0, min(255, round(255 - (255 - c) * 255 / alpha))) for c in rgb)
            rgba.append((*colour, alpha))
    result = Image.new('RGBA', image.size)
    result.putdata(rgba)
    return result


def extract(image, label):
    if image.size != (960, 1280) or label not in FEET:
        raise ValueError('unregistered_reference_geometry')
    box, ankle, heel, toe = FEET[label]
    sprite = white_matte(image.crop(box))
    if sprite.getbbox() is None:
        raise ValueError('empty_cutout')
    def local(p):
        return [p[0] - box[0], p[1] - box[1]]
    return sprite, {'crop': list(box), 'ankle': local(ankle), 'heel': local(heel),
                    'toe': local(toe), 'source_scale': 1, 'activation_ready': False}


def run(repo, output):
    data = (repo / SOURCE).read_bytes()
    if git_blob(data) != SOURCE_BLOB:
        raise ValueError('reference_blob_mismatch')
    with Image.open(io.BytesIO(data)) as image:
        drafts = {label: extract(image, label) for label in FEET}
    output.mkdir(parents=True, exist_ok=False)
    report = {'source_blob': SOURCE_BLOB, 'view': 'three_quarter_left', 'draft_only': True,
              'live_activation': False, 'anatomical_side_verified': False, 'feet': {}}
    for label, (sprite, metadata) in drafts.items():
        path = output / (label + '.png')
        sprite.save(path)
        report['feet'][label] = {**metadata, 'file': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    (output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(args.repo, args.output)
