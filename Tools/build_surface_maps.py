"""Bake linear RG slopes, B roughness and A cavity occlusion for the WebGL map."""
from pathlib import Path
from PIL import Image, ImageChops, ImageFilter, ImageOps
from uuid import uuid5, NAMESPACE_URL

root = Path(__file__).resolve().parents[1] / 'Assets/Resources/TheDrs/Maps/Textures'
# Nominal dry roughness, relief strength. Metal is smoother than porous paving.
profiles = {
    'ConcreteWall': (.82, .65), 'PisoPlaca': (.59, .75), 'Wood': (.58, .9),
    'Metal': (.33, .42), 'Bricks': (.79, 1.3), 'Tiles': (.44, .82),
    'Gramado': (.91, .8), 'PedraPortuguesa': (.81, 1.2), 'Intertravado': (.78, 1.25),
    'Casca': (.88, 1.05), 'CascaPalmeira': (.84, .95), 'Sebe': (.86, .73),
    'ConcretoLiso': (.74, .62), 'Terra': (.89, .94)
}
for name, (roughness, strength) in profiles.items():
    source = next(f for f in root.glob(name + '.*') if f.suffix in ('.png', '.jpg'))
    gray = ImageOps.grayscale(Image.open(source)).resize((512, 512), Image.Resampling.LANCZOS)
    # Wrap samples at the seams, including the Gaussian kernels.
    padded = Image.new('L', (544, 544))
    for x in (-496, 16, 528):
        for y in (-496, 16, 528):
            padded.paste(gray, (x, y))
    def blur(radius):
        return padded.filter(ImageFilter.GaussianBlur(radius)).crop((16, 16, 528, 528))
    height = blur(.76)
    def slope(x, y):
        return ImageChops.subtract(ImageChops.offset(height, x, y),
                                   ImageChops.offset(height, -x, -y), 1/strength, 128)
    cavity = ImageChops.subtract(blur(4), gray)
    rough = cavity.point(lambda v: 255*roughness + v*.65)
    occlusion = cavity.point(lambda v: max(158, 255-v*1.28))
    output = root / (name+'Detail.png')
    Image.merge('RGBA', (slope(1, 0), slope(0, -1), rough, occlusion)).save(output)
    meta = Path(str(output)+'.meta')
    if not meta.exists():
        meta.write_text(f"""fileFormatVersion: 2
guid: {uuid5(NAMESPACE_URL,'thedrs/maps/'+output.name).hex}
TextureImporter:
  serializedVersion: 13
  mipmaps:
    enableMipMap: 1
    sRGBTexture: 0
  textureSettings:
    serializedVersion: 2
    filterMode: 2
    aniso: 2
    wrapU: 0
    wrapV: 0
  alphaUsage: 1
  alphaIsTransparency: 0
  textureType: 0
  maxTextureSize: 512
""")
