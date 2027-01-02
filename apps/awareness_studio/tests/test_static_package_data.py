"""Check that the wheel's declared package-data patterns cover the Atlas assets."""
from pathlib import Path
import tomllib


def test_static_package_data_covers_nested_atlas_assets():
    root = Path(__file__).resolve().parents[1]
    config = tomllib.loads((root / 'pyproject.toml').read_text(encoding='utf-8'))
    patterns = config['tool']['setuptools']['package-data']['awareness_studio.web']
    web = root / 'src' / 'awareness_studio' / 'web'
    included = {p.relative_to(web).as_posix() for pattern in patterns
                for p in web.glob(pattern) if p.is_file()}
    required = {
        'static/unified_spatial.html',
        'static/anatomy/brain.glb',
        'static/anatomy/manifest.json',
        'static/data/fsaverage5_pial.json',
        'static/vendor/three-0.166.1/build/three.module.js',
        'static/vendor/three-0.166.1/examples/jsm/loaders/GLTFLoader.js',
        'static/vendor/three-0.166.1/LICENSE',
        'static/vendor/draco-gltf-0.166.1/draco_decoder.js',
        'static/vendor/draco-gltf-0.166.1/LICENSE.txt',
    }
    assert all((web / path).is_file() for path in required)
    assert required <= included
