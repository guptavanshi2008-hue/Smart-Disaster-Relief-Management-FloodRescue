from PIL import Image


def convert_to_decimal(coords, ref):
    degrees, minutes, seconds = map(float, coords)
    decimal = degrees + minutes / 60 + seconds / 3600
    return -decimal if ref in ("S", "W") else decimal


def extract_gps(image_path):
    try:
        with Image.open(image_path) as image:
            gps = image.getexif().get_ifd(34853)
        return {
            "latitude": round(convert_to_decimal(gps[2], gps[1]), 6),
            "longitude": round(convert_to_decimal(gps[4], gps[3]), 6),
        }
    except (OSError, KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
