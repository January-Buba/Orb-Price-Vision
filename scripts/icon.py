"""Convert the cached Orb of Annulment artwork into the Windows application icon."""
import argparse
import os
from pathlib import Path
from PIL import Image


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",nargs="?",type=Path)
    source=parser.parse_args().source
    if not source:
        for folder in ("OrbPriceVision","ExaltVision"):
            source=Path(os.environ["LOCALAPPDATA"])/folder/"icons"/"orb-of-annulment.webp"
            if source.is_file():
                break
    if not source.is_file():
        parser.error("Pass a path to the Orb of Annulment icon or load the market first.")
    with Image.open(source) as image:
        image.convert("RGBA").save(Path(__file__).resolve().parents[1]/"assets"/"vision.ico",
                                   sizes=[(i,i) for i in (16,24,32,48,64,80,96,128,256)])


if __name__=="__main__":
    main()
